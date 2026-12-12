// Keep NitroSDK's FS_File, FS_Archive, FS_Command and FS_CommandDefault intact.
// Only the cartridge media boundary changes: native pread completes ROM reads
// synchronously, while the original SDK still owns files, paths and queues.
#include "nitro/fs/file.h"
#include "nitro/fs/archive.h"
#include "private/fs_rom.h"
extern "C" {
u32 sm64ds_fs_tables(u32);
u32 sm64ds_fs_read(u32, u32, u32);
[[noreturn]] void sm64ds_platform_panic(u32);
FSArchive fsi_arc_rom;
FSArchive *arc_list;
FSDirPos current_dir_pos;
u32 fsi_default_dma_no;
s32 fsi_card_lock_id;
CARDRomRegion fsi_ovt9, fsi_ovt7;
int FSi_ReadRomCallback(FSArchive *, void *destination, u32 position, u32 size) {
    return sm64ds_fs_read(position, (u32)destination, size) ? FS_RESULT_SUCCESS : FS_RESULT_FAILURE;
}
int FSi_WriteDummyCallback(FSArchive *, const void *, u32, u32) { return FS_RESULT_FAILURE; }
void FSi_InitRom(u32 dma) {
    u32 tables[4];
    if (!sm64ds_fs_tables((u32)tables)) sm64ds_platform_panic(700);
    fsi_default_dma_no = dma;
    FS_InitArchive(&fsi_arc_rom);
    if (!FS_RegisterArchiveName(&fsi_arc_rom, "rom", 3)
        || !FS_LoadArchive(&fsi_arc_rom, 0, tables[2], tables[3], tables[0], tables[1],
                           FSi_ReadRomCallback, FSi_WriteDummyCallback))
        sm64ds_platform_panic(701);
}
u32 FS_TryLoadTable(void *memory, u32 size) {
    return FS_LoadArchiveTables(&fsi_arc_rom, memory, size);
}
// The cartridge table contains nine code pointers. Rebuild those relocations
// against native functions instead of importing ARM instruction addresses.
int FSi_SeekDirCommand(FSFile *);
int FSi_ReadDirCommand(FSFile *);
int FSi_FindPathCommand(FSFile *);
int FSi_GetPathCommand(FSFile *);
int FSi_OpenFileFastCommand(FSFile *);
int FSi_OpenFileDirectCommand(FSFile *);
int FSi_CloseFileCommand(FSFile *);
// The reconstructed read/write command bodies are declared void even though
// the original ARM tail call passes the media callback's FSResult to dispatch.
// Spell that return contract explicitly at this native ABI boundary.
static int readCommand(FSFile *file) {
    const u32 position = file->prop.file.pos;
    file->prop.file.pos += file->arg.readfile.len;
    return file->arc->read_func(file->arc, file->arg.readfile.dst, position, file->arg.readfile.len);
}
static int writeCommand(FSFile *file) {
    const u32 position = file->prop.file.pos;
    file->prop.file.pos += file->arg.writefile.len;
    return file->arc->write_func(file->arc, file->arg.writefile.src, position, file->arg.writefile.len);
}
int (*fsi_default_command[9])(FSFile *) = {
    readCommand, writeCommand, FSi_SeekDirCommand, FSi_ReadDirCommand,
    FSi_FindPathCommand, FSi_GetPathCommand, FSi_OpenFileFastCommand,
    FSi_OpenFileDirectCommand, FSi_CloseFileCommand
};
}
