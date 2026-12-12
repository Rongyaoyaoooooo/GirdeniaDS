// Native AArch64 entry bridge. The game must take addresses on a low stack.
// x0: entry, x1: low context, x2: low stack top, all addresses below 4 GiB.
.text
.global sm64ds_enter_low_stack
.hidden sm64ds_enter_low_stack
.type sm64ds_enter_low_stack,%function
sm64ds_enter_low_stack:
    .cfi_startproc
    stp x19, x30, [sp, #-16]!
    .cfi_def_cfa_offset 16
    .cfi_offset x19, -16
    .cfi_offset x30, -8
    mov x19, sp
    .cfi_def_cfa x19, 16
    mov x9, x0
    mov x0, x1
    mov sp, x2
    blr x9
    mov sp, x19
    ldp x19, x30, [sp], #16
    .cfi_def_cfa sp, 0
    ret
    .cfi_endproc
.size sm64ds_enter_low_stack, .-sm64ds_enter_low_stack
.section .note.GNU-stack,"",%progbits
