#include "camera_stream.h"
#ifndef INITIAL_ENROLLMENT
#include "hybrid_recognition.h"
#endif

void app_main(void)
{
#ifndef INITIAL_ENROLLMENT
    camera_preview_init();
    hybrid_recognition_start();
#endif
    camera_stream_run();
}
