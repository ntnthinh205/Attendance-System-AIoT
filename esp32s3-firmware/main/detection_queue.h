#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <utility>

namespace detection_queue {
constexpr size_t CAPACITY=20, METADATA_BYTES=512, JPEG_BYTES=32768;
constexpr size_t PAYLOAD_BYTES=CAPACITY*(METADATA_BYTES+JPEG_BYTES);
static_assert(PAYLOAD_BYTES==650*1024);

struct Record {
    char id[97]={};
    size_t metadata_size=0, jpeg_size=0;
    int64_t created_us=0, retry_after_us=0;
    uint8_t pending_ahead=0;
};

// Caller owns a PSRAM payload block and serializes push/ACK; the head stays immutable during upload.
class Queue {
    uint8_t *payload=nullptr;
    Record records[CAPACITY];
    uint8_t slots[CAPACITY];
    size_t head=0, used=0;
    void rotate_head() {
        std::swap(slots[(head+used)%CAPACITY],slots[head]);
        head=(head+1)%CAPACITY;
    }
public:
    void initialize(uint8_t *memory) {
        payload=memory;
        for(size_t i=0;i<CAPACITY;++i) slots[i]=i;
    }
    bool ready() const { return payload!=nullptr; }
    size_t size() const { return used; }
    const Record *front() const { return used ? &records[slots[head]]:nullptr; }
    const uint8_t *metadata() const { return payload+slots[head]*(METADATA_BYTES+JPEG_BYTES); }
    const uint8_t *image() const { return metadata()+METADATA_BYTES; }
    bool push(const char *id,const char *metadata,size_t metadata_size,const uint8_t *jpeg,size_t jpeg_size,
              int64_t created_us,uint8_t pending_ahead) {
        if (!payload || used==CAPACITY || !id || !*id || std::strlen(id)>96 || !metadata ||
            !metadata_size || metadata_size>METADATA_BYTES || !jpeg || !jpeg_size || jpeg_size>JPEG_BYTES) return false;
        size_t tail=slots[(head+used)%CAPACITY];
        uint8_t *destination=payload+tail*(METADATA_BYTES+JPEG_BYTES);
        std::memcpy(destination,metadata,metadata_size);
        std::memcpy(destination+METADATA_BYTES,jpeg,jpeg_size);
        std::strcpy(records[tail].id,id);
        records[tail].metadata_size=metadata_size; records[tail].jpeg_size=jpeg_size;
        records[tail].created_us=created_us; records[tail].pending_ahead=pending_ahead;
        records[tail].retry_after_us=0;
        ++used;
        return true;
    }
    bool acknowledge(const char *id) {
        if (!used || !id || std::strcmp(id,front()->id)) return false;
        rotate_head(); --used;
        return true;
    }
    void defer_head(int64_t retry_after_us) {
        if(used) records[slots[head]].retry_after_us=retry_after_us;
    }
    bool select_due(int64_t now) {
        for(size_t i=0;i<used;++i) {
            if(front()->retry_after_us<=now) return true;
            rotate_head();
        }
        return false;
    }
};
}
