#include "hybrid_match.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <cassert>
int main(int argc,char **argv) {
    using namespace hybrid_core;
    Presence presence;
    Result person; person.status="matched"; person.id="a";
    Result invalid;
    assert(presence.observe(person,false,0));
    // Storage failure must permit retry on the next valid observation.
    assert(presence.observe(person,false,1000000));
    presence.committed();
    assert(!presence.observe(person,false,61000000));
    assert(!presence.observe(invalid,true,62000000));
    assert(!presence.observe(invalid,true,63000000));
    assert(!presence.observe(person,false,63500000)); // Absence shorter than two seconds.
    assert(!presence.observe(invalid,true,64000000));
    assert(!presence.observe(invalid,false,65000000)); // Bad quality is not no-face.
    assert(!presence.observe(invalid,true,66000000));
    assert(!presence.observe(invalid,true,67000000));
    assert(!presence.observe(invalid,true,68000000));
    assert(presence.observe(person,false,69000000));
    presence.committed();
    Result unknown; unknown.status="unknown";
    assert(presence.observe(unknown,false,70000000));
    presence.committed();
    assert(!presence.observe(unknown,false,71000000));
    assert(presence.observe(person,false,72000000)); // Identity change rearms immediately.
    presence.committed();
    assert(!presence.observe(invalid,true,73000000));
    assert(!presence.observe(invalid,true,83000000)); // Missing camera observations are not continuous absence.
    assert(!presence.observe(person,false,84000000));
    AttendanceScanPause scan_pause;
    assert(!scan_pause.blocks(1000000));
    scan_pause.saved(person,1000000);
    assert(scan_pause.blocks(3999999));
    assert(!scan_pause.blocks(4000000));
    scan_pause.saved(unknown,4000000);
    assert(!scan_pause.blocks(4000000));
    assert(!presence.observe(person,false,89000000));
    if (argc!=2) return 1;
    std::ifstream stream(argv[1],std::ios::binary);
    std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(stream)),{});
    if (!hybrid_core::valid_gallery(bytes.data(),bytes.size())) return 2;
    auto *records=reinterpret_cast<const hybrid_core::Record *>(bytes.data()+sizeof(hybrid_core::Header));
    hybrid_core::Input input={};
    Header empty=*reinterpret_cast<const Header *>(bytes.data());
    empty.count=0;
    assert(edge_match(input,reinterpret_cast<const uint8_t *>(&empty)).status=="unknown");
    std::copy(records[0].vector,records[0].vector+512,input.vector);
    auto result=hybrid_core::edge_match(input,bytes.data());
    std::cout<<result.status<<" "<<result.id<<"\n";
    if (result.status!="matched" || result.id!="person-a") return 3;
    assert(result.manager && result.version==7 && result.template_version==3);
    std::fill(input.vector,input.vector+512,0.f); input.vector[511]=1;
    if (hybrid_core::edge_match(input,bytes.data()).status!="unknown") return 4;
    auto duplicate=bytes;
    duplicate.insert(duplicate.end(),bytes.begin()+sizeof(Header),bytes.end());
    reinterpret_cast<Header *>(duplicate.data())->count=2;
    assert(!valid_gallery(duplicate.data(),duplicate.size()));
    auto old=bytes;
    old[7]='1';
    assert(!valid_gallery(old.data(),old.size()));
    constexpr char configured_model[]="custom_aaaaaaaaaaaaaaaaaaaaaaaa";
    constexpr char different_model[]="custom_bbbbbbbbbbbbbbbbbbbbbbbb";
    auto custom=bytes;
    memcpy(custom.data(),"FACE5124",8);
    custom.insert(custom.end(),configured_model,configured_model+sizeof(configured_model));
    assert(valid_gallery(custom.data(),custom.size(),configured_model));
    assert(!valid_gallery(custom.data(),custom.size()));
    assert(!valid_gallery(custom.data(),custom.size(),different_model));
    assert(!valid_gallery(bytes.data(),bytes.size(),configured_model));
    assert(!valid_gallery(custom.data(),custom.size()-1,configured_model));
    bytes[0]='X';
    if (hybrid_core::valid_gallery(bytes.data(),bytes.size())) return 5;
    return 0;
}
