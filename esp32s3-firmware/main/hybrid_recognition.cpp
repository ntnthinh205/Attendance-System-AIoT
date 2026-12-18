#include "hybrid_recognition.h"
#include "hybrid_match.h"
#include "detection_queue.h"
#include "local_manager.h"
#include "edge_settings.h"
#include <algorithm>
#include <atomic>
#include <cinttypes>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <string>
#include <sys/time.h>
#include "cJSON.h"
#include "esp_crt_bundle.h"
#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_tls_errors.h"
#include "esp_wifi.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "psa/crypto.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#ifndef CONFIG_MBEDTLS_HAVE_TIME_DATE
#error "Edge TLS requires certificate validity-date verification"
#endif

extern const uint8_t initial_gallery_start[] asm("_binary_edge_gallery_bin_start");
extern const uint8_t initial_gallery_end[] asm("_binary_edge_gallery_bin_end");
namespace {
constexpr const char *TAG = "hybrid";
using namespace hybrid_core;
QueueHandle_t queue;
SemaphoreHandle_t state_mutex;
SemaphoreHandle_t gallery_mutex;
SemaphoreHandle_t http_request_mutex;
std::atomic<uint32_t> quality_generation{0};
AttendanceScanPause scan_pause;
portMUX_TYPE scan_pause_lock = portMUX_INITIALIZER_UNLOCKED;
uint8_t *gallery = nullptr;
size_t gallery_size = 0;
nvs_handle_t storage;
bool storage_ready = false;
cJSON *events = nullptr;
detection_queue::Queue image_events;
std::string last_sync_error="none", last_ack_id;
bool syncing_events=false;
int64_t last_capture_latency_us=0;
bool wifi_ready = false;
bool sntp_ready = false;
portMUX_TYPE wifi_lock = portMUX_INITIALIZER_UNLOCKED;
std::string device_id, boot_id;
uint32_t event_counter = 0;

bool connected() { portENTER_CRITICAL(&wifi_lock); bool value=wifi_ready; portEXIT_CRITICAL(&wifi_lock); return value; }
bool clock_ready() { return time(nullptr)>1700000000; }
void network_event(void *, esp_event_base_t base, int32_t id, void *) {
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) esp_wifi_connect();
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        portENTER_CRITICAL(&wifi_lock); wifi_ready=false; portEXIT_CRITICAL(&wifi_lock);
        esp_wifi_connect();
    }
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        if (sntp_ready && esp_netif_sntp_start()!=ESP_OK)
            ESP_LOGW(TAG,"Unable to start clock synchronization");
        portENTER_CRITICAL(&wifi_lock); wifi_ready=true; portEXIT_CRITICAL(&wifi_lock);
        ESP_LOGI(TAG, "Wi-Fi connected");
    }
}
void start_wifi() {
    if (!EDGE_WIFI_SSID[0]) { ESP_LOGI(TAG, "No Wi-Fi configured; edge mode"); return; }
    if (esp_netif_init()!=ESP_OK || esp_event_loop_create_default()!=ESP_OK) return;
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t config = WIFI_INIT_CONFIG_DEFAULT();
    if (esp_wifi_init(&config)!=ESP_OK) return;
    esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, network_event, nullptr);
    esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, network_event, nullptr);
    wifi_config_t station = {};
    memcpy(station.sta.ssid, EDGE_WIFI_SSID, strlen(EDGE_WIFI_SSID));
    memcpy(station.sta.password, EDGE_WIFI_PASSWORD, strlen(EDGE_WIFI_PASSWORD));
    esp_wifi_set_storage(WIFI_STORAGE_RAM);
    esp_wifi_set_mode(WIFI_MODE_STA);
    esp_wifi_set_config(WIFI_IF_STA, &station);
    // The LAN attendance preview needs prompt replies, not modem-sleep buffering.
    esp_wifi_set_ps(WIFI_PS_NONE);
    esp_sntp_config_t clock_config = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    clock_config.start=false;
    clock_config.wait_for_sync=false;
    sntp_ready=esp_netif_sntp_init(&clock_config)==ESP_OK;
    if (!sntp_ready) ESP_LOGE(TAG,"Unable to initialize clock synchronization");
    esp_wifi_start();
}

