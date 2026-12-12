#include "Memory.h"
#include "types.h"
extern "C" {
u32 sm64ds_asset_metadata(u32 handle, u32 output);
u32 sm64ds_asset_read(u32 handle, u32 destination, u32 capacity);
u32 sm64ds_asset_read_prefix(u32 handle, u32 destination, u32 capacity);
void DecompressLZ16(const void *, void *);

// Platform replacement for the cartridge file/archive reader. Source handles
// and archive ranges are resolved by the validated index from the owned ROM.
static void *loadFile(int handle) {
    u32 info[4];
    if (!sm64ds_asset_metadata((u32)handle, (u32)info)) return 0;
    void *stored = Memory::Allocate(info[0] ? info[0] : 4, 0x20);
    if (!stored) return 0;
    if (!sm64ds_asset_read((u32)handle, (u32)stored, info[0])) {
        Memory::Deallocate(stored); return 0;
    }
    if (!info[2]) return stored;
    void *decoded = Memory::Allocate(info[1] ? info[1] : 4);
    if (decoded) DecompressLZ16(static_cast<u8 *>(stored) + 4, decoded);
    Memory::Deallocate(stored);
    return decoded;
}
void *func_0201818c(u32 handle, int flush) {
    void *file = loadFile((int)handle);
    if (file && flush) __atomic_thread_fence(__ATOMIC_SEQ_CST);
    return file;
}
void *LoadFile(int handle) { return func_0201818c((u32)handle, 1); }
void *func_0201817c(int handle) { return func_0201818c((u32)handle, 0); }
int func_02018270(u32 handle, int destination, int limit) {
    u32 info[4];
    if (!destination || !sm64ds_asset_metadata(handle, (u32)info)) return 0;
    u32 count = info[0];
    if (limit >= 0 && (u32)limit < count) count = limit;
    return (int)sm64ds_asset_read_prefix(handle, (u32)destination, count);
}
// The original LoadFileAt reads stored bytes; decompression belongs to LoadFile
// and LoadCompressedFileAt. Keep raw/prefix reads separate from decoded loads.
int LoadFileAt(int handle, int destination) { return func_02018270((u32)handle, destination, -1); }
}
