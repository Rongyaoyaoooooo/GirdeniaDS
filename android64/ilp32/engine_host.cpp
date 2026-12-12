#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
#include <signal.h>
#include <ucontext.h>
#include <unistd.h>
#include <cstring>
#include "ntr/mmio.h"
#include "ntr/ppu.h"
#include "engine_result.h"

extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_native_boot_entry(void *);
extern "C" void sm64ds_game_platform_init();
bool sm64ds_native_filesystem_open(const char *);
bool sm64ds_native_overlays_open(const char *);
bool sm64ds_native_audio_open(const char *);
bool sm64ds_native_backup_open(const char *);
void sm64ds_native_backup_close();
bool sm64ds_native_save_frames();
#ifdef SM64DS_COURT_TRACE
unsigned diagnosticFrames;
#endif
extern "C" bool sm64ds_native_stream_start();
void func_020133bc();
extern "C" std::uint32_t __start_sm64ds_init32[], __stop_sm64ds_init32[];
static BootEntryResult result;
static bool strictStage;
extern "C" std::uint32_t sm64ds_strict_stage() { return strictStage; }
static void fault(int signal, siginfo_t *info, void *raw) {
    const auto *context = static_cast<const ucontext_t *>(raw);
    char line[512]; unsigned at = 0;
    auto word = [&](const char *name, std::uint64_t value) {
        while (*name) line[at++] = *name++;
        for (int digit = 15; digit >= 0; --digit) line[at++] = "0123456789abcdef"[(value >> (digit * 4)) & 15];
    };
    word("native fault signal=", signal); word(" pc=", context->uc_mcontext.pc);
    word(" sp=", context->uc_mcontext.sp); word(" address=", reinterpret_cast<std::uintptr_t>(info->si_addr));
    word(" x0=", context->uc_mcontext.regs[0]); word(" x1=", context->uc_mcontext.regs[1]);
    word(" x2=", context->uc_mcontext.regs[2]); word(" lr=", context->uc_mcontext.regs[30]);
    word(" x8=", context->uc_mcontext.regs[8]); word(" x9=", context->uc_mcontext.regs[9]);
    word(" x19=", context->uc_mcontext.regs[19]); word(" x20=", context->uc_mcontext.regs[20]);
    word(" x21=", context->uc_mcontext.regs[21]); word(" x22=", context->uc_mcontext.regs[22]);
    line[at++] = '\n'; write(STDERR_FILENO, line, at);
#ifdef SM64DS_COURT_TRACE
    auto sp=context->uc_mcontext.sp;
    at=0;
    for (int i=0;i<128 && sp>=0x20000000 && sp+i*8<0x20400000 && at<470;++i) {
        const auto v=*reinterpret_cast<const std::uint64_t *>(sp+i*8);
        if (v>=0x10080000 && v<0x10300000) word(" ret=",v);
    }
    line[at++] = '\n'; write(STDERR_FILENO, line, at);
#endif
    _exit(128 + signal);
}

extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Native platform primitive rejected input: %u\n", code);
    std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() {
#ifdef SM64DS_COURT_TRACE
    extern unsigned short data_0209d3bc;
    std::fprintf(stderr,"[terminate] file=%x\n",data_0209d3bc);
    __builtin_trap();
#endif
    std::fprintf(stderr,"[terminate] caller=%p\n",__builtin_return_address(0));
    sm64ds_platform_panic(300);
}

static void enter(void *context) {
    sm64ds_game_platform_init();
    for (auto p = __start_sm64ds_init32; p != __stop_sm64ds_init32; ++p) {
        std::fprintf(stderr, "[init] %u @ %08x\n", static_cast<unsigned>(p - __start_sm64ds_init32), *p);
        reinterpret_cast<void (*)()>(static_cast<std::uintptr_t>(*p))();
    }
    func_020133bc();
    sm64ds_native_boot_entry(context);
}

int main(int argc, char **argv) {
    struct sigaction action{}; action.sa_sigaction = fault; action.sa_flags = SA_SIGINFO;
    sigemptyset(&action.sa_mask); sigaction(SIGSEGV, &action, nullptr); sigaction(SIGBUS, &action, nullptr);
    sigaction(SIGALRM, &action, nullptr);
#ifdef SM64DS_COURT_TRACE
    sigaction(SIGILL,&action,nullptr);
    sigaction(SIGTRAP,&action,nullptr);
#endif
    if ((argc != 4 && argc != 5) || !ntr::io_init() || !sm64ds_native_filesystem_open(argv[1])
        || !sm64ds_native_overlays_open(argv[1]) || !sm64ds_native_audio_open(argv[1])
        || !sm64ds_native_backup_open(argv[2])) return 3;
    const bool interactive = std::strcmp(argv[3], "--interactive") == 0;
    char *end = nullptr;
    const auto frames = interactive ? ~0u : std::strtoul(argv[3], &end, 10);
    if (!interactive && (!*argv[3] || *end || frames > 10800)) return 3;
    result.requestedFrames = frames;
#ifdef SM64DS_COURT_TRACE
    diagnosticFrames = frames;
#endif
    result.tapFrame = ~0u;
    strictStage = argc == 5 && !interactive && std::strcmp(argv[4], "--replay-stage") == 0;
    if (argc == 5 && !interactive && (strictStage || std::strcmp(argv[4], "--replay") == 0)) {
        result.tapFrame = ~1u; // finite run using the same input stream as the app
    } else if (argc == 5) {
        if (interactive) return 3;
        const auto tap = std::strtoul(argv[4], &end, 10);
        if (!*argv[4] || *end || tap >= frames) return 3;
        result.tapFrame = tap;
    }
    void *stack = mmap(reinterpret_cast<void *>(0x20000000), 0x400000,
                       PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (stack == MAP_FAILED) return 2;
    if (mmap(reinterpret_cast<void *>(0x30000000), 0x1000000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    if (interactive && !sm64ds_native_stream_start()) return 4;
    sm64ds_enter_low_stack(enter, &result, reinterpret_cast<void *>(0x20400000));
    sm64ds_native_backup_close();
    if (interactive) return 0;
    const bool saved = sm64ds_native_save_frames();
    std::printf("{\"boot_object\":%u,\"initialized\":%d,\"game_pointer_bytes\":%u,"
                "\"boot_object_bytes\":%u,\"job_complete\":%u,\"alive\":%u,\"scene_id\":%u,"
                "\"images_saved\":%s,\"frames\":%u,\"title_scene_frames\":%u,\"title_entered\":%s}\n", result.object, result.initialized,
                result.pointerBytes, result.objectBytes, result.jobComplete, result.alive, result.activeScene,
                saved ? "true" : "false", result.frames, result.titleSceneFrames,
                result.titleEntered ? "true" : "false");
    return result.initialized == 1 && result.jobComplete && saved ? 0 : 1;
}
