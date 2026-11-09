#pragma once
#include "hybrid_match.h"

namespace local_manager {
using Request = bool (*)(const char *, const char *, char **, int *, size_t);
using ApplyGallery = bool (*)(const char *);
void start(const std::string &device_id, Request request, ApplyGallery apply);
// Called from inference, never performs network I/O. Rejects frames spanning a mode change.
bool observe(const hybrid_core::Input &input, const hybrid_core::Result &result, int64_t now);
void tick(int64_t now);
const char *mode();
}
