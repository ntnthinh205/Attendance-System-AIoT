#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <iterator>
namespace hybrid_core {
constexpr size_t MAX_RECORDS = 50;
constexpr int64_t ATTENDANCE_SCAN_PAUSE_US = 3000000;
#pragma pack(push, 1)
struct Header { char magic[8]; char revision[64]; float threshold; float margin; uint32_t count; };
struct Record { char id[64]; char name[320]; uint32_t version, template_version; uint8_t role, reserved[3]; float vector[512]; };
#pragma pack(pop)
static_assert(sizeof(Header) == 84 && sizeof(Record) == 2444);
constexpr size_t MODEL_TAG_SIZE = 32;
constexpr size_t MAX_GALLERY = sizeof(Header) + MAX_RECORDS * sizeof(Record) + MODEL_TAG_SIZE;
static_assert(MAX_GALLERY <= 128 * 1024);
struct Input {
    float vector[512]; bool valid; bool no_face; int64_t captured, capture_ms;
    uint32_t quality_generation; char quality_status[24]; uint8_t *jpeg; size_t jpeg_size;
};
struct Result {
    std::string status="unavailable", id, name, revision, source="edge";
    float score=0; uint32_t version=0, template_version=0; bool manager=false;
};

class AttendanceScanPause {
    int64_t resume_at=0;
public:
    void saved(const Result &result, int64_t now) {
        if (result.status=="matched") resume_at=now+ATTENDANCE_SCAN_PAUSE_US;
    }
    bool blocks(int64_t captured) const { return captured<resume_at; }
};

inline bool valid_gallery(const uint8_t *data, size_t length, const char *model="MBF_S8_V1") {
    if (length < sizeof(Header) || length > MAX_GALLERY) return false;
    const auto *h = reinterpret_cast<const Header *>(data);
    const bool custom = strcmp(model,"MBF_S8_V1") != 0;
    const size_t records_end = sizeof(Header) + h->count*sizeof(Record);
    if (memcmp(h->magic,custom ? "FACE5124" : "MBF512V3",8) || h->count>MAX_RECORDS ||
        length!=records_end+(custom ? MODEL_TAG_SIZE : 0) ||
        !std::isfinite(h->threshold) || h->threshold < -1 || h->threshold > 1 ||
        !std::isfinite(h->margin) || h->margin<0 || h->margin>2) return false;
    if (custom && (!h->count || strlen(model)!=MODEL_TAG_SIZE-1 ||
                   memcmp(data+records_end,model,MODEL_TAG_SIZE))) return false;
    for (char c : h->revision) if (!((c>='0' && c<='9') || (c>='a' && c<='f'))) return false;
    const auto *records = reinterpret_cast<const Record *>(data+sizeof(Header));
    bool manager=false;
    for (uint32_t i=0;i<h->count;++i) {
        const auto &r=records[i];
        if (!r.id[0] || !r.name[0] || !memchr(r.id,0,sizeof(r.id)) || !memchr(r.name,0,sizeof(r.name))) return false;
        if (!r.version || !r.template_version || r.role>1 || r.reserved[0] || r.reserved[1] || r.reserved[2]) return false;
        manager |= r.role==1;
        float norm=0;
        for (float v:r.vector) { if (!std::isfinite(v)) return false; norm+=v*v; }
        if (norm<.9f || norm>1.1f) return false;
        for (uint32_t j=0;j<i;++j) if (!strcmp(r.id,records[j].id)) return false;
    }
    return !custom || manager;
}
inline Result edge_match(const Input &input, const uint8_t *gallery) {
    Result result;
    if (!gallery) return result;
    const auto *h=reinterpret_cast<const Header *>(gallery);
    result.revision.assign(h->revision,64);
    if (!h->count) { result.status="unknown"; return result; }
    const auto *records=reinterpret_cast<const Record *>(gallery+sizeof(Header));
    float best=-2,second=-2;
    const Record *winner=nullptr;
    for (uint32_t i=0;i<h->count;++i) {
        float dot=0,norm=0;
        for (int k=0;k<512;++k) { dot+=input.vector[k]*records[i].vector[k]; norm+=records[i].vector[k]*records[i].vector[k]; }
        float score=dot/std::sqrt(norm);
        if (score>best) { second=best; best=score; winner=&records[i]; } else second=std::max(second,score);
    }
    result.score=std::clamp(best,-1.f,1.f);
    if (winner && best>=h->threshold && (second==-2 || best-second>=h->margin)) {
        result.status="matched"; result.id=winner->id; result.name=winner->name;
        result.version=winner->version; result.template_version=winner->template_version; result.manager=winner->role==1;
    }
    else result.status="unknown";
    return result;
}

// C13: elapsed time alone never rearms a person who remains in front of the camera.
class Presence {
    std::string identity;
    int64_t absent_since=-1;
    int64_t last_observed=-1;
    bool saved=false;
public:
    bool observe(const Result &result, bool no_face, int64_t now) {
        if (last_observed>=0 && now-last_observed>3000000) absent_since=-1;
        last_observed=now;
        if (no_face) {
            if (absent_since<0) absent_since=now;
            if (now-absent_since>=2000000) { identity.clear(); saved=false; }
            return false;
        }
        absent_since=-1;
        if (result.status!="matched" && result.status!="unknown") return false;
        const std::string next=result.status=="unknown" ? "unknown":"id:"+result.id;
        if (next!=identity) { identity=next; saved=false; }
        return !saved;
    }
    void committed() { saved=true; }
};
}
