#include "ique_files.h"
#include "ntr/fs.h"

#include <array>
#include <charconv>
#include <fstream>
#include <string>
#include <vector>

namespace {

std::vector<std::int32_t> file_ids;

bool number(const std::string &text, unsigned &value) {
    auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    return result.ec == std::errc{} && result.ptr == text.data() + text.size();
}

}  // namespace

namespace sm64ds::android {

bool load_handle_catalog(const char *path) {
    file_ids.clear();
    if (!ntr::fs_mounted()) {
        return false;
    }
    std::ifstream input(path);
    std::string row;
    const std::string header = "handle\thex_handle\tfile_id\thex_file_id\tpath\tkind\tsize";
    if (!std::getline(input, row) || row != header) {
        return false;
    }
    std::vector<std::int32_t> candidate;
    while (std::getline(input, row)) {
        std::array<std::string, 7> fields;
        std::size_t begin = 0;
        for (std::size_t field = 0; field < fields.size() - 1; ++field) {
            auto end = row.find('\t', begin);
            if (end == std::string::npos) {
                return false;
            }
            fields[field] = row.substr(begin, end - begin);
            begin = end + 1;
        }
        fields.back() = row.substr(begin);
        unsigned handle = 0;
        unsigned id = 0;
        unsigned size = 0;
        if (!number(fields[0], handle) || !number(fields[2], id) || !number(fields[6], size)
                || handle != candidate.size() || handle >= 4096
                || id >= static_cast<unsigned>(ntr::fs_file_count())) {
            return false;
        }
        if (fields[4] != ntr::fs_path(id) || ntr::fs_size(id) < 0
                || size != static_cast<unsigned>(ntr::fs_size(id))) {
            return false;
        }
        candidate.push_back(static_cast<std::int32_t>(id));
    }
    if (!input.eof() || candidate.empty()) {
        return false;
    }
    file_ids = std::move(candidate);
    return true;
}

std::size_t handle_count() {
    return file_ids.size();
}

}  // namespace sm64ds::android

namespace ntr {

int32_t fs_id_by_asset(uint32_t asset_id) {
    if (!fs_mounted() || asset_id >= file_ids.size()) {
        return -1;
    }
    return file_ids[asset_id];
}

}  // namespace ntr
