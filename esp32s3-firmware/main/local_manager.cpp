#include "local_manager.h"
#include "camera_stream.h"
#include "edge_settings.h"
#include <cstdio>
#include <cstring>
#include <string>
#include "cJSON.h"
#include "esp_http_server.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

extern const uint8_t page_start[] asm("_binary_local_manager_html_start");
extern const uint8_t page_end[] asm("_binary_local_manager_html_end");
extern const uint8_t page_gzip_start[] asm("_binary_local_manager_html_gz_start");
extern const uint8_t page_gzip_end[] asm("_binary_local_manager_html_gz_end");

namespace local_manager {
namespace {
constexpr int64_t AUTH_CHALLENGE_US=120000000;
constexpr int64_t MANAGER_IDLE_US=EDGE_CUSTOM_MODEL ? 180000000 : 600000000;
enum class Mode { attendance, authenticating, manager, enrolling, reauthenticating };
SemaphoreHandle_t mutex;
Mode current=Mode::attendance;
std::string device, server_url, browser_key, session_token, nonce, delete_proof, target_id;
uint32_t target_version=0;
int64_t last_action=0, capture_after=0, attendance_after=0, proof_until=0;
bool face_ready=false, operation_busy=false;
hybrid_core::Result captured_face;
float enrollment[512]={};
char *pending_change=nullptr;
std::string message="", committed_revision, last_operation;
std::string enrollment_quality_status="no_face";
struct {
    int64_t captured=0;
    int64_t check_in_at=0;
    std::string status, name, quality, event_status, event_id;
    std::string check_in_id, check_in_name;
    std::string sync_error, ack_id;
    int pending=0;
    bool wifi=false, syncing=false;
} attendance;
bool cache_applied=false;
Request remote;
ApplyGallery apply_gallery;

std::string random_key() {
    uint8_t bytes[24]; esp_fill_random(bytes,sizeof(bytes));
    char text[49];
    for(size_t i=0;i<sizeof(bytes);++i) snprintf(text+2*i,3,"%02x",bytes[i]);
    return text;
}
const char *mode_name() {
    switch(current) {
        case Mode::authenticating: return "authenticating";
        case Mode::manager: return "manager";
        case Mode::enrolling: return "enrolling";
        case Mode::reauthenticating: return "reauthenticating";
        default: return "attendance";
    }
}
void clear_capture() {
    face_ready=false; captured_face=hybrid_core::Result(); memset(enrollment,0,sizeof(enrollment));
    enrollment_quality_status="no_face";
}
void secure_zero(void *value,size_t size) {
    volatile unsigned char *bytes=static_cast<volatile unsigned char *>(value);
    while(size--) *bytes++=0;
}
void clear_pending_change() {
    if(!pending_change) return;
    secure_zero(pending_change,strlen(pending_change));
    free(pending_change);
    pending_change=nullptr;
}
void wipe_password(cJSON *object) {
    if(!cJSON_IsObject(object)) return;
    for(cJSON *item=object->child;item;item=item->next) {
        if(item->string && !strcmp(item->string,"password") && cJSON_IsString(item) && item->valuestring)
            secure_zero(item->valuestring,strlen(item->valuestring));
        else if(cJSON_IsObject(item)) wipe_password(item);
    }
}
void close_mode(int64_t now,const char *reason) {
    current=Mode::attendance; attendance_after=now; capture_after=now;
    session_token.clear(); nonce.clear(); delete_proof.clear(); target_id.clear(); target_version=0;
    clear_capture(); clear_pending_change();
    message=reason;
}
void expire(int64_t now) {
    if(current==Mode::attendance) return;
    const int64_t limit=current==Mode::authenticating ? AUTH_CHALLENGE_US:MANAGER_IDLE_US;
    if(now-last_action>=limit) close_mode(now,"Phiên đã hết hạn. Hãy xác thực lại và kiểm tra danh sách nếu có thay đổi đang gửi.");
}
bool token_equal(const std::string &expected,const std::string &actual) {
    if(expected.empty() || expected.size()!=actual.size()) return false;
    unsigned diff=0;
    for(size_t i=0;i<expected.size();++i) diff|=expected[i]^actual[i];
    return diff==0;
}
const char *field(cJSON *object,const char *key) {
    auto *value=cJSON_GetObjectItemCaseSensitive(object,key);
    return cJSON_IsString(value) ? value->valuestring:nullptr;
}
const char *enrollment_message(const std::string &code) {
    if(code=="employee_id") return "Mã nhân viên chỉ được dùng chữ cái không dấu, chữ số, dấu gạch dưới hoặc dấu gạch ngang.";
    if(code=="employee_name") return "Họ và tên không hợp lệ. Hãy kiểm tra độ dài và ký tự.";
    if(code=="employee_username") return "Tên đăng nhập không hợp lệ. Hãy kiểm tra độ dài và ký tự.";
    if(code=="employee_password") return "Mật khẩu cần từ 10 đến 128 ký tự, không chỉ gồm chữ số và không chứa tên đăng nhập.";
    if(code=="employee_face") return "Mẫu khuôn mặt không hợp lệ. Hãy quét lại.";
    if(code=="duplicate_face") return "Khuôn mặt trùng với nhân viên đang hoạt động. Hãy quét lại đúng người.";
    if(code=="duplicate_employee_id") return "Mã nhân viên đã được sử dụng, kể cả nhân viên đã ngừng hoạt động.";
    if(code=="duplicate_username") return "Tên đăng nhập đã được sử dụng. Hãy chọn tên khác.";
    if(code=="gallery_full") return "Thư viện khuôn mặt đã đủ 50 nhân viên.";
    return nullptr;
}
bool cookie_matches(httpd_req_t *request) {
    size_t size=httpd_req_get_hdr_value_len(request,"Cookie");
    if(!size || size>512) return false;
    char buffer[513];
    if(httpd_req_get_hdr_value_str(request,"Cookie",buffer,sizeof(buffer))!=ESP_OK) return false;
    std::string cookies=buffer;
    size_t start=0;
    while(start<cookies.size()) {
        size_t end=cookies.find(';',start);
        std::string part=cookies.substr(start,end==std::string::npos ? end:end-start);
        size_t first=part.find_first_not_of(' ');
        if(first!=std::string::npos) part.erase(0,first);
        if(part.rfind("edge_manager=",0)==0 && token_equal(browser_key,part.substr(13))) return true;
        if(end==std::string::npos) break;
        start=end+1;
    }
    return false;
}
bool same_origin(httpd_req_t *request) {
    char host[128], origin[160], control[8];
    if(httpd_req_get_hdr_value_str(request,"Host",host,sizeof(host))!=ESP_OK ||
       httpd_req_get_hdr_value_str(request,"Origin",origin,sizeof(origin))!=ESP_OK ||
       httpd_req_get_hdr_value_str(request,"X-Local-Control",control,sizeof(control))!=ESP_OK) return false;
    return !strcmp(control,"1") && std::string(origin)==std::string("http://")+host;
}
bool valid_host(httpd_req_t *request) {
    char host[128], address[32]; esp_netif_ip_info_t info={};
    auto *network=esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    if(!network || esp_netif_get_ip_info(network,&info)!=ESP_OK || !info.ip.addr ||
       httpd_req_get_hdr_value_str(request,"Host",host,sizeof(host))!=ESP_OK) return false;
    snprintf(address,sizeof(address),IPSTR,IP2STR(&info.ip));
    // Literal device address prevents a hostile DNS name rebinding to the local control port.
    return std::string(host)==address || std::string(host)==std::string(address)+":80";
}
bool local_viewer_origin(httpd_req_t *request,std::string &origin) {
    size_t length=httpd_req_get_hdr_value_len(request,"Referer");
    if(!length || length>=192) return false;
    char value[192];
    if(httpd_req_get_hdr_value_str(request,"Referer",value,sizeof(value))!=ESP_OK) return false;
    std::string referer=value;
    if(referer.rfind("http://",0)!=0) return false;
    size_t path=referer.find('/',7);
    if(path!=std::string::npos && referer.substr(path)!="/") return false;
    std::string authority=referer.substr(7,path==std::string::npos ? path:path-7);
    if(authority.empty() || authority.find('@')!=std::string::npos) return false;
    size_t colon=authority.rfind(':');
    std::string hostname=colon==std::string::npos ? authority:authority.substr(0,colon);
    if(colon!=std::string::npos) {
        const std::string port=authority.substr(colon+1);
        if(port.empty()) return false;
        unsigned value=0;
        for(char c:port) {
            if(c<'0' || c>'9') return false;
            value=value*10+unsigned(c-'0');
            if(value>65535) return false;
        }
        if(!value) return false;
    }
    bool local=hostname=="localhost";
    unsigned octets[4]={}; size_t start=0; unsigned index=0;
    if(!local) {
        while(start<=hostname.size() && index<4) {
            size_t end=hostname.find('.',start);
            if(end==std::string::npos) end=hostname.size();
            if(end==start || end-start>3) return false;
            unsigned number=0;
            for(size_t i=start;i<end;++i) {
                char c=hostname[i];
                if(c<'0' || c>'9') return false;
                number=number*10+unsigned(c-'0');
            }
            if(number>255) return false;
            octets[index++]=number;
            if(end==hostname.size()) { start=end+1; break; }
            start=end+1;
        }
        if(index!=4 || start<=hostname.size()) return false;
        local=octets[0]==127 || octets[0]==10 ||
              (octets[0]==192 && octets[1]==168) ||
              (octets[0]==172 && octets[1]>=16 && octets[1]<=31);
    }
    if(!local) return false;
    origin="http://"+authority;
    return true;
}
esp_err_t respond(httpd_req_t *request,cJSON *body,const char *status="200 OK") {
    httpd_resp_set_status(request,status);
    httpd_resp_set_type(request,"application/json");
    httpd_resp_set_hdr(request,"Cache-Control","no-store");
    httpd_resp_set_hdr(request,"X-Content-Type-Options","nosniff");
    char *text=body ? cJSON_PrintUnformatted(body):nullptr;
    esp_err_t result=httpd_resp_send(request,text ? text:"{\"error\":\"Memory unavailable\"}",HTTPD_RESP_USE_STRLEN);
    free(text); cJSON_Delete(body); return result;
}
esp_err_t error(httpd_req_t *request,const char *reason,const char *status="409 Conflict") {
    auto *body=cJSON_CreateObject(); cJSON_AddStringToObject(body,"error",reason);
    return respond(request,body,status);
}
cJSON *state() {
    auto *body=cJSON_CreateObject();
    if(!body) return nullptr;
    cJSON_AddStringToObject(body,"mode",mode_name());
    if (current==Mode::attendance) {
        cJSON_AddBoolToObject(body,"evaluation_only",EDGE_MODEL_EVALUATION);
        cJSON_AddNumberToObject(body,"pending_events",attendance.pending);
        cJSON_AddBoolToObject(body,"wifi",attendance.wifi);
        cJSON_AddBoolToObject(body,"syncing_events",attendance.syncing);
        cJSON_AddStringToObject(body,"sync_error",attendance.sync_error.c_str());
        const int64_t now=esp_timer_get_time();
        if (attendance.check_in_at>attendance_after && now-attendance.check_in_at<4000000) {
            cJSON_AddStringToObject(body,"check_in",attendance.check_in_id.c_str());
            cJSON_AddStringToObject(body,"check_in_name",attendance.check_in_name.c_str());
        }
        if (attendance.captured>attendance_after && now-attendance.captured<4000000) {
            cJSON_AddStringToObject(body,"recognition_status",attendance.status.c_str());
            cJSON_AddStringToObject(body,"recognition_name",attendance.name.c_str());
            cJSON_AddStringToObject(body,"recognition_quality",attendance.quality.c_str());
            cJSON_AddStringToObject(body,"event_status",attendance.event_status.c_str());
            cJSON_AddBoolToObject(body,"event_synced",!attendance.event_id.empty() && attendance.event_id==attendance.ack_id);
        }
    }
    if(current==Mode::authenticating || current==Mode::reauthenticating) {
        cJSON_AddStringToObject(body,"device_id",device.c_str());
        cJSON_AddStringToObject(body,"password_challenge",nonce.c_str());
        cJSON_AddStringToObject(body,"password_auth_url",server_url.c_str());
    }
    cJSON_AddStringToObject(body,"message",message.c_str());
    cJSON_AddBoolToObject(body,"face_ready",face_ready);
    if(current==Mode::enrolling)
        cJSON_AddStringToObject(body,"capture_quality_status",enrollment_quality_status.c_str());
    cJSON_AddBoolToObject(body,"busy",operation_busy);
    cJSON_AddBoolToObject(body,"retry_pending",pending_change!=nullptr);
    cJSON_AddStringToObject(body,"operation_id",last_operation.c_str());
    cJSON_AddStringToObject(body,"committed_revision",committed_revision.c_str());
    cJSON_AddBoolToObject(body,"cache_applied",cache_applied);
    cJSON_AddBoolToObject(body,"delete_ready",!delete_proof.empty() && esp_timer_get_time()<proof_until);
    cJSON_AddNumberToObject(body,"idle_seconds_left",current==Mode::attendance ? 0:
        std::max<int64_t>(0,((current==Mode::authenticating ? AUTH_CHALLENGE_US:MANAGER_IDLE_US)-
                              (esp_timer_get_time()-last_action))/1000000));
    return body;
}
cJSON *call(const char *path,cJSON *body) {
    const bool is_change=path && !strcmp(path,"/v2/manager/change");
    bool owns_payload=false;
    char *payload=nullptr;
    if(is_change && !body) {
        payload=pending_change;
    } else if(body) {
        const size_t capacity=is_change ? 32768 : 4096;
        payload=static_cast<char *>(heap_caps_malloc(capacity,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
        if(payload && !cJSON_PrintPreallocated(body,payload,capacity,false)) {
            secure_zero(payload,capacity); free(payload); payload=nullptr;
        }
        if(payload) {
            owns_payload=true;
            if(is_change) {
                clear_pending_change();
                pending_change=payload;
                owns_payload=false;
            }
        }
    }
    // Keep the retry body in PSRAM, then release its cJSON tree before TLS allocates buffers.
    wipe_password(body); cJSON_Delete(body);
    char *response=nullptr; int length=0;
    bool ok=payload && remote(path,payload,&response,&length,16384);
    if(payload && owns_payload) {
        secure_zero(payload,strlen(payload));
        free(payload);
    }
    cJSON *parsed=ok ? cJSON_ParseWithLength(response,length):nullptr; free(response);
    return parsed;
}
cJSON *credentials() {
    auto *body=cJSON_CreateObject();
    cJSON_AddStringToObject(body,"device_id",device.c_str());
    cJSON_AddStringToObject(body,"session_token",session_token.c_str());
    return body;
}
esp_err_t root(httpd_req_t *request) {
    const bool session_only=request->method==HTTP_HEAD;
    if(session_only) {
        char control[8];
        if(!valid_host(request) ||
           httpd_req_get_hdr_value_str(request,"X-Local-Control",control,sizeof(control))!=ESP_OK ||
           strcmp(control,"1")) {
            httpd_resp_set_status(request,"403 Forbidden");
            return httpd_resp_send(request,nullptr,0);
        }
    } else if(!valid_host(request)) {
        return error(request,"Hãy mở trang bằng địa chỉ của thiết bị trong mạng nội bộ.","403 Forbidden");
    }
    xSemaphoreTake(mutex,portMAX_DELAY); expire(esp_timer_get_time());
    std::string cookie;
    // Cross-site navigation may omit the Strict cookie until the page makes same-origin requests.
    const bool owns_session=cookie_matches(request);
    if(current==Mode::attendance || owns_session) {
        if(!owns_session) browser_key=random_key();
        cookie="edge_manager="+browser_key+"; HttpOnly; SameSite=Strict; Path=/";
    }
    xSemaphoreGive(mutex);
    httpd_resp_set_type(request,"text/html");
    if(!cookie.empty()) httpd_resp_set_hdr(request,"Set-Cookie",cookie.c_str());
    httpd_resp_set_hdr(request,"Cache-Control","no-store");
    if(session_only) return httpd_resp_send(request,nullptr,0);
    httpd_resp_set_hdr(request,"X-Frame-Options","DENY");
    std::string policy="default-src 'self'; connect-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:";
    if(server_url.rfind("https://",0)==0) {
        size_t end=server_url.find('/',8);
        const size_t connect=policy.find("connect-src ");
        if(connect!=std::string::npos)
            policy.insert(connect+strlen("connect-src "),server_url.substr(0,end)+" ");
    }
    std::string viewer_origin;
    if(local_viewer_origin(request,viewer_origin)) policy+=" "+viewer_origin;
    policy+="; frame-ancestors 'none'; base-uri 'none'; form-action 'self'";
    httpd_resp_set_hdr(request,"Content-Security-Policy",policy.c_str());
    httpd_resp_set_hdr(request,"Vary","Accept-Encoding");
    char encodings[128];
    if (httpd_req_get_hdr_value_str(request,"Accept-Encoding",encodings,sizeof(encodings))==ESP_OK) {
        char *next=nullptr;
        for (char *encoding=strtok_r(encodings,",",&next); encoding; encoding=strtok_r(nullptr,",",&next)) {
            const std::string value=encoding;
            const auto start=value.find_first_not_of(" \t");
            const auto end=value.find_last_not_of(" \t");
            if (start!=std::string::npos && value.substr(start,end-start+1)=="gzip") {
                httpd_resp_set_hdr(request,"Content-Encoding","gzip");
                return httpd_resp_send(request,reinterpret_cast<const char *>(page_gzip_start),page_gzip_end-page_gzip_start);
            }
        }
    }
    return httpd_resp_send(request,reinterpret_cast<const char *>(page_start),page_end-page_start);
}
esp_err_t status(httpd_req_t *request) {
    if(!valid_host(request)) return error(request,"Invalid local host","403 Forbidden");
    xSemaphoreTake(mutex,portMAX_DELAY); expire(esp_timer_get_time());
    if(!cookie_matches(request)) { xSemaphoreGive(mutex); return error(request,"Open this device's local page first","403 Forbidden"); }
    auto *body=state(); xSemaphoreGive(mutex); return respond(request,body);
}
esp_err_t preview(httpd_req_t *request) {
    char control[8];
    if (!valid_host(request) ||
        httpd_req_get_hdr_value_str(request,"X-Local-Control",control,sizeof(control))!=ESP_OK ||
        strcmp(control,"1"))
        return error(request,"Chỉ xem được camera trên trang điều khiển.","403 Forbidden");

    xSemaphoreTake(mutex,portMAX_DELAY);
    expire(esp_timer_get_time());
    const bool allowed=cookie_matches(request);
    const int64_t after=current==Mode::attendance ? attendance_after : capture_after;
    xSemaphoreGive(mutex);
    if (!allowed) return error(request,"Hãy mở trang điều khiển của thiết bị trước.","403 Forbidden");

    auto *jpeg=static_cast<uint8_t *>(heap_caps_malloc(CAMERA_PREVIEW_BYTES,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT));
    if (!jpeg) return error(request,"Chưa nhận được hình camera.","503 Service Unavailable");
    const size_t size=camera_preview_copy(jpeg,after);
    if (!size) {
        free(jpeg);
        return error(request,"Đang chờ hình camera.","503 Service Unavailable");
    }
    httpd_resp_set_type(request,"image/jpeg");
    httpd_resp_set_hdr(request,"Cache-Control","no-store");
    httpd_resp_set_hdr(request,"Cross-Origin-Resource-Policy","same-origin");
    httpd_resp_set_hdr(request,"X-Content-Type-Options","nosniff");
    const esp_err_t result=httpd_resp_send(request,reinterpret_cast<const char *>(jpeg),size);
    free(jpeg);
    return result;
}
esp_err_t command(httpd_req_t *request) {
    if(!valid_host(request) || !same_origin(request)) return error(request,"Local same-origin request required","403 Forbidden");
    if(EDGE_MODEL_EVALUATION) return error(request,"Bản đánh giá mô hình chỉ chạy xem trước.","503 Service Unavailable");
    if(!request->content_len || request->content_len>4096) return error(request,"Invalid body size","413 Payload Too Large");
    char buffer[4097]; size_t received=0;
    while(received<request->content_len) {
        int length=httpd_req_recv(request,buffer+received,request->content_len-received);
        if(length<=0) return error(request,"Incomplete command","400 Bad Request");
        received+=length;
    }
    buffer[received]=0; cJSON *input=cJSON_ParseWithLength(buffer,received);
    memset(buffer,0,received);
    const char *raw=field(input,"action"); std::string action=raw ? raw:"";
    xSemaphoreTake(mutex,portMAX_DELAY); int64_t now=esp_timer_get_time(); expire(now);
    if(!cookie_matches(request) || operation_busy) {
        xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Local session unavailable","403 Forbidden");
    }
    bool active=!session_token.empty() && current!=Mode::attendance && current!=Mode::authenticating;
    if(action!="start" && action!="verify" && action!="password_redeem" && action!="cancel_auth" && action!="exit" && !active) {
        xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Authenticate a Manager first","401 Unauthorized");
    }
    if(action=="enroll") {
        current=Mode::enrolling; clear_capture(); capture_after=now; last_action=now;
        message="";
        auto *body=state(); xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return respond(request,body);
    }
    if(action=="cancel") {
        current=Mode::manager; clear_capture(); last_action=now; nonce.clear(); delete_proof.clear();
        message="";
        auto *body=state(); xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return respond(request,body);
    }
    if(action=="start" && current!=Mode::attendance) {
        xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Exit the current mode before authenticating again");
    }
    if(action=="cancel_auth") {
        if(current==Mode::authenticating) close_mode(now,"Đăng nhập đã hủy. Điểm danh được tiếp tục.");
        else if(current==Mode::reauthenticating) {
            current=Mode::manager; target_id.clear(); target_version=0; nonce.clear(); delete_proof.clear();
            clear_capture(); last_action=now; message="Đã hủy xác thực lại.";
        } else {
            xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"No authentication is pending");
        }
        auto *body=state(); xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return respond(request,body);
    }
    cJSON *payload=nullptr; const char *path=nullptr;
    bool applying=action=="apply";
    std::string expected_revision=committed_revision;
    if(action=="start" || action=="delete_begin") {
        if(action=="delete_begin") {
            auto *version=cJSON_GetObjectItemCaseSensitive(input,"version");
            const char *id=field(input,"employee_id");
            if(!id || !cJSON_IsNumber(version) || version->valuedouble<1 || version->valuedouble>4294967295. ||
               version->valuedouble!=static_cast<uint32_t>(version->valuedouble) ||
               !cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(input,"confirmed"))) {
                xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Confirm an exact employee version before deletion");
            }
            target_id=id; target_version=static_cast<uint32_t>(version->valuedouble);
        }
        payload=action=="start" ? cJSON_CreateObject():credentials();
        if(action=="start") cJSON_AddStringToObject(payload,"device_id",device.c_str());
        cJSON_AddStringToObject(payload,"purpose",action=="start" ? "login":"delete");
        if(action=="delete_begin") {
            cJSON_AddStringToObject(payload,"target_id",target_id.c_str());
            cJSON_AddNumberToObject(payload,"target_version",target_version);
        }
        current=action=="start" ? Mode::authenticating:Mode::reauthenticating;
        clear_capture(); nonce.clear(); delete_proof.clear(); capture_after=now; last_action=now;
        path="/v2/manager/challenge";
    } else if(action=="verify") {
        if((current!=Mode::authenticating && current!=Mode::reauthenticating) || !face_ready || nonce.empty()) {
            xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Wait for a fresh Manager face before verifying");
        }
        payload=current==Mode::authenticating ? cJSON_CreateObject():credentials();
        if(current==Mode::authenticating) cJSON_AddStringToObject(payload,"device_id",device.c_str());
        cJSON_AddStringToObject(payload,"challenge",nonce.c_str());
        cJSON_AddStringToObject(payload,"employee_id",captured_face.id.c_str());
        cJSON_AddNumberToObject(payload,"employee_version",captured_face.version);
        cJSON_AddNumberToObject(payload,"template_version",captured_face.template_version);
        cJSON_AddStringToObject(payload,"gallery_revision",captured_face.revision.c_str());
        path="/v2/manager/authenticate";
    } else if(action=="password_redeem") {
        const char *grant=field(input,"grant");
        if((current!=Mode::authenticating && current!=Mode::reauthenticating) || nonce.empty() ||
           !grant || strlen(grant)<32 || strlen(grant)>128) {
            xSemaphoreGive(mutex); cJSON_Delete(input);
            return error(request,"Password authorization expired; try again","401 Unauthorized");
        }
        payload=current==Mode::authenticating ? cJSON_CreateObject():credentials();
        if(current==Mode::authenticating) cJSON_AddStringToObject(payload,"device_id",device.c_str());
        cJSON_AddStringToObject(payload,"grant",grant);
        path="/v2/manager/password-redeem";
    } else if(action=="list") { payload=credentials(); path="/v2/manager/employees";
    } else if(action=="exit") {
        if(active) { payload=credentials(); path="/v2/manager/logout"; }
        close_mode(now,"Đã trở lại chế độ điểm danh.");
    } else if(action=="change" || action=="remove") {
        if(pending_change) { xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Retry the pending operation before submitting another change"); }
        const char *kind=field(input,"kind");
        const bool profile_edit=kind && !strcmp(kind,"update") && current==Mode::manager && delete_proof.empty();
        if(action=="change" && !profile_edit && (current!=Mode::enrolling || !face_ready)) {
            xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Capture a fresh employee face first");
        }
        if(action=="remove" && (delete_proof.empty() || now>=proof_until)) {
            xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Confirm deletion and reauthenticate a Manager first");
        }
        payload=credentials(); last_operation=random_key();
        cJSON_AddStringToObject(payload,"operation_id",last_operation.c_str());
        if(action=="remove") {
            cJSON_AddStringToObject(payload,"action","delete");
            cJSON_AddStringToObject(payload,"employee_id",target_id.c_str());
            cJSON_AddNumberToObject(payload,"expected_version",target_version);
            cJSON_AddBoolToObject(payload,"confirmed",true);
            cJSON_AddStringToObject(payload,"delete_proof",delete_proof.c_str());
        } else {
            cJSON_AddStringToObject(payload,"action",kind ? kind:"");
            const char *keys[]={"employee_id","expected_version","name","role","username","password"};
            for(const char *key:keys) {
                auto *value=cJSON_GetObjectItemCaseSensitive(input,key);
                if(value) cJSON_AddItemToObject(payload,key,cJSON_Duplicate(value,true));
            }
            if(!profile_edit) {
                cJSON_AddStringToObject(payload,"model",EDGE_FACE_MODEL);
                auto *vector=cJSON_CreateArray();
                for(float value:enrollment) cJSON_AddItemToArray(vector,cJSON_CreateNumber(value));
                cJSON_AddItemToObject(payload,"embedding",vector);
            }
        }
        path="/v2/manager/change";
    } else if(action=="retry") {
        if(!pending_change) { xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"No pending operation to retry"); }
        path="/v2/manager/change";
    } else if(!applying) {
        xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input); return error(request,"Unknown local command","400 Bad Request");
    }
    operation_busy=true;
    xSemaphoreGive(mutex); wipe_password(input); cJSON_Delete(input);
    cJSON *reply=path ? call(path,payload):nullptr;
    const char *rejected=field(reply,"error");
    const char *revision=field(reply,"gallery_revision");
    bool committed=path && !strcmp(path,"/v2/manager/change") && field(reply,"status") &&
                   !strcmp(field(reply,"status"),"committed") && revision && strlen(revision)==64;
    if(committed) expected_revision=revision;
    bool applied=(applying || committed) && !expected_revision.empty() && apply_gallery(expected_revision.c_str());
    xSemaphoreTake(mutex,portMAX_DELAY); now=esp_timer_get_time(); expire(now); operation_busy=false;
    // Expiry wins even when a slow server response arrives after the local deadline.
    if(current==Mode::attendance) {
        if(committed) { committed_revision=expected_revision; cache_applied=applied; }
        cJSON_Delete(reply); auto *body=state();
        if(committed) cJSON_AddBoolToObject(body,"change_committed",true);
        xSemaphoreGive(mutex); return respond(request,body);
    }
    if(applying) {
        cache_applied=applied;
        message=applied ? "Thiết bị đã cập nhật.":"Máy chủ đã lưu. Thiết bị chưa cập nhật. Hãy đồng bộ lại.";
    } else if(action=="start" || action=="delete_begin") {
        const char *challenge=field(reply,"challenge");
        if(challenge && *challenge && !rejected) {
            nonce=challenge; capture_after=now; clear_capture(); message.clear();
        } else {
            bool session_rejected=rejected && !strcmp(rejected,"auth");
            const char *reason=session_rejected ? "Hãy xác thực lại khuôn mặt quản lý.":
                rejected ? "Máy chủ từ chối yêu cầu. Hãy kiểm tra danh sách và thử lại.":
                "Chưa thể bắt đầu xác thực. Hãy thử lại.";
            if(action=="start" || session_rejected) close_mode(now,reason);
            else {
                current=Mode::manager;
                target_id.clear(); target_version=0;
                message=reason;
            }
        }
    } else if(rejected) {
        const char *detail=nullptr;
        if(path && !strcmp(path,"/v2/manager/change")) {
            clear_pending_change();
            if(const char *code=field(reply,"code")) {
                detail=enrollment_message(code);
                if(!strcmp(code,"employee_face") || !strcmp(code,"duplicate_face")) {
                    current=Mode::manager; clear_capture();
                }
            }
        }
        if(action=="password_redeem" && !strcmp(rejected,"rate_limited")) {
            close_mode(now,"Quá nhiều lần đăng nhập sai. Chờ 5 phút rồi thử lại.");
        } else message=detail ? detail :
                  action=="password_redeem" && !strcmp(rejected,"auth") ? "Ủy quyền mật khẩu đã hết hạn. Hãy thử lại." :
                  !strcmp(rejected,"auth") ? "Hãy xác thực lại tài khoản Quản lý." :
                  !strcmp(rejected,"id_conflict") ? "Dữ liệu bị trùng hoặc đã thay đổi. Hãy tải lại danh sách và kiểm tra." :
                  "Máy chủ từ chối yêu cầu. Hãy kiểm tra thông tin đã nhập.";
    } else if(!reply) {
        message="Máy chủ chưa phản hồi. Hãy thử lại.";
    } else if(action=="verify" || action=="password_redeem") {
        const char *token=field(reply,"session_token"), *proof=field(reply,"delete_proof");
        if(token) session_token=token;
        if(proof) {
            delete_proof=proof;
            auto *seconds=cJSON_GetObjectItemCaseSensitive(reply,"expires_in");
            proof_until=now+(cJSON_IsNumber(seconds) ? std::min(30,seconds->valueint):0)*1000000LL;
        }
        if(token || proof) { current=Mode::manager; clear_capture(); nonce.clear(); message.clear(); }
    } else if(committed) {
        committed_revision=expected_revision; cache_applied=applied; current=Mode::manager;
        clear_pending_change(); clear_capture(); delete_proof.clear();
        message=applied ? "Đã lưu và cập nhật thiết bị.":"Máy chủ đã lưu. Thiết bị chưa cập nhật.";
    }
    if((reply && !rejected) || applied) last_action=now;
    auto *body=state();
    if(committed) cJSON_AddBoolToObject(body,"change_committed",true);
    if(action=="list" && reply) {
        auto *people=cJSON_GetObjectItemCaseSensitive(reply,"employees");
        if(cJSON_IsArray(people)) cJSON_AddItemToObject(body,"employees",cJSON_Duplicate(people,true));
    }
    cJSON_Delete(reply); xSemaphoreGive(mutex); return respond(request,body);
}
}

