#ifndef SM64DS_ANDROID64_IQUE_FILES_H
#define SM64DS_ANDROID64_IQUE_FILES_H

#include <cstddef>

namespace sm64ds::android {

// Mount the ROM through ntr::fs_mount_rom before loading its handle catalog.
bool load_handle_catalog(const char *path);
std::size_t handle_count();

}  // namespace sm64ds::android

#endif
