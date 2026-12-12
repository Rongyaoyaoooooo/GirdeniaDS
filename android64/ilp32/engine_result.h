#pragma once
struct BootEntryResult {
    unsigned object;
    int initialized;
    unsigned pointerBytes, objectBytes;
    unsigned jobComplete, alive, activeScene;
    unsigned requestedFrames, frames, titleSceneFrames, titleEntered;
    unsigned tapFrame;
};
static_assert(sizeof(BootEntryResult) == 48, "Host/game result bridge must have fixed widths");
