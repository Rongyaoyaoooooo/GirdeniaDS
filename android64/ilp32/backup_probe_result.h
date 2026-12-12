#pragma once
struct BackupProbeResult {
    unsigned phase, blank, capacity, type, lockCount, lockExhausted, lockReused;
    unsigned bounds, async, write, read, mirror, corrupt, persisted;
    unsigned lockWaited, lockNested, lockWoke, pointerBytes;
};
