SECTIONS {
  sm64ds_init32 : ALIGN(4) {
    __start_sm64ds_init32 = .;
    KEEP(*(SORT_BY_NAME(sm64ds_init32.main.*)))
    KEEP(*(SORT_BY_NAME(sm64ds_init32.platform.*)))
    __stop_sm64ds_init32 = .;
  }
  sm64ds_init32_ov001 : ALIGN(4) {
    __start_sm64ds_init32_ov001 = .;
    KEEP(*(SORT_BY_NAME(sm64ds_init32.ov001.*)))
    __stop_sm64ds_init32_ov001 = .;
  }
  sm64ds_init32_ov007 : ALIGN(4) {
    __start_sm64ds_init32_ov007 = .;
    KEEP(*(SORT_BY_NAME(sm64ds_init32.ov007.*)))
    __stop_sm64ds_init32_ov007 = .;
  }
  sm64ds_init32_ov100 : ALIGN(4) {
    __start_sm64ds_init32_ov100 = .;
    /* Gameplay modules remain unavailable until their native data catalog is
       validated. Do not root or execute their constructors during BOOT. */
    *(SORT_BY_NAME(sm64ds_init32.ov100.*))
    __stop_sm64ds_init32_ov100 = .;
  }
  sm64ds_init32_ov102 : ALIGN(4) {
    __start_sm64ds_init32_ov102 = .;
    *(SORT_BY_NAME(sm64ds_init32.ov102.*))
    __stop_sm64ds_init32_ov102 = .;
  }
}
INSERT AFTER .rodata;
