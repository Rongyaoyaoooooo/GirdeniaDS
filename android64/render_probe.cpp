#include "boot_renderer.h"
#include <cstdio>

int main(int argc, char **argv) {
    if (argc != 3) {
        std::fprintf(stderr, "Usage: sm64ds-render-probe <ASMC.nds> <frame.bmp>\n");
        return 2;
    }
    sm64ds::android::BootRenderer renderer;
    if (!renderer.load(argv[1])) {
        std::fprintf(stderr, "%s\n", renderer.error().c_str());
        return 1;
    }
    renderer.render(3.14159265f, 0);
    if (!renderer.write_bitmap(argv[2])) {
        return 1;
    }
    std::printf("rendered %zu triangles\n", renderer.triangle_count());
    return renderer.triangle_count() > 0 ? 0 : 1;
}
