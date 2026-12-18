#include "detection_queue.h"
#include <cassert>
#include <string>
#include <vector>
int main() {
    using namespace detection_queue;
    Queue queue;
    std::vector<uint8_t> payload(PAYLOAD_BYTES), jpeg(JPEG_BYTES,42);
    std::string metadata(METADATA_BYTES,'m');
    assert(!queue.push("unavailable","x",1,jpeg.data(),1,0,0));
    queue.initialize(payload.data());
    assert(!queue.push("oversized",metadata.data(),METADATA_BYTES+1,jpeg.data(),1,0,0));
    assert(!queue.push("oversized","x",1,jpeg.data(),JPEG_BYTES+1,0,0));
    for(size_t i=0;i<CAPACITY;++i) {
        std::string id="event-"+std::to_string(i);
        assert(queue.push(id.c_str(),metadata.data(),metadata.size(),jpeg.data(),jpeg.size(),100+i,i));
    }
    auto before=payload;
    assert(!queue.push("overflow","y",1,jpeg.data(),1,500,20));
    assert(before==payload && queue.size()==20);
    assert(!queue.acknowledge("different") && !queue.acknowledge(nullptr));
    assert(std::string(queue.front()->id)=="event-0" && queue.size()==20);
    assert(queue.front()->created_us==100 && queue.front()->pending_ahead==0);
    assert(queue.acknowledge("event-0"));
    assert(!queue.acknowledge("event-0"));
    assert(queue.push("wrapped","z",1,jpeg.data(),1,500,19));
    for(size_t i=1;i<CAPACITY;++i) {
        std::string id="event-"+std::to_string(i);
        assert(std::string(queue.front()->id)==id);
        assert(queue.front()->metadata_size==512 && queue.front()->jpeg_size==32768);
        assert(queue.front()->created_us==static_cast<int64_t>(100+i) && queue.front()->pending_ahead==i);
        assert(queue.acknowledge(id.c_str()));
    }
    assert(std::string(queue.front()->id)=="wrapped");
    assert(queue.front()->created_us==500 && queue.front()->pending_ahead==19);
    assert(*queue.metadata()=='z' && *queue.image()==42);
    assert(queue.acknowledge("wrapped") && !queue.front() && !queue.size());

    assert(queue.push("rejected","a",1,jpeg.data(),1,501,0));
    queue.defer_head(1000);
    assert(!queue.select_due(999));
    assert(queue.push("later","b",1,jpeg.data(),1,502,1));
    assert(queue.select_due(999) && std::string(queue.front()->id)=="later");
    assert(!queue.acknowledge("rejected") && *queue.metadata()=='b');
    assert(queue.acknowledge("later") && queue.size()==1);
    assert(queue.select_due(1000) && std::string(queue.front()->id)=="rejected");
    assert(*queue.metadata()=='a' && *queue.image()==42 && queue.acknowledge("rejected"));
}
