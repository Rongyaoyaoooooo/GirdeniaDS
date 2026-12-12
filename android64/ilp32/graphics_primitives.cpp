#include "types.h"
extern "C" {
void GXi_NopClearFifo128_(u32 address) {
    auto *port = reinterpret_cast<volatile u32 *>(address);
    for (unsigned word = 0; word < 128; ++word) *port = 0;
}
void GX_SendFifo48B(const void *source, void *destination) {
    const auto *words = static_cast<const u32 *>(source);
    auto *port = static_cast<volatile u32 *>(destination);
    // The SDK burst uses adjacent aliases of one streaming geometry port.
    // The native command API consumes the same twelve words at that port.
    for (unsigned word = 0; word < 12; ++word) *port = words[word];
}
}
