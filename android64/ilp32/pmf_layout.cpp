#include "fBase_c.h"
static_assert(sizeof(void *) == 4 && sizeof(fBase_c::ProcessFunction) == 8,
              "Cartridge pointer and member-pointer layouts");
extern "C" {
fBase_c::ProcessFunction sm64ds_probe_virtual_pmf = &fBase_c::InitResources;
fBase_c::BeforeProcessFunction sm64ds_probe_before_pmf = &fBase_c::BeforeInitResources;
fBase_c::ProcessFunction sm64ds_probe_nonvirtual_pmf = &fBase_c::createPack;
}
