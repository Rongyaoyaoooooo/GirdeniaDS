#include "nitro/fs/file.h"
#include "nitro/fs/archive.h"
#include "nitro/os/thread.h"
#include "Heap.h"
#include "Memory.h"
#include "SharedFilePtr.h"
#include "../build/ilp32/filesystem-fixtures.h"
#include "../build/ilp32/font-expected.h"
extern "C" {
OSThreadInfo OSi_ThreadInfo;
OSThread OSi_IdleThread;
OSThread **OSi_CurrentThreadPtr = &OSi_ThreadInfo.current;
OSSwitchThreadCallback OSi_SystemCallbackInSwitchThread;
u16 *data_0209d3b8;
int data_0209d3b0;
FSArchive *data_0209d3b4;
void *data_0209d3c0;
extern const char data_0209a044[] = ":/";
extern const char data_0208ecd8[] = "myFS_ConvertPathToFileID";
extern const char data_0208ec74[] = "myFS_OpenFileFast";
extern const char data_0208eb8c[] = "myFS_OpenFile";
extern const char data_0208eb9c[] = "myFS_ReadFile";
extern const char data_0208edf8[] = "LZ77";
u32 data_0209d3bc;
// This isolated filesystem test observes the three watchdog interactions;
// it does not instantiate or claim to validate the platform timer service.
u8 data_0209d574[68];
static u32 watchdogPhase;
u8 func_0201a9ec(void *p) { if (p == data_0209d574 && watchdogPhase == 0) watchdogPhase = 1; return 1; }
void func_0201a9fc(void *p) { if (p == data_0209d574 && watchdogPhase == 1) watchdogPhase = 2; }
u8 func_0201a96c(void *p, int value) { if (p == data_0209d574 && watchdogPhase == 2 && value == 1) watchdogPhase = 3; return 1; }
[[noreturn]] void sm64ds_platform_panic(u32);
int func_0203d7d4(int) { sm64ds_platform_panic(702); }
void InitializeAssetHandleTable();
u32 FS_TryLoadTable(void *, u32);
int func_0204ee40(void *, const char *, void *);
int func_0204ee10(void *);
void *LoadFile(int);
void *func_0201817c(int);
int LoadFileAt(int, int);
int func_02018270(u32, int, int);
void LoadFont(u8);
void UnloadArchives();
}
extern u8 data_0209d660, data_0209d698;
extern s16 data_0209d6d4;
struct FilesystemResult {
    u32 initialized, tableCached, assetCount, handleChecks, romCrcChecks, romBytes;
    u32 pathChecks, eofChecks, asyncChecks, priorityRestored, watchdogInteractions;
    u32 archives, archiveMembers, archiveCrcChecks, archiveBytes, archiveCacheChecks;
    u32 tablesReleased, heapRestored;
    u32 originalLoadChecks, sharedIdChecks, sharedCrcChecks, sharedReferenceChecks, sharedReleaseChecks;
    u32 rawLoaderChecks, prefixLoaderChecks, unflushedLoaderChecks, primaryFontChecked, secondaryFontChecked, fontStateReset;
};
static u32 crc32(const u8 *data, u32 size) {
    u32 crc = 0xffffffffu;
    for (u32 i = 0; i < size; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
static bool equal(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; } return *a == *b;
}
static OSThread mainThread;
static void checkProductionAsset(FilesystemResult &out, u32 handle, u32 fileId, u32 size, u32 crc) {
    auto *file = static_cast<u8 *>(LoadFile(handle));
    if (!file) return;
    out.originalLoadChecks += crc32(file, size) == crc;
    Memory::Deallocate(file);
    SharedFilePtr shared;
    shared.Construct(handle);
    out.sharedIdChecks += shared.fileID == fileId;
    file = static_cast<u8 *>(shared.LoadFile());
    if (!file) return;
    out.sharedCrcChecks += crc32(file, size) == crc;
    bool references = shared.numRefs == 1 && shared.LoadFile() == file && shared.numRefs == 2;
    shared.Release();
    out.sharedReferenceChecks += references && shared.numRefs == 1 && shared.filePtr == file;
    shared.Release();
    out.sharedReleaseChecks += shared.numRefs == 0 && shared.filePtr == 0;
}
extern "C" void sm64ds_filesystem_probe(void *context) {
    auto &out = *static_cast<FilesystemResult *>(context);
    mainThread.id = 0; mainThread.priority = 16; mainThread.state = OS_THREAD_STATE_READY;
    OSi_ThreadInfo.current = &mainThread; OSi_ThreadInfo.list = &mainThread;
    OSi_ThreadInfo.entry[0] = &mainThread; OSi_ThreadInfo.max_entry = OS_THREAD_MAX_NUM;
    Heap *root = Heap::CreateRootHeap((void *)0x30000000, 0x1000000);
    if (!root) return;
    root->SetDefault();
    const u32 freeBefore = root->MaxAllocationUnitSize();
    FS_Init(FS_DMA_NOT_USE);
    FSArchive *rom = FS_FindArchive("ROM", 3);
    out.initialized = rom != 0;
    if (!rom) return;
    const u32 bytes = FS_TryLoadTable(0, 0);
    void *cache = Memory::Allocate(bytes);
    out.tableCached = FS_TryLoadTable(cache, bytes) == bytes && rom->load_mem == cache;
    InitializeAssetHandleTable();
    out.assetCount = data_0209d3b0;
    out.priorityRestored = mainThread.priority == 16;
    out.watchdogInteractions = watchdogPhase;
    for (u32 i = 0; i < sizeof(expectedFiles) / sizeof(expectedFiles[0]); ++i) {
        const auto &expected = expectedFiles[i];
        out.handleChecks += data_0209d3b8[i] == expected.id;
        FSFile file;
        FS_InitFile(&file);
        FSFileID id = {rom, data_0209d3b8[i]};
        if (!FS_OpenFileFast(&file, id) || FS_GetLength(&file) != expected.bytes) return;
        auto *data = static_cast<u8 *>(Memory::Allocate(expected.bytes + 8));
        if (!data) return;
        for (u32 j = 0; j < 8; ++j) data[expected.bytes + j] = 0xa5;
        if (FS_ReadFileAsync(&file, data, expected.bytes) != (s32)expected.bytes || !FS_WaitAsync(&file)) return;
        out.asyncChecks += !(file.stat & FS_FILE_STATUS_BUSY);
        out.romCrcChecks += crc32(data, expected.bytes) == expected.crc;
        out.romBytes += expected.bytes;
        bool eof = FS_ReadFile(&file, data + expected.bytes, 8) == 0;
        for (u32 j = 0; j < 8; ++j) eof &= data[expected.bytes + j] == 0xa5;
        out.eofChecks += eof;
        if (i == 0 || i == 1024 || i == 2057) {
            char path[256]; FSFileID roundTrip;
            bool pathOk = FS_GetPathName(&file, 0, 0) && file.arg.getpath.total_len > 6;
            pathOk &= FS_GetPathName(&file, path, sizeof(path)) && equal(path + 5, expected.path);
            pathOk &= FS_ConvertPathToFileID(&roundTrip, path) && roundTrip.file_id == id.file_id;
            out.pathChecks += pathOk;
        }
        FS_CloseFile(&file); Memory::Deallocate(data);
    }
    for (u32 a = 0; a < sizeof(expectedArchives) / sizeof(expectedArchives[0]); ++a) {
        const auto &expected = expectedArchives[a];
        FSFile file; FS_InitFile(&file);
        if (!FS_OpenFile(&file, expected.path)) return;
        const u32 size = FS_GetLength(&file);
        auto *mount = static_cast<u8 *>(Memory::Allocate(size + 0x60));
        if (!mount || FS_ReadFile(&file, mount + 0x60, size) != (s32)size) return;
        FS_CloseFile(&file);
        if (!func_0204ee40(mount, expected.name, mount + 0x60)) return;
        out.archives++;
        auto *arc = reinterpret_cast<FSArchive *>(mount);
        const u32 tableSize = FS_LoadArchiveTables(arc, 0, 0);
        void *archiveCache = Memory::Allocate(tableSize);
        FS_LoadArchiveTables(arc, archiveCache, tableSize);
        out.archiveCacheChecks += arc->load_mem == archiveCache;
        for (u32 i = 0; i < expected.members; ++i) {
            const auto &entry = expectedMembers[expected.first + i];
            FS_InitFile(&file); FSFileID id = {arc, i};
            if (!FS_OpenFileFast(&file, id) || FS_GetLength(&file) != entry.bytes) return;
            auto *data = static_cast<u8 *>(Memory::Allocate(entry.bytes + 1));
            if (!data || FS_ReadFile(&file, data, entry.bytes) != (s32)entry.bytes) return;
            out.archiveMembers++;
            out.archiveCrcChecks += crc32(data, entry.bytes) == entry.crc;
            out.archiveBytes += entry.bytes;
            FS_CloseFile(&file); Memory::Deallocate(data);
        }
        if (FS_UnloadArchiveTables(arc) != archiveCache) return;
        Memory::Deallocate(archiveCache);
        if (!func_0204ee10(mount)) return;
        Memory::Deallocate(mount);
    }
    for (u32 i = 0; i < sizeof(expectedFiles) / sizeof(expectedFiles[0]); ++i) {
        const auto &entry = expectedFiles[i];
        checkProductionAsset(out, i, entry.id, entry.decodedBytes, entry.decodedCrc);
        if (i == 0 || i == 2057) {
            auto *raw = static_cast<u8 *>(Memory::Allocate(entry.bytes + 8));
            for (u32 j = 0; j < 8; ++j) raw[entry.bytes + j] = 0xa5;
            bool rawOk = LoadFileAt(i, (int)raw) == (int)entry.bytes && crc32(raw, entry.bytes) == entry.crc;
            for (u32 j = 0; j < 8; ++j) rawOk &= raw[entry.bytes + j] == 0xa5;
            out.rawLoaderChecks += rawOk;
            u8 prefix[16];
            for (u32 j = 0; j < 16; ++j) prefix[j] = 0xa5;
            bool prefixOk = func_02018270(i, (int)prefix, 8) == 8;
            for (u32 j = 0; j < 8; ++j) prefixOk &= prefix[j] == raw[j] && prefix[j + 8] == 0xa5;
            out.prefixLoaderChecks += prefixOk;
            Memory::Deallocate(raw);
            auto *unflushed = static_cast<u8 *>(func_0201817c(i));
            out.unflushedLoaderChecks += unflushed && crc32(unflushed, entry.decodedBytes) == entry.decodedCrc;
            Memory::Deallocate(unflushed);
        }
    }
    for (u32 a = 0; a < sizeof(expectedArchives) / sizeof(expectedArchives[0]); ++a) {
        const auto &archive = expectedArchives[a];
        for (u32 i = 0; i < archive.members; ++i) {
            const auto &entry = expectedMembers[archive.first + i];
            const u32 handle = 0x8000 + a * 0x400 + i;
            checkProductionAsset(out, handle, handle, entry.decodedBytes, entry.decodedCrc);
        }
    }
    data_0209d660 = 0x55; data_0209d6d4 = 37;
    LoadFont(0);
    out.primaryFontChecked = crc32((const u8 *)0x06000000, primaryFontBytes) == primaryFontCrc;
    out.secondaryFontChecked = crc32((const u8 *)0x06008000, secondaryFontBytes) == secondaryFontCrc;
    out.fontStateReset = data_0209d660 == 0 && data_0209d6d4 == -1 && data_0209d698 == 0;
    UnloadArchives();
    out.tablesReleased = FS_UnloadArchiveTables(rom) == cache && !rom->load_mem;
    Memory::Deallocate(cache); Memory::Deallocate(data_0209d3b8); data_0209d3b8 = 0;
    out.heapRestored = root->MaxAllocationUnitSize() == freeBefore;
}
