#pragma once
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { CAMERA_PREVIEW_BYTES = 32 * 1024 };
void camera_preview_init(void);
size_t camera_preview_copy(uint8_t *output, int64_t after);
void camera_stream_run(void);

#ifdef __cplusplus
}
#endif
