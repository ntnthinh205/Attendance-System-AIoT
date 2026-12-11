#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void hybrid_recognition_start(void);
bool hybrid_recognition_scan_paused(int64_t captured);
/* Takes ownership of jpeg, including when the queue is unavailable or the input is rejected. */
void hybrid_recognition_submit(const float *embedding, int dimensions, bool no_face,
                               const char *quality_status, uint8_t *jpeg, size_t jpeg_size,
                               int64_t captured, int64_t capture_ms);
#ifdef __cplusplus
}
#endif
