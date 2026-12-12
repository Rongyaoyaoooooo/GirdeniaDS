// This bootstrap executable activates only modules with validated native data.
// The font source references the minigame export outside the title flow.
// Player state queries now link directly to the original daPly_c methods.
#include "types.h"
extern "C" [[noreturn]] void sm64ds_platform_panic(u32);
extern "C" int Mg_GetWorkBuffer() { sm64ds_platform_panic(9004); }
