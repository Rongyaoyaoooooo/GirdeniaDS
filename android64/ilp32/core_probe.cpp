#include "types.h"
#include "dFader_c.h"

// Fixed-width boundary, shared with the LP64 host without C++ layout exposure.
struct CoreProbeResult {
    u32 beforeInit;
    u32 constructorCalls;
    u32 stackAddress;
    u32 pointerBytes;
    u32 objectBytes;
    u32 virtualCalls;
    u32 interpolation;
    u32 returnedToHost;
    u32 heapAddress;
    u32 recursiveCalls;
    u32 memberPointerBytes, memberPointerChecks;
};

extern "C" u32 sm64ds_host_check_pointer(const void *pointer, u32 value);
extern "C" void *sm64ds_host_low_allocate(u32 bytes);

static volatile u32 constructorCalls;
struct Initializer {
    Initializer() { ++constructorCalls; }
};
static Initializer initializer;

struct ProbeFader : dFader_c {
    u32 calls;
    ProbeFader() { currInterp = 0; speed = 257; calls = 0; }
    ~ProbeFader() override {}
    void AdvanceFade() override { ++calls; AdvanceInterp(); }
    int SetBackwardTime(u32, u32) override { speed = -257; return IsAtStart(); }
    int SetForwardTime(u32, u32) override { speed = 257; return IsAtEnd(); }
    int IsAtStart() override { return currInterp == 0; }
    int IsAtEnd() override { return currInterp == 4096; }
    int IsBetweenStartAndEnd() override { return !IsAtStart() && !IsAtEnd(); }
    void SetToEnd() override { currInterp = 4096; }
    void SetToStart() override { currInterp = 0; }
};
static_assert(sizeof(ProbeFader) == 16, "Four-byte vptr and original base fields");
static_assert(__builtin_offsetof(ProbeFader, currInterp) == 4, "Original interpolation offset");

struct MemberTarget {
    u32 value;
    virtual u32 First(u32 v) { return value + v; }
    virtual u32 Second(u32 v) { return value - v; }
    u32 Direct(u32 v) { return value ^ v; }
};
using MemberFunction = u32 (MemberTarget::*)(u32);
static_assert(sizeof(MemberFunction) == 8, "Cartridge member-function record");
static __attribute__((noinline)) u32 callMember(MemberTarget *target, MemberFunction function, u32 value) {
    return (target->*function)(value);
}
static u32 checkMemberPointers() {
    MemberTarget target;
    target.value = 71;
    MemberFunction first = &MemberTarget::First, second = &MemberTarget::Second, direct = &MemberTarget::Direct;
    u32 firstWords[2], secondWords[2], directWords[2];
    __builtin_memcpy(firstWords, &first, 8); __builtin_memcpy(secondWords, &second, 8);
    __builtin_memcpy(directWords, &direct, 8);
    u32 checks = firstWords[0] == 0 && firstWords[1] == 1;
    checks += secondWords[0] == 4 && secondWords[1] == 1;
    volatile u32 nativeAddress = directWords[0];
    checks += nativeAddress >= 0x10000000 && nativeAddress < 0x20000000 && directWords[1] == 0;
    const u32 cartridgeVirtual[2] = {4, 1};
    MemberFunction imported;
    __builtin_memcpy(&imported, cartridgeVirtual, 8);
    checks += callMember(&target, imported, 9) == 62;
    __builtin_memcpy(&imported, directWords, 8);
    checks += callMember(&target, imported, 9) == (71 ^ 9);
    return checks;
}

extern "C" __attribute__((noinline)) void sm64ds_probe_virtual(dFader_c *fader) {
    fader->AdvanceFade();
}

static __attribute__((noinline)) u32 recurse(u32 depth) {
    volatile u32 sentinel = depth ^ 0x18273645;
    const u32 checked = sm64ds_host_check_pointer((const void *)&sentinel, sentinel);
    if (!checked) return 0;
    return 1 + (depth ? recurse(depth - 1) : 0);
}

extern "C" void sm64ds_core_probe(void *context) {
    CoreProbeResult &result = *static_cast<CoreProbeResult *>(context);
    ProbeFader fader;
    result.constructorCalls = constructorCalls;
    result.stackAddress = (u32)&fader;
    result.pointerBytes = sizeof(void *);
    result.objectBytes = sizeof(dFader_c);
    for (int frame = 0; frame < 32; ++frame) sm64ds_probe_virtual(&fader);
    result.virtualCalls = fader.calls;
    result.interpolation = fader.currInterp;
    result.returnedToHost = sm64ds_host_check_pointer(&fader.currInterp, 4096);
    u32 *heap = static_cast<u32 *>(sm64ds_host_low_allocate(16));
    if (heap) {
        heap[0] = 0x193857ab;
        result.heapAddress = (u32)heap;
        result.returnedToHost += sm64ds_host_check_pointer(heap, heap[0]);
    }
    result.recursiveCalls = recurse(63);
    result.memberPointerBytes = sizeof(MemberFunction);
    result.memberPointerChecks = checkMemberPointers();
}

extern "C" u32 sm64ds_probe_constructor_count() { return constructorCalls; }
