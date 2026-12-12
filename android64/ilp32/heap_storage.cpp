// Storage for the original heap implementation's zero-initialized globals.
#include "Heap.h"
#include "Memory.h"
#include "nnsys/fnd.h"
namespace Memory { Heap *defaultHeapPtr; }
extern "C" {
int sRootListInitialized;
NNSFndList sRootList;
}
