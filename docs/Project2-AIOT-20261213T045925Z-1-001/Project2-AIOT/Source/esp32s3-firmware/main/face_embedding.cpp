#include "face_embedding.h"
#ifdef INITIAL_ENROLLMENT
#include "initial_enrollment.h"
#else
#include "hybrid_recognition.h"
#include "local_manager.h"
#include <sys/time.h>
#endif
#include "face_quality_settings.h"
#include "edge_settings.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include "human_face_detect.hpp"
#include "human_face_recognition.hpp"
#include "img_converters.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#if EDGE_CUSTOM_MODEL
extern const char configured_face_start[] asm("_binary_configured_face_espdl_start");
#endif

namespace {
struct Frame { uint8_t *jpeg; size_t len; uint16_t width; uint16_t height; int64_t captured, capture_ms; };
QueueHandle_t queue = nullptr;
void worker(void *)
{
    HumanFaceDetect detector(HumanFaceDetect::MSRMNP_S8_V1, false);
#if EDGE_CUSTOM_MODEL
    dl::Model model(configured_face_start, fbs::MODEL_LOCATION_IN_FLASH_RODATA, 0,
                    dl::MEMORY_MANAGER_GREEDY, nullptr, false);
    auto *input = model.get_inputs().size() == 1 ? model.get_inputs().begin()->second : nullptr;
    auto *output = model.get_outputs().size() == 1 ? model.get_outputs().begin()->second : nullptr;
    const bool ready = input && output && input->dtype == dl::DATA_TYPE_INT8 && output->dtype == dl::DATA_TYPE_INT8 &&
                       input->shape == std::vector<int>{1, 112, 112, 3} && output->shape == std::vector<int>{1, 512};
    std::unique_ptr<dl::image::FeatImagePreprocessor> preprocess;
    std::unique_ptr<dl::feat::FeatPostprocessor> postprocess;
    if (ready) {
        model.minimize();
        preprocess.reset(new dl::image::FeatImagePreprocessor(
            &model, {127.5, 127.5, 127.5}, {127.5, 127.5, 127.5}, true));
        postprocess.reset(new dl::feat::FeatPostprocessor(&model));
    } else {
        ESP_LOGE("face_ai", "Configured face model could not initialize with the required INT8 tensors");
    }
#else
    HumanFaceFeat model(HumanFaceFeat::MBF_S8_V1, false);
    const bool ready = model.get_feat_len() == 512;
#endif
    ESP_LOGI("face_ai", "%s %s dimensions=%d evaluation=%d free_psram=%u", EDGE_FACE_MODEL,
             ready ? "READY" : "UNAVAILABLE", ready ? 512 : 0, EDGE_MODEL_EVALUATION,
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
    auto *rgb = static_cast<uint8_t *>(heap_caps_malloc(320 * 240 * 3, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    if (!rgb) {
        ESP_LOGE("face_ai", "RGB allocation failed");
        // Drain submitted frames so the preview can continue without leaks.
        Frame frame;
        while (true) { if (xQueueReceive(queue, &frame, portMAX_DELAY)) free(frame.jpeg); }
    }
    Frame frame;
    while (true) {
        if (!xQueueReceive(queue, &frame, portMAX_DELAY)) continue;
#ifdef INITIAL_ENROLLMENT
        if (!initial_enrollment_frame(frame.captured)) {
#else
        if (hybrid_recognition_scan_paused(frame.captured)) {
#endif
            free(frame.jpeg);
            continue;
        }
#ifndef INITIAL_ENROLLMENT
        const int64_t start = esp_timer_get_time();
#endif
        bool decoded = fmt2rgb888(frame.jpeg, frame.len, PIXFORMAT_JPEG, rgb);
        if (!decoded) { free(frame.jpeg); ESP_LOGW("face_ai", "JPEG decode failed"); continue; }
        dl::image::img_t img = {.data = rgb, .width = frame.width, .height = frame.height,
                               .pix_type = dl::image::DL_IMAGE_PIX_TYPE_RGB888};
        auto &faces = detector.run(img);
#ifndef INITIAL_ENROLLMENT
        const int64_t detected = esp_timer_get_time();
        if (hybrid_recognition_scan_paused(frame.captured)) {
            free(frame.jpeg);
            continue;
        }
#endif
        // Require exactly one person to avoid associating an embedding with the wrong person.
        dl::TensorBase *feat = nullptr;
        face_quality::Result quality;
        if (faces.size() > 1) quality.status="multiple_faces";
        if (faces.size() == 1) {
            const auto &face=faces.front();
            quality=face_quality::evaluate(face.box.data(), face.box.size(), face.keypoint.data(), face.keypoint.size(),
                                           face.score, frame.width, frame.height, FACE_QUALITY_CONFIG);
            quality=face_quality::evaluate_pixels(quality,rgb,size_t(frame.width)*frame.height*3,
                                                   frame.width,frame.height,face.box.data(),FACE_QUALITY_CONFIG);
            if (quality.accepted && ready) {
#if EDGE_CUSTOM_MODEL
                preprocess->preprocess(img, face.keypoint);
                model.run();
                feat=postprocess->postprocess();
#else
                feat=model.run(img, face.keypoint);
#endif
            }
        }
#ifndef INITIAL_ENROLLMENT
        const int64_t finished = esp_timer_get_time();
#endif
        float norm2 = 0;
#ifdef INITIAL_ENROLLMENT
        if (feat && feat->get_size() != 512) feat = nullptr;
#endif
        if (feat) {
            const float *values = feat->get_element_ptr<float>();
            for (int i = 0; i < feat->get_size(); ++i) norm2 += values[i] * values[i];
            if (!std::isfinite(norm2) || norm2 < 0.9f || norm2 > 1.1f) feat = nullptr;
        }
        if (quality.accepted && !feat) { quality.accepted=false; quality.status="embedding_failed"; }
#ifdef INITIAL_ENROLLMENT
        initial_enrollment_result(feat ? feat->get_element_ptr<float>() : nullptr, quality.status);
        free(frame.jpeg);
#else
        if (!feat) { free(frame.jpeg); frame.jpeg=nullptr; frame.len=0; }
        hybrid_recognition_submit(feat ? feat->get_element_ptr<float>() : nullptr, feat ? feat->get_size() : 0,
                                  faces.empty(),quality.status,frame.jpeg,frame.len,frame.captured,frame.capture_ms);
        // Keep the JSON record atomic relative to camera JPEG records.
        flockfile(stdout);
        printf("\n@FACE:{\"model\":\"%s\",\"faces\":%u,\"detect_ms\":%.1f,\"embedding_ms\":%.1f,\"dimensions\":%d",
               EDGE_FACE_MODEL, (unsigned)faces.size(), (detected-start)/1000., (finished-detected)/1000., feat ? feat->get_size() : 0);
        printf(",\"embedding_norm\":");
        if (feat) printf("%.5f", std::sqrt(norm2)); else printf("null");
        printf(",\"image_width\":%u,\"image_height\":%u,\"boxes\":[", frame.width, frame.height);
        bool first = true;
        for (const auto &face : faces) {
            if (face.box.size() < 4) continue;
            printf("%s{\"x1\":%d,\"y1\":%d,\"x2\":%d,\"y2\":%d,\"score\":%.3f}",
                   first ? "" : ",", face.box[0], face.box[1], face.box[2], face.box[3], face.score);
            first = false;
        }
        printf("],\"quality\":{\"accepted\":%s,\"status\":\"%s\",\"width_ratio\":%.3f,\"height_ratio\":%.3f,\"roll_degrees\":%.1f,\"yaw_ratio\":%.3f,\"nose_height_ratio\":%.3f,"
               "\"min_width_ratio\":%.3f,\"min_height_ratio\":%.3f,\"max_roll_degrees\":%.1f,\"laplacian_variance\":%.1f,\"mean_luma\":%.1f,\"clipped_ratio\":%.3f}}\n",
               quality.accepted ? "true":"false", quality.status, quality.width_ratio, quality.height_ratio,
               quality.roll_degrees, quality.yaw_ratio, quality.nose_height_ratio,
               FACE_QUALITY_CONFIG.min_width_ratio, FACE_QUALITY_CONFIG.min_height_ratio, FACE_QUALITY_CONFIG.max_roll_degrees,
               quality.laplacian_variance,quality.mean_luma,quality.clipped_ratio);
        fflush(stdout);
        funlockfile(stdout);
#endif
    }
}
}
extern "C" void face_embedding_start(void)
{
    queue = xQueueCreate(1, sizeof(Frame));
    if (!queue) { ESP_LOGE("face_ai", "Queue allocation failed"); return; }
    if (xTaskCreatePinnedToCore(worker, "face_embedding", 12288, nullptr, 4, nullptr, 1) != pdPASS) {
        vQueueDelete(queue); queue = nullptr;
        ESP_LOGE("face_ai", "Task allocation failed");
    }
}
extern "C" void face_embedding_submit(const camera_fb_t *fb)
{
    static int64_t last = 0;
    const int64_t now = esp_timer_get_time();
    if (!queue) return;
#ifdef INITIAL_ENROLLMENT
    const int64_t interval = 250000;
#else
    const int64_t interval = static_cast<int64_t>(local_manager::face_check_interval_us());
#endif
    if (now - last < interval ||
        fb->width != 320 || fb->height != 240 ||
        fb->format != PIXFORMAT_JPEG || uxQueueMessagesWaiting(queue)) return;
    int64_t captured=int64_t(fb->timestamp.tv_sec)*1000000+fb->timestamp.tv_usec;
    if (captured<=0 || captured>now || now-captured>3000000) return;
#ifdef INITIAL_ENROLLMENT
    const int64_t capture_ms = 0;
#else
    if (hybrid_recognition_scan_paused(captured)) return;
    timeval wall={}; gettimeofday(&wall,nullptr);
    int64_t capture_ms=wall.tv_sec>1700000000 ? int64_t(wall.tv_sec)*1000+wall.tv_usec/1000-(now-captured)/1000:0;
#endif
    last = now;
    Frame frame{static_cast<uint8_t *>(heap_caps_malloc(fb->len, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)),
                fb->len, (uint16_t)fb->width, (uint16_t)fb->height,captured,capture_ms};
    if (!frame.jpeg) return;
    memcpy(frame.jpeg, fb->buf, fb->len);
    if (xQueueSend(queue, &frame, 0) != pdTRUE) free(frame.jpeg);
}
