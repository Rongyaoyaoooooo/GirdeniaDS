#include "boot_renderer.h"

#include <array>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <csignal>
#include <unistd.h>
#include <arpa/inet.h>
#include <cstring>

namespace {

bool transfer(int descriptor, void *data, std::size_t size, bool writing) {
    auto *bytes = static_cast<unsigned char *>(data);
    while (size > 0) {
        const ssize_t amount = writing ? write(descriptor, bytes, size) : read(descriptor, bytes, size);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) return false;
        bytes += amount;
        size -= static_cast<std::size_t>(amount);
    }
    return true;
}

bool send_header(int output, std::uint32_t triangles) {
    std::array<std::uint32_t, 4> header = {
        htonl(0x534D3634), htonl(ntr::SCREEN_W), htonl(ntr::SCREEN_H), htonl(triangles),
    };
    return transfer(output, header.data(), sizeof header, true);
}

}  // namespace

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    signal(SIGPIPE, SIG_IGN);
    const int frame_pipe = dup(STDOUT_FILENO);
    if (frame_pipe < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) return 2;
    sm64ds::android::BootRenderer renderer;
    if (!renderer.load(argv[1])) {
        std::fprintf(stderr, "%s\n", renderer.error().c_str());
        return 1;
    }
    std::fprintf(stderr, "ARM64 startup resources loaded\n");
    if (!send_header(frame_pipe, 0)) return 1;
    std::array<std::uint32_t, 2> input{};
    std::size_t frames = 0;
    while (transfer(STDIN_FILENO, input.data(), sizeof input, false)) {
        const std::uint32_t yaw_bits = ntohl(input[0]);
        const std::uint32_t pitch_bits = ntohl(input[1]);
        float yaw = 0;
        float pitch = 0;
        std::memcpy(&yaw, &yaw_bits, sizeof yaw);
        std::memcpy(&pitch, &pitch_bits, sizeof pitch);
        if (!std::isfinite(yaw) || !std::isfinite(pitch)) return 2;
        renderer.render(yaw, pitch);
        if (!send_header(frame_pipe, static_cast<std::uint32_t>(renderer.triangle_count()))) break;
        const auto &frame = renderer.frame();
        if (!transfer(frame_pipe, const_cast<ntr::Framebuffer *>(&frame), sizeof frame, true)) break;
        ++frames;
    }
    std::fprintf(stderr, "ARM64 worker stopped after %zu frames\n", frames);
    close(frame_pipe);
    return 0;
}
