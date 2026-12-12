SECTIONS {
  sm64ds_init32 : ALIGN(4) {
    __start_sm64ds_init32 = .;
    KEEP(*(SORT_BY_INIT_PRIORITY(sm64ds_init32.*)))
    KEEP(*(sm64ds_init32))
    __stop_sm64ds_init32 = .;
  }
  sm64ds_fini32 : ALIGN(4) {
    __start_sm64ds_fini32 = .;
    KEEP(*(SORT_BY_INIT_PRIORITY(sm64ds_fini32.*)))
    KEEP(*(sm64ds_fini32))
    __stop_sm64ds_fini32 = .;
  }
}
INSERT AFTER .rodata;
