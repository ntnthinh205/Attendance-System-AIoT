#pragma once
#include "hybrid_match.h"

namespace local_manager {
using Request = bool (*)(const char *, const char *, char **, int *, size_t);
using ApplyGallery = bool (*)(const char *);
void start(const std::string &device_id, const std::string &server_url, Request request, ApplyGallery apply);
// Keeps the mode fixed until inference finishes processing this frame locally.
class FrameObservation {
    bool locked=false;
    bool paused_=false;
public:
    FrameObservation(const hybrid_core::Input &input, const hybrid_core::Result &result, int64_t now);
    ~FrameObservation();
    FrameObservation(const FrameObservation &)=delete;
    FrameObservation &operator=(const FrameObservation &)=delete;
    bool paused() const { return paused_; }
    void report_attendance(const hybrid_core::Input &input, const hybrid_core::Result &result,
                           const char *event_status, const std::string &event_id) const;
};
void attendance_sync(int pending, const std::string &error, const std::string &ack_id, bool wifi, bool syncing);
void tick(int64_t now);
const char *mode();
uint64_t face_check_interval_us();
}
