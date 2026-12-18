#pragma once
#include <cstdint>

bool initial_enrollment_frame(int64_t captured);
void initial_enrollment_result(const float *embedding, const char *status);
