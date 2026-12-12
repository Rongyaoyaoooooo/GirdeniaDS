"""Keep the cartridge runtime separate from Android's LP64 C/C++ runtime."""

# Both declarations and definitions must be renamed in every game module.
# In particular, a cartridge FILE or va_list must never reach Android stdio.
C_RUNTIME = set("""
memcpy memmove memset memcmp memchr strlen strcmp strncmp strcpy strncpy strcat
strncat strchr strrchr strstr printf sprintf snprintf fprintf vprintf vsprintf
vsnprintf vfprintf puts fputs putchar fputc getchar getc putc fwrite fread fopen
fclose fflush fseek ftell exit abort __exit atexit malloc calloc realloc free
qsort bsearch rand srand abs labs llabs strtol strtoul strtod strtof atoi atol
__errno
""".split())


def native_game_name(name):
    if name in C_RUNTIME or name == "_ZSt9terminatev" or name.startswith(("_ZNSt9type_info", "_ZTVSt9type_info", "_ZTISt9type_info", "_ZTSSt9type_info")):
        return "sm64ds_game_" + name
    if name in {"_Znwm", "_Znam", "_ZdlPv", "_ZdaPv", "_ZdlPvm", "_ZdaPvm"}:
        return "sm64ds_game_" + name
    return name