bool complete_gallery(const uint8_t *data, size_t length) {
    if (EDGE_MODEL_EVALUATION || !valid_gallery(data,length,EDGE_FACE_MODEL)) return false;
#if EDGE_CUSTOM_MODEL
    const auto *header=reinterpret_cast<const Header *>(data);
    if (header->threshold!=EDGE_MODEL_THRESHOLD || header->margin!=EDGE_MODEL_MARGIN) return false;
#endif
    unsigned char digest[32]; size_t written=0;
    if (psa_crypto_init()!=PSA_SUCCESS ||
        psa_hash_compute(PSA_ALG_SHA_256,data+72,length-72,digest,sizeof(digest),&written)!=PSA_SUCCESS || written!=32) return false;
    constexpr char hex[]="0123456789abcdef";
    for (size_t i=0;i<32;++i) if (data[8+2*i]!=hex[digest[i]>>4] || data[9+2*i]!=hex[digest[i]&15]) return false;
    return true;
}
void load_state() {
    // Never erase NVS on initialization failure: it may contain unsynced attendance.
    if (nvs_flash_init_partition("hybrid")==ESP_OK && nvs_open_from_partition("hybrid","state",NVS_READWRITE,&storage)==ESP_OK) storage_ready=true;
    size_t length=0;
    if (!EDGE_MODEL_EVALUATION && storage_ready && nvs_get_blob(storage,"gallery",nullptr,&length)==ESP_OK && length<=MAX_GALLERY) {
        auto *data=static_cast<uint8_t *>(heap_caps_malloc(length,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
        if (data && nvs_get_blob(storage,"gallery",data,&length)==ESP_OK && complete_gallery(data,length)) { gallery=data; gallery_size=length; }
        else free(data);
    }
    if (!EDGE_MODEL_EVALUATION && !gallery) {
        length=initial_gallery_end-initial_gallery_start;
        if (complete_gallery(initial_gallery_start,length)) {
            gallery=static_cast<uint8_t *>(heap_caps_malloc(length,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
            if (gallery) { memcpy(gallery,initial_gallery_start,length); gallery_size=length; }
        }
    }
    length=0;
    esp_err_t err=storage_ready ? nvs_get_str(storage,"pending",nullptr,&length) : ESP_ERR_NVS_NOT_FOUND;
    if (err==ESP_OK && length<=65536) {
        char *data=static_cast<char *>(malloc(length));
        if (data && nvs_get_str(storage,"pending",data,&length)==ESP_OK) events=cJSON_Parse(data);
        free(data);
        if (!cJSON_IsArray(events)) { cJSON_Delete(events); events=nullptr; }
    } else if (err==ESP_ERR_NVS_NOT_FOUND) events=cJSON_CreateArray();
    ESP_LOGI(TAG,"Gallery samples=%u; persistent storage=%s; pending=%d",gallery ? reinterpret_cast<Header *>(gallery)->count : 0,storage_ready ? "ready":"failed",events ? cJSON_GetArraySize(events):-1);
}
bool persist_events() {
    if (!storage_ready || !events) return false;
    char *text=cJSON_PrintUnformatted(events);
    if (!text) return false;
    bool ok=strlen(text)<65536 && nvs_set_str(storage,"pending",text)==ESP_OK && nvs_commit(storage)==ESP_OK;
    free(text); return ok;
}
struct BodyPart { const uint8_t *data; size_t size; };
bool request_parts_unlocked(const char *path,const BodyPart *parts,size_t count,const char *content_type,
                            char **response,int *size,size_t limit,std::string &error,int timeout_ms) {
    const int64_t started=esp_timer_get_time();
    const char *stage="connect";
    size_t total_sent=0;
    int last_write=0, response_status=0;
    int64_t last_result=0;
    error="connection";
    if (!connected() || !EDGE_SERVER_URL[0] || !EDGE_API_TOKEN[0]) return false;
    std::string url=std::string(EDGE_SERVER_URL)+path;
    if (url.rfind("https://",0)==0 && !clock_ready()) { error="clock_unready"; return false; }
    esp_http_client_config_t config={}; config.url=url.c_str(); config.timeout_ms=timeout_ms;
    if(EDGE_SERVER_CA_PEM[0]) config.cert_pem=EDGE_SERVER_CA_PEM;
    else config.crt_bundle_attach=esp_crt_bundle_attach;
    config.disable_auto_redirect=true;
    stage="init";
    auto client=esp_http_client_init(&config);
    if (!client) { error="memory"; return false; }
    std::string authorization=std::string("Bearer ")+EDGE_API_TOKEN;
    esp_http_client_set_header(client,"Authorization",authorization.c_str());
    if (content_type) esp_http_client_set_header(client,"Content-Type",content_type);
    esp_http_client_set_method(client,count ? HTTP_METHOD_POST:HTTP_METHOD_GET);
    size_t total=0; for(size_t i=0;i<count;++i) total+=parts[i].size;
    const int64_t deadline=started+static_cast<int64_t>(timeout_ms)*1000;
    auto set_remaining_timeout=[&]() {
        const int64_t remaining=deadline-esp_timer_get_time();
        if(remaining<=0) return false;
        esp_http_client_set_timeout_ms(client,(remaining+999)/1000);
        return true;
    };
    stage="open";
    esp_err_t opened=total<=65536 ? esp_http_client_open(client,total):ESP_ERR_INVALID_SIZE;
    last_result=opened;
    bool ok=opened==ESP_OK;
    bool timed_out=opened==ESP_ERR_HTTP_CONNECTING || opened==ESP_ERR_HTTP_EAGAIN;
    if(ok) stage="write";
    for(size_t i=0;ok && i<count;++i) {
        size_t sent=0;
        while(sent<parts[i].size) {
            if(!set_remaining_timeout()) { timed_out=true; last_result=-ESP_ERR_HTTP_EAGAIN; ok=false; break; }
            // Keep TLS records small. A manager enrollment body is about 10 KiB
            // because it contains the 512-value embedding; writing it in one call
            // can make the ESP32 crypto backend fail before any body bytes go out.
            const size_t chunk=std::min<size_t>(parts[i].size-sent,1024);
            int written=esp_http_client_write(client,reinterpret_cast<const char *>(parts[i].data+sent),chunk);
            last_write=written;
            if(written<=0) {
                // A zero return from the TLS transport is a write wait timeout;
                // keep it distinct from a certificate/handshake failure.
                if(written==0) timed_out=true;
                last_result=written; ok=false; break;
            }
            sent+=written;
            total_sent+=written;
        }
    }
    if(ok && !set_remaining_timeout()) { ok=false; timed_out=true; }
    if(ok) {
        stage="response_headers";
        int64_t expected=esp_http_client_fetch_headers(client);
        int status=esp_http_client_get_status_code(client);
        response_status=status;
        last_result=expected;
        const bool enrollment_rejection=(status==409 || status==422) && !strcmp(path,"/v2/manager/change");
        const bool success_status=status==200 || status==201;
        if(expected<0) {
            timed_out=expected==-ESP_ERR_HTTP_EAGAIN;
            ok=false;
        } else if((success_status || enrollment_rejection) && static_cast<size_t>(expected)<=limit) {
            auto *buffer=static_cast<char *>(heap_caps_malloc(expected+1,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
            if(buffer) {
                stage="response_body";
                int received=0;
                while(received<expected) {
                    if(!set_remaining_timeout()) { timed_out=true; break; }
                    int bytes=esp_http_client_read(client,buffer+received,std::min<int64_t>(1024,expected-received));
                    last_result=bytes;
                    if(bytes<=0) {
                        timed_out=bytes==-ESP_ERR_HTTP_EAGAIN || esp_timer_get_time()>=deadline;
                        break;
                    }
                    received+=bytes;
                }
                ok=received==expected;
                if(ok) { buffer[received]=0; *response=buffer; *size=received; error="none"; }
                else free(buffer);
            } else { ok=false; error="memory"; }
        } else ok=false;
        if(expected>=0 && (!success_status || static_cast<size_t>(expected)>limit)) {
            error=status==504 ? "timeout":status==409 ? "id_conflict":status==429 ? "rate_limited":status==401 || status==403 ? "auth":
                  status>=500 ? "server":status>=400 ? "data":"protocol";
            ESP_LOGW(TAG,"Request %s HTTP %d (%s)",path,status,error.c_str());
        }
    }
    if(!ok && error=="connection") {
        int tls_code=0,tls_flags=0;
        esp_err_t tls_error=esp_http_client_get_and_clear_last_tls_error(client,&tls_code,&tls_flags);
        if(tls_error==ESP_ERR_ESP_TLS_CANNOT_RESOLVE_HOSTNAME) error="dns";
        else if(timed_out || tls_error==ESP_ERR_ESP_TLS_CONNECTION_TIMEOUT ||
                tls_error==ESP_ERR_ESP_TLS_SERVER_HANDSHAKE_TIMEOUT) error="timeout";
        else if(url.rfind("https://",0)==0 &&
                (tls_code || tls_flags || (tls_error>=ESP_ERR_MBEDTLS_CERT_PARTLY_OK &&
                 tls_error<=ESP_ERR_MBEDTLS_SSL_READ_FAILED))) error="tls";
        ESP_LOGW(TAG,"Request %s failed (%s stage=%s bytes=%u/%u write=%d result=%" PRId64
                 " http=%d tls=%d flags=0x%x elapsed_ms=%" PRId64 ")",path,error.c_str(),stage,
                 static_cast<unsigned>(total_sent),static_cast<unsigned>(total),last_write,last_result,
                 response_status,static_cast<int>(tls_error),static_cast<unsigned>(tls_flags),
                 (esp_timer_get_time()-started)/1000);
    }
    esp_http_client_close(client); esp_http_client_cleanup(client);
    return ok;
}
bool request_parts(const char *path,const BodyPart *parts,size_t count,const char *content_type,
                   char **response,int *size,size_t limit,std::string &error,int timeout_ms=1500) {
    if(!http_request_mutex) { error="memory"; return false; }
    if(xSemaphoreTake(http_request_mutex,pdMS_TO_TICKS(timeout_ms))!=pdTRUE) { error="timeout"; return false; }
    const bool ok=request_parts_unlocked(path,parts,count,content_type,response,size,limit,error,timeout_ms);
    xSemaphoreGive(http_request_mutex);
    return ok;
}
bool request(const char *path,const char *payload,char **response,int *size,size_t limit) {
    BodyPart part{reinterpret_cast<const uint8_t *>(payload),payload ? strlen(payload):0};
    std::string error;
    return request_parts(path,payload ? &part:nullptr,payload ? 1:0,"application/json",response,size,limit,error);
}
bool manager_request(const char *path,const char *payload,char **response,int *size,size_t limit) {
    BodyPart part{reinterpret_cast<const uint8_t *>(payload),payload ? strlen(payload):0};
    std::string error;
    if(request_parts(path,payload ? &part:nullptr,payload ? 1:0,"application/json",response,size,limit,error,30000)) {
        if(error=="none") return true;
        auto *reply=cJSON_ParseWithLength(*response,*size);
        const bool has_reason=cJSON_IsString(cJSON_GetObjectItemCaseSensitive(reply,"code")) &&
                              cJSON_IsString(cJSON_GetObjectItemCaseSensitive(reply,"error"));
        cJSON_Delete(reply);
        if(has_reason) return true;
        free(*response); *response=nullptr; *size=0;
    }
    if(error!="auth" && error!="data" && error!="id_conflict" && error!="rate_limited") return false;
    // A definite HTTP rejection can be corrected; uncertain network failures keep the original operation.
    std::string body="{\"error\":\""+error+"\"}";
    *response=strdup(body.c_str()); *size=body.size(); return *response!=nullptr;
}
void sync_time() {
    char *response=nullptr; int size=0;
    if(!request("/v1/time",nullptr,&response,&size,256)) return;
    cJSON *body=cJSON_Parse(response); free(response);
    auto *value=cJSON_GetObjectItemCaseSensitive(body,"timestamp");
    if(cJSON_IsNumber(value) && std::isfinite(value->valuedouble) && value->valuedouble>1700000000 && value->valuedouble<253402300799.) {
        timeval clock={}; clock.tv_sec=static_cast<time_t>(value->valuedouble);
        if(settimeofday(&clock,nullptr)==0) ESP_LOGI(TAG,"Capture clock synchronized with authenticated server");
    }
    cJSON_Delete(body);
}
bool sync_gallery() {
    if (EDGE_MODEL_EVALUATION) return false;
    xSemaphoreTake(gallery_mutex,portMAX_DELAY);
    char *data=nullptr; int length=0;
    if (!request("/v2/gallery",nullptr,&data,&length,MAX_GALLERY)) { xSemaphoreGive(gallery_mutex); return false; }
    bool applied=false;
    if (complete_gallery(reinterpret_cast<uint8_t *>(data),length)) {
        xSemaphoreTake(state_mutex,portMAX_DELAY);
        applied=gallery && !memcmp(data+8,gallery+8,64);
        if (!applied && storage_ready &&
            nvs_set_blob(storage,"gallery",data,length)==ESP_OK && nvs_commit(storage)==ESP_OK) {
            applied=true;
            free(gallery); gallery=reinterpret_cast<uint8_t *>(data); gallery_size=length; data=nullptr;
            ESP_LOGI(TAG,"Gallery updated and persisted");
        }
        xSemaphoreGive(state_mutex);
    }
    free(data);
    xSemaphoreGive(gallery_mutex);
    return applied;
}
bool apply_manager_gallery(const char *revision) {
    sync_gallery();
    xSemaphoreTake(state_mutex,portMAX_DELAY);
    bool applied=gallery && strlen(revision)==64 && !memcmp(gallery+8,revision,64);
    xSemaphoreGive(state_mutex); return applied;
}
const char *string_field(cJSON *json,const char *key) { auto *v=cJSON_GetObjectItemCaseSensitive(json,key); return cJSON_IsString(v) ? v->valuestring:nullptr; }
void set_sync_state(const std::string &error,const std::string &ack="") {
    xSemaphoreTake(state_mutex,portMAX_DELAY);
    last_sync_error=error;
    if(!ack.empty()) last_ack_id=ack;
    xSemaphoreGive(state_mutex);
}
bool sync_legacy_event() {
    xSemaphoreTake(state_mutex,portMAX_DELAY);
    cJSON *event=events ? cJSON_GetArrayItem(events,0):nullptr;
    const char *id=string_field(event,"event_id");
    std::string event_id=id ? id:"";
    char *text=event ? cJSON_PrintUnformatted(event):nullptr;
    xSemaphoreGive(state_mutex);
    if(!text) return false;
    BodyPart part{reinterpret_cast<const uint8_t *>(text),strlen(text)};
    char *response=nullptr; int length=0; std::string error;
    bool ok=request_parts("/v1/events",&part,1,"application/json",&response,&length,512,error); free(text);
    cJSON *ack=ok ? cJSON_Parse(response):nullptr; free(response);
    const char *ack_id=string_field(ack,"ack");
    ok=ok && !event_id.empty() && ack_id && event_id==ack_id;
    if(ok) {
        xSemaphoreTake(state_mutex,portMAX_DELAY);
        cJSON *removed=cJSON_DetachItemFromArray(events,0);
        if(persist_events()) cJSON_Delete(removed);
        else { cJSON_InsertItemInArray(events,0,removed); ok=false; error="storage"; }
        xSemaphoreGive(state_mutex);
    } else if(error=="none") error="protocol";
    cJSON_Delete(ack);
    set_sync_state(ok ? "none":error,ok ? event_id:"");
    return ok;
}
bool sync_image_event() {
    xSemaphoreTake(state_mutex,portMAX_DELAY);
    const auto *front=image_events.front();
    if(!front) { xSemaphoreGive(state_mutex); return false; }
    auto event=*front;
    const uint8_t *metadata=image_events.metadata(), *jpeg=image_events.image();
    xSemaphoreGive(state_mutex);
    std::string boundary="attendance-"+boot_id;
    std::string first="--"+boundary+"\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n";
    std::string middle="\r\n--"+boundary+"\r\nContent-Disposition: form-data; name=\"image\"; filename=\"capture.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
    std::string last="\r\n--"+boundary+"--\r\n";
    BodyPart parts[]={{reinterpret_cast<const uint8_t *>(first.data()),first.size()},
                      {metadata,event.metadata_size},{reinterpret_cast<const uint8_t *>(middle.data()),middle.size()},
                      {jpeg,event.jpeg_size},{reinterpret_cast<const uint8_t *>(last.data()),last.size()}};
    std::string content_type="multipart/form-data; boundary="+boundary, error;
    char *response=nullptr; int length=0;
    bool ok=request_parts("/api/edge/detections",parts,5,content_type.c_str(),&response,&length,512,error,12000);
    const int64_t response_us=esp_timer_get_time();
    cJSON *ack=ok ? cJSON_Parse(response):nullptr; free(response);
    const char *ack_id=string_field(ack,"detection_id"), *status=string_field(ack,"status");
    ok=ok && ack_id && !strcmp(ack_id,event.id) && status && !strcmp(status,"committed");
    if(ok) {
        xSemaphoreTake(state_mutex,portMAX_DELAY);
        ok=image_events.acknowledge(ack_id);
        xSemaphoreGive(state_mutex);
        if(!ok) error="protocol";
    } else if(error=="none") error="protocol";
    const auto *exclusion=string_field(ack,"attendance_exclusion");
    const bool excluded=ok && exclusion && !strcmp(exclusion,"inactive_employee");
    cJSON_Delete(ack);
    set_sync_state(excluded ? "inactive_employee":ok ? "none":error,ok ? event.id:"");
    if(ok) {
        ESP_LOGI(TAG,"Detection %s committed ack_us=%" PRId64 " pending_ahead=%u",
                 event.id,response_us-event.created_us,static_cast<unsigned>(event.pending_ahead));
    } else {
        ESP_LOGW(TAG,"Detection %s retained (%s)",event.id,error.c_str());
    }
    return ok;
}
void network_worker(void *) {
    int64_t gallery_at=0, gallery_fallback_at=0, sync_at=0, legacy_at=0, clock_at=0;
    std::string gallery_generation;
    while(true) {
        int64_t now=esp_timer_get_time();
        if(connected()) {
            if(!clock_ready() && now>=clock_at) { clock_at=now+5000000; sync_time(); }
            if(!EDGE_MODEL_EVALUATION && now>=gallery_at) {
                char *generation=nullptr; int length=0;
                const bool current=request("/v2/gallery/generation",nullptr,&generation,&length,24) && length>0;
                if((current && gallery_generation!=generation) || now>=gallery_fallback_at) {
                    if(sync_gallery() && current) gallery_generation=generation;
                    gallery_fallback_at=esp_timer_get_time()+30000000;
                }
                free(generation);
                gallery_at=esp_timer_get_time()+3000000;
            }
            xSemaphoreTake(state_mutex,portMAX_DELAY);
            now=esp_timer_get_time();
            const bool legacy=events && cJSON_GetArraySize(events)>0 && now>=legacy_at;
            const bool upload=legacy || (now>=sync_at && image_events.select_due(now));
            syncing_events=upload;
            xSemaphoreGive(state_mutex);
            if(upload) {
                const bool ok=legacy ? sync_legacy_event():sync_image_event();
                xSemaphoreTake(state_mutex,portMAX_DELAY);
                syncing_events=false;
                const auto completed=esp_timer_get_time();
                const bool rejected=last_sync_error=="data" || last_sync_error=="id_conflict";
                const bool auth_failed=last_sync_error=="auth";
                if(legacy) {
                    legacy_at=completed+(ok ? 2000000:30000000);
                } else {
                    if(rejected) image_events.defer_head(completed+30000000);
                    sync_at=completed+(auth_failed ? 30000000:2000000);
                    if(last_sync_error=="inactive_employee") gallery_at=0;
                }
                xSemaphoreGive(state_mutex);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
std::string save_event(const Result &result,const Input &input,const char *&status) {
    if(!storage_ready || !events || !image_events.ready() || input.capture_ms<=0) return "";
    const size_t pending_ahead=image_events.size()+cJSON_GetArraySize(events);
    if(pending_ahead>=detection_queue::CAPACITY) {
        status="queue_full";
        return "";
    }
    const int64_t created_us=esp_timer_get_time();
    std::string id=device_id+"-"+boot_id+"-"+std::to_string(++event_counter);
    time_t seconds=input.capture_ms/1000; tm utc={};
    if(!gmtime_r(&seconds,&utc)) return "";
    char base[24],timestamp[32];
    if(!strftime(base,sizeof(base),"%Y-%m-%dT%H:%M:%S",&utc)) return "";
    snprintf(timestamp,sizeof(timestamp),"%s.%03dZ",base,int(input.capture_ms%1000));
    cJSON *metadata=cJSON_CreateObject();
    if(!metadata) return "";
    bool built=cJSON_AddStringToObject(metadata,"detection_id",id.c_str()) &&
        cJSON_AddStringToObject(metadata,"device_id",device_id.c_str()) &&
        cJSON_AddStringToObject(metadata,"detected_at",timestamp) &&
        (result.status=="matched" ? cJSON_AddStringToObject(metadata,"employee_id",result.id.c_str()):cJSON_AddNullToObject(metadata,"employee_id")) &&
        cJSON_AddStringToObject(metadata,"result",result.status=="matched" ? "Recognized":"Unknown") &&
        cJSON_AddStringToObject(metadata,"score_type","similarity") &&
        cJSON_AddNumberToObject(metadata,"score",result.score) &&
        cJSON_AddStringToObject(metadata,"gallery_revision",result.revision.c_str());
    char *text=built ? cJSON_PrintUnformatted(metadata):nullptr; cJSON_Delete(metadata);
    bool saved=text && image_events.push(id.c_str(),text,strlen(text),input.jpeg,input.jpeg_size,
                                        created_us,static_cast<uint8_t>(pending_ahead));
    free(text);
    return saved ? id:"";
}
void emit_device_status() {
    xSemaphoreTake(state_mutex,portMAX_DELAY);
    const int pending=events ? cJSON_GetArraySize(events)+static_cast<int>(image_events.size()):-1;
    const bool wifi=connected();
    local_manager::attendance_sync(pending,last_sync_error,last_ack_id,wifi,syncing_events);
    cJSON *output=cJSON_CreateObject();
    if(output) {
        cJSON_AddStringToObject(output,"device_id",device_id.c_str());
        cJSON_AddStringToObject(output,"device_name",EDGE_DEVICE_NAME);
        cJSON_AddBoolToObject(output,"wifi",wifi);
        cJSON_AddBoolToObject(output,"syncing_events",syncing_events);
        cJSON_AddBoolToObject(output,"clock_ready",clock_ready());
        cJSON_AddBoolToObject(output,"storage_ready",storage_ready && events && image_events.ready());
        cJSON_AddStringToObject(output,"mode",local_manager::mode());
        esp_netif_ip_info_t info={};
        auto *network=esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
        if(network && connected() && esp_netif_get_ip_info(network,&info)==ESP_OK) {
            char address[32]; snprintf(address,sizeof(address),IPSTR,IP2STR(&info.ip));
            cJSON_AddStringToObject(output,"local_ip",address);
        }
        cJSON_AddNumberToObject(output,"pending_events",pending);
        cJSON_AddNumberToObject(output,"gallery_samples",gallery ? reinterpret_cast<Header *>(gallery)->count:0);
        cJSON_AddStringToObject(output,"last_sync_error",last_sync_error.c_str());
        cJSON_AddStringToObject(output,"last_ack_id",last_ack_id.c_str());
        cJSON_AddNumberToObject(output,"capture_latency_ms",last_capture_latency_us/1000.);
        if(gallery) { std::string revision(reinterpret_cast<Header *>(gallery)->revision,64); cJSON_AddStringToObject(output,"gallery_revision",revision.c_str()); }
    }
    xSemaphoreGive(state_mutex);
    char *text=output ? cJSON_PrintUnformatted(output):nullptr; cJSON_Delete(output);
    if(text) { flockfile(stdout); printf("\n@DEVICE:%s\n",text); fflush(stdout); funlockfile(stdout); free(text); }
}
void worker(void *) {
    uint8_t mac[6]; esp_read_mac(mac,ESP_MAC_WIFI_STA);
    char buffer[64]; snprintf(buffer,sizeof(buffer),"%02x%02x%02x%02x%02x%02x",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]); device_id=buffer;
    snprintf(buffer,sizeof(buffer),"%08lx%08lx",(unsigned long)esp_random(),(unsigned long)esp_random()); boot_id=buffer;
    load_state();
    image_events.initialize(static_cast<uint8_t *>(heap_caps_malloc(detection_queue::PAYLOAD_BYTES,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT)));
    if(!image_events.ready()) ESP_LOGE(TAG,"Image queue PSRAM allocation failed; no new event can be reported saved");
    start_wifi();
    local_manager::start(device_id,EDGE_SERVER_URL,manager_request,apply_manager_gallery);
    if (xTaskCreatePinnedToCore(network_worker,"edge_sync",12288,nullptr,2,nullptr,0)!=pdPASS)
        ESP_LOGE(TAG,"Unable to start sync task; recognition remains local");
    Presence presence;
    int64_t status_at=0;
    while (true) {
        Input input={}; bool received=xQueueReceive(queue,&input,pdMS_TO_TICKS(100))==pdTRUE;
        int64_t now=esp_timer_get_time();
        local_manager::tick(now);
        if (received && hybrid_recognition_scan_paused(input.captured)) {
            free(input.jpeg);
            received=false;
        }
        if (received) {
            Result result;
            xSemaphoreTake(state_mutex,portMAX_DELAY);
            if (input.valid && now-input.captured<3000000) result=edge_match(input,gallery);
            std::string event_id;
            const char *event_status="none";
            now=esp_timer_get_time();
            if (now-input.captured>3000000 || input.quality_generation!=quality_generation.load()) { result=Result(); input.no_face=false; input.valid=false; }
            {
                const local_manager::FrameObservation observation(input,result,now);
                if (observation.paused()) {
                    presence.observe(Result(),false,now);
                    event_status="manager_mode_paused";
                } else if (presence.observe(result,input.no_face,now)) {
                    if (input.capture_ms<=0) event_status="clock_unready";
                    else {
                        event_status="storage_error";
                        event_id=save_event(result,input,event_status);
                        if (!event_id.empty()) {
                            event_status="saved";
                            presence.committed();
                            const int64_t saved_at=esp_timer_get_time();
                            portENTER_CRITICAL(&scan_pause_lock);
                            scan_pause.saved(result,saved_at);
                            portEXIT_CRITICAL(&scan_pause_lock);
                        }
                    }
                }
                observation.report_attendance(input,result,event_status,event_id);
            }
            unsigned samples=gallery ? reinterpret_cast<Header *>(gallery)->count:0;
            int pending=events ? cJSON_GetArraySize(events)+static_cast<int>(image_events.size()):-1;
            last_capture_latency_us=now-input.captured;
            xSemaphoreGive(state_mutex);
            free(input.jpeg);
            cJSON *output=cJSON_CreateObject();
            cJSON_AddStringToObject(output,"status",result.status.c_str()); cJSON_AddStringToObject(output,"source",result.source.c_str());
            cJSON_AddStringToObject(output,"id",result.id.c_str()); cJSON_AddStringToObject(output,"name",result.name.c_str());
            cJSON_AddNumberToObject(output,"similarity",result.score); cJSON_AddStringToObject(output,"gallery_revision",result.revision.c_str());
            cJSON_AddBoolToObject(output,"storage_ready",storage_ready);
            cJSON_AddNumberToObject(output,"gallery_samples",samples);
            cJSON_AddBoolToObject(output,"wifi",connected()); cJSON_AddNumberToObject(output,"pending_events",pending);
            cJSON_AddStringToObject(output,"event_status",event_status); cJSON_AddStringToObject(output,"event_id",event_id.c_str());
            char *text=cJSON_PrintUnformatted(output); cJSON_Delete(output);
            if (text) { flockfile(stdout); printf("\n@MATCH:%s\n",text); fflush(stdout); funlockfile(stdout); free(text); }
        }
        if(now>=status_at) { status_at=now+1000000; emit_device_status(); }
    }
}
}
extern "C" bool hybrid_recognition_scan_paused(int64_t captured) {
    portENTER_CRITICAL(&scan_pause_lock);
    const bool blocked=scan_pause.blocks(captured);
    portEXIT_CRITICAL(&scan_pause_lock);
    return blocked && !strcmp(local_manager::mode(),"attendance");
}
extern "C" void hybrid_recognition_start(void) {
    esp_err_t err=nvs_flash_init();
    if (err!=ESP_OK) ESP_LOGE(TAG,"Default NVS init failed: %s",esp_err_to_name(err));
    state_mutex=xSemaphoreCreateMutex();
    gallery_mutex=xSemaphoreCreateMutex();
    http_request_mutex=xSemaphoreCreateMutex();
    if (!state_mutex || !gallery_mutex || !http_request_mutex) {
        if(state_mutex) vSemaphoreDelete(state_mutex);
        if(gallery_mutex) vSemaphoreDelete(gallery_mutex);
        if(http_request_mutex) vSemaphoreDelete(http_request_mutex);
        state_mutex=nullptr; gallery_mutex=nullptr; http_request_mutex=nullptr;
        ESP_LOGE(TAG,"Unable to allocate state mutexes"); return;
    }
    queue=xQueueCreate(1,sizeof(Input));
    if (!queue || xTaskCreatePinnedToCore(worker,"hybrid",12288,nullptr,3,nullptr,0)!=pdPASS) {
        if(queue) vQueueDelete(queue);
        queue=nullptr; vSemaphoreDelete(state_mutex); vSemaphoreDelete(gallery_mutex); vSemaphoreDelete(http_request_mutex);
        state_mutex=nullptr; gallery_mutex=nullptr; http_request_mutex=nullptr;
        ESP_LOGE(TAG,"Unable to start hybrid task");
    }
}
extern "C" void hybrid_recognition_submit(const float *embedding,int dimensions,bool no_face,
                                          const char *quality_status,uint8_t *jpeg,size_t jpeg_size,
                                          int64_t captured,int64_t capture_ms) {
    if(!queue) { free(jpeg); return; }
    Input input={}; input.no_face=no_face; input.captured=captured; input.capture_ms=capture_ms;
    snprintf(input.quality_status,sizeof(input.quality_status),"%s",quality_status ? quality_status:"unavailable");
    input.jpeg=jpeg; input.jpeg_size=jpeg_size; input.valid=embedding && dimensions==512;
    float norm=0;
    if(input.valid) {
        for(int i=0;i<512;++i) { float value=embedding[i]; input.vector[i]=value; norm+=value*value; if(!std::isfinite(value)) input.valid=false; }
        if(!std::isfinite(norm) || norm<.9f || norm>1.1f) input.valid=false;
        if(input.valid) { float scale=1.f/std::sqrt(norm); for(float &value:input.vector) value*=scale; }
    }
    if(!input.valid) ++quality_generation;
    input.quality_generation=quality_generation.load();
    Input replaced;
    if(xQueueReceive(queue,&replaced,0)==pdTRUE) free(replaced.jpeg);
    if(xQueueSend(queue,&input,0)!=pdTRUE) free(input.jpeg);
}
