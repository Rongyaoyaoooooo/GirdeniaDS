// Native AArch64 context storage lives outside the cartridge OSContext record.
// Preserve AAPCS64 callee registers, FP control, and the real 64-bit SP.
.text
.p2align 2
.global OS_SaveContext
.hidden OS_SaveContext
.type OS_SaveContext,%function
OS_SaveContext:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    bl sm64ds_context_save_slot
    ldp x29, x30, [sp], #16
    stp x19, x20, [x0]
    stp x21, x22, [x0, #16]
    stp x23, x24, [x0, #32]
    stp x25, x26, [x0, #48]
    stp x27, x28, [x0, #64]
    stp x29, x30, [x0, #80]
    stp d8, d9, [x0, #96]
    stp d10, d11, [x0, #112]
    stp d12, d13, [x0, #128]
    stp d14, d15, [x0, #144]
    mov x9, sp
    mrs x10, fpcr
    mrs x11, fpsr
    str x9, [x0, #160]
    stp x10, x11, [x0, #168]
    mov w0, #0
    ret
.size OS_SaveContext, .-OS_SaveContext

.global OS_LoadContext
.hidden OS_LoadContext
.type OS_LoadContext,%function
OS_LoadContext:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    bl sm64ds_context_load_slot
    // Never return to this frame: the target owns a different saved SP.
    mov x9, x0
    ldp x10, x11, [x9, #168]
    msr fpcr, x10
    msr fpsr, x11
    ldp d8, d9, [x9, #96]
    ldp d10, d11, [x9, #112]
    ldp d12, d13, [x9, #128]
    ldp d14, d15, [x9, #144]
    ldp x19, x20, [x9]
    ldp x21, x22, [x9, #16]
    ldp x23, x24, [x9, #32]
    ldp x25, x26, [x9, #48]
    ldp x27, x28, [x9, #64]
    ldp x29, x30, [x9, #80]
    ldr x10, [x9, #160]
    mov sp, x10
    mov w0, #1
    ret
.size OS_LoadContext, .-OS_LoadContext

.hidden sm64ds_context_start
.type sm64ds_context_start,%function
sm64ds_context_start:
    mov x0, x19
    bl sm64ds_context_run_entry
    brk #0
.size sm64ds_context_start, .-sm64ds_context_start
.global sm64ds_context_start
.section .note.GNU-stack,"",%progbits