void start(const std::string &device_id,const std::string &api_url,Request request,ApplyGallery apply) {
    mutex=xSemaphoreCreateMutex(); if(!mutex) return;
    device=device_id; server_url=api_url; remote=request; apply_gallery=apply;
    httpd_config_t config=HTTPD_DEFAULT_CONFIG(); config.stack_size=16384; config.max_uri_handlers=5;
    config.recv_wait_timeout=3; config.send_wait_timeout=3; config.lru_purge_enable=true;
    httpd_handle_t server=nullptr;
    if(httpd_start(&server,&config)!=ESP_OK) { ESP_LOGE("local_manager","Local control unavailable"); return; }
    httpd_uri_t index={}; index.uri="/"; index.method=HTTP_GET; index.handler=root;
    httpd_uri_t session={}; session.uri="/"; session.method=HTTP_HEAD; session.handler=root;
    httpd_uri_t info={}; info.uri="/status"; info.method=HTTP_GET; info.handler=status;
    httpd_uri_t camera={}; camera.uri="/preview"; camera.method=HTTP_GET; camera.handler=preview;
    httpd_uri_t actions={}; actions.uri="/manager"; actions.method=HTTP_POST; actions.handler=command;
    httpd_register_uri_handler(server,&index); httpd_register_uri_handler(server,&info);
    httpd_register_uri_handler(server,&camera); httpd_register_uri_handler(server,&actions);
    httpd_register_uri_handler(server,&session);
}
FrameObservation::FrameObservation(const hybrid_core::Input &input,const hybrid_core::Result &result,int64_t now) {
    if(!mutex) return;
    xSemaphoreTake(mutex,portMAX_DELAY);
    locked=true;
    expire(now);
    paused_=current!=Mode::attendance || input.captured<=attendance_after;
    if(current==Mode::enrolling) enrollment_quality_status=input.quality_status;
    if(!operation_busy && !face_ready && input.valid && input.captured>capture_after && now-input.captured<3000000) {
        if((current==Mode::authenticating || current==Mode::reauthenticating) && !nonce.empty() &&
           result.status=="matched" && result.manager) { captured_face=result; face_ready=true; }
        if(current==Mode::enrolling) { memcpy(enrollment,input.vector,sizeof(enrollment)); face_ready=true; }
    }
}
FrameObservation::~FrameObservation() { if(locked) xSemaphoreGive(mutex); }
void FrameObservation::report_attendance(const hybrid_core::Input &input, const hybrid_core::Result &result,
                                         const char *event_status, const std::string &event_id) const {
    if (!locked || paused_) return;
    if (result.status=="matched" && !event_id.empty() && !strcmp(event_status,"saved")) {
        attendance.check_in_at=esp_timer_get_time();
        attendance.check_in_id=event_id;
        attendance.check_in_name=result.name;
    }
    if (attendance.captured<=attendance_after || attendance.status!=result.status ||
        attendance.name!=result.name || strcmp(event_status,"none")) {
        attendance.event_status=event_status;
        attendance.event_id=event_id;
    }
    attendance.captured=input.captured;
    attendance.status=result.status;
    attendance.name=result.name;
    attendance.quality=input.quality_status;
}
void attendance_sync(int pending, const std::string &error, const std::string &ack_id, bool wifi, bool syncing) {
    if (!mutex) return;
    xSemaphoreTake(mutex,portMAX_DELAY);
    attendance.pending=pending;
    attendance.sync_error=error;
    attendance.ack_id=ack_id;
    attendance.wifi=wifi;
    attendance.syncing=syncing;
    xSemaphoreGive(mutex);
}
void tick(int64_t now) { if(mutex) { xSemaphoreTake(mutex,portMAX_DELAY); expire(now); xSemaphoreGive(mutex); } }
const char *mode() {
    if(!mutex) return "unavailable";
    xSemaphoreTake(mutex,portMAX_DELAY); const char *value=mode_name(); xSemaphoreGive(mutex); return value;
}
uint64_t face_check_interval_us() {
    if(!mutex || xSemaphoreTake(mutex,0)!=pdTRUE) return 1000000;
    const bool authenticating=current==Mode::authenticating || current==Mode::reauthenticating;
    xSemaphoreGive(mutex);
    return authenticating ? 500000 : 1000000;
}
}
