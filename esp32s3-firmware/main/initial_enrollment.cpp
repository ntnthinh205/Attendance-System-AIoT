#include "initial_enrollment.h"
#include "edge_settings.h"
#include "driver/usb_serial_jtag.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "psa/crypto.h"
#include <cstdio>
#include <cstring>

namespace {
constexpr char command_prefix[] = "ENROLL1 ";
constexpr size_t nonce_size = 16;
constexpr size_t command_size = sizeof(command_prefix) - 1 + nonce_size;
constexpr size_t payload_size = 512 * sizeof(float);
constexpr int64_t capture_timeout_us = 45000000;
static_assert(sizeof(float) == 4);

char nonce[nonce_size + 1];
int64_t armed_at = 0;
const char *last_status = nullptr;

void report_status(const char *status) {
    char response[96];
    int length = std::snprintf(response, sizeof(response), "\n@ENROLL1 %s STATUS %s\n", nonce, status);
    if (length > 0 && size_t(length) < sizeof(response)) {
        flockfile(stdout);
        usb_serial_jtag_write_bytes(response, length, pdMS_TO_TICKS(250));
        funlockfile(stdout);
    }
}

bool active() {
    if (armed_at && esp_timer_get_time() - armed_at >= capture_timeout_us) {
        report_status("capture_timeout");
        armed_at = 0;
    }
    return armed_at != 0;
}
}

bool initial_enrollment_frame(int64_t captured) {
    static char command[command_size + 1];
    static size_t used = 0;
    char incoming[64];
    const int count = usb_serial_jtag_read_bytes(incoming, sizeof(incoming), 0);
    for (int i = 0; i < count; ++i) {
        if (incoming[i] == '\n') {
            if (used == command_size && !memcmp(command, command_prefix, sizeof(command_prefix) - 1) &&
                strspn(command + sizeof(command_prefix) - 1, "0123456789abcdef") == nonce_size) {
                memcpy(nonce, command + sizeof(command_prefix) - 1, nonce_size);
                armed_at = esp_timer_get_time();
                last_status = nullptr;
            }
            used = 0;
            command[command_size] = '\0';
        } else if (used < sizeof(command)) {
            if (used < command_size) command[used] = incoming[i];
            ++used;
        }
    }
    return active() && captured > armed_at;
}

void initial_enrollment_result(const float *embedding, const char *status) {
    if (!active()) return;
    if (!embedding) {
        if (!last_status || strcmp(last_status, status) != 0) report_status(status);
        last_status = status;
        return;
    }

    armed_at = 0;
    uint8_t digest[32];
    size_t written = 0;
    if (psa_crypto_init() != PSA_SUCCESS ||
        psa_hash_compute(PSA_ALG_SHA_256, reinterpret_cast<const uint8_t *>(embedding), payload_size,
                         digest, sizeof(digest), &written) != PSA_SUCCESS || written != sizeof(digest)) {
        report_status("capture_error");
        return;
    }
    char hex[2 * sizeof(digest) + 1] = {};
    for (size_t i = 0; i < sizeof(digest); ++i) {
        constexpr char alphabet[] = "0123456789abcdef";
        hex[2 * i] = alphabet[digest[i] >> 4];
        hex[2 * i + 1] = alphabet[digest[i] & 15];
    }
    // Keep the binary reply whole and out of the camera/log text stream.
    constexpr size_t header_size = 160;
    char response[header_size + payload_size];
    int length = std::snprintf(response, header_size, "\n@ENROLL1 %s DATA %s %s\n", nonce, EDGE_FACE_MODEL, hex);
    if (length <= 0 || size_t(length) >= header_size) return;
    memcpy(response + length, embedding, payload_size);
    flockfile(stdout);
    usb_serial_jtag_write_bytes(response, length + payload_size, pdMS_TO_TICKS(1500));
    funlockfile(stdout);
}
