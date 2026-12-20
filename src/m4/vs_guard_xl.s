@ vs_guard_xl.s - HX Stomp XL 3.80.0: keeps our virtual Global Settings containers (ID 106 = BPM Display +
@ Tap LED Color, ID 107 = DSP Usage Display, ID 108 = Footswitches+) intact when HX Edit imports a preset or
@ pushes Global Settings over USB, while letting Global Settings Reset clear them. Adapted from stomp-dxl (GPL-3.0).
.syntax unified
.thumb

.equ VG_RECORDS,     0x28461654     @ main-store records of 40 bytes: type +8, value +0xc
.equ VG_COUNT,       3              @ containers 106 (BPM), 107 (DSP), 108 (Footswitches+)
.equ VG_LOCK,        0x28461640     @ the settings store's mutex
.equ VG_DIRTY,       0x2846164d     @ the main store's unsaved flag
.equ VG_MLOCK,       0x28e2ae81
.equ VG_MUNLOCK,     0x28e2aef9
.equ VG_INT,         2
.equ VG_USB_STOCK,   0x28df00dd     @ (data, length, how): Global Settings received over USB
.equ VG_RESET_STOCK, 0x28e26755     @ (): reset all records to defaults
@ vg_data: +0 noted bitmask (1 << i), +1 paused (byte), +4 / +8 noted values per container

.balign 4
vg_rec:                             @ r0 i (0..VG_COUNT-1) -> r0 record address; clobbers r1
    adr.w r1, vg_ids
    ldrb r0, [r1, r0]
    movs r1, #40
    mul r0, r0, r1
    ldr r1, =VG_RECORDS
    add r0, r1
    bx lr

.thumb_func
.global vg_tick
vg_tick:                            @ (): checks containers 106 & 107; restores last noted int if overwritten
    push {r4, r5, r6, lr}
    adr.w r4, vg_data
    ldrb r0, [r4, #1]
    cbnz r0, 9f
    movs r5, #0
1:  mov r0, r5
    bl vg_rec
    mov r6, r0
    ldrb r1, [r6, #8]
    cmp r1, #VG_INT
    bne 3f
    ldr r1, [r6, #12]
    add.w r2, r4, #4
    str.w r1, [r2, r5, lsl #2]
    ldrb r1, [r4]
    movs r2, #1
    lsls r2, r5
    orrs r1, r2
    strb r1, [r4]
    b 5f
3:  ldrb r1, [r4]
    lsr.w r1, r1, r5
    tst r1, #1
    beq 5f
    ldr r0, =VG_LOCK
    ldr r3, =VG_MLOCK
    blx r3
    ldrb r1, [r4, #1]
    cbnz r1, 4f
    ldrb r1, [r6, #8]
    cmp r1, #VG_INT
    beq 4f
    add.w r2, r4, #4
    ldr.w r1, [r2, r5, lsl #2]
    str r1, [r6, #12]
    movs r1, #VG_INT
    strb r1, [r6, #8]
    ldr r0, =VG_DIRTY
    movs r1, #1
    strb r1, [r0]
4:  ldr r0, =VG_LOCK
    ldr r3, =VG_MUNLOCK
    blx r3
5:  adds r5, #1
    cmp r5, #VG_COUNT
    blo 1b
9:  pop {r4, r5, r6, pc}

.thumb_func
.global vg_usb
vg_usb:                             @ replaces bl 0x28df00dc at 0x28e2238a: preserves containers 106 & 107 across USB write
    push {r4, r5, r6, r7, lr}
    sub sp, #28                     @ +0 / +8 / +16 type, value per container; +24 result
    mov r4, r0
    mov r5, r1
    mov r6, r2
    mov r7, r3
    movs r0, #0
1:  push {r0}
    bl vg_rec
    pop {r1}
    add.w r2, sp, r1, lsl #3
    ldrb r3, [r0, #8]
    str r3, [r2]
    ldr r3, [r0, #12]
    str r3, [r2, #4]
    adds r0, r1, #1
    cmp r0, #VG_COUNT
    blo 1b
    mov r0, r4
    mov r1, r5
    mov r2, r6
    mov r3, r7
    ldr r12, =VG_USB_STOCK
    blx r12
    str r0, [sp, #24]
    ldr r0, =VG_LOCK
    ldr r3, =VG_MLOCK
    blx r3
    movs r4, #0                     @ r4 i, r5 changed
    movs r5, #0
2:  mov r0, r4
    bl vg_rec
    add.w r2, sp, r4, lsl #3
    ldr r1, [r2]
    cmp r1, #VG_INT
    bne 3f
    ldr r1, [r2, #4]
    ldrb r3, [r0, #8]
    cmp r3, #VG_INT
    bne 4f
    ldr r3, [r0, #12]
    cmp r3, r1
    beq 3f
4:  str r1, [r0, #12]
    movs r1, #VG_INT
    strb r1, [r0, #8]
    movs r5, #1
3:  adds r4, #1
    cmp r4, #VG_COUNT
    blo 2b
    cbz r5, 5f
    ldr r0, =VG_DIRTY
    movs r1, #1
    strb r1, [r0]
5:  ldr r0, =VG_LOCK
    ldr r3, =VG_MUNLOCK
    blx r3
    ldr r0, [sp, #24]
    add sp, #28
    pop {r4, r5, r6, r7, pc}

.thumb_func
.global vg_menu_reset
vg_menu_reset:                      @ replaces bl 0x28e26754 at 0x28dd4db6: lets Global Settings Reset clear ours
    push {r4, lr}
    adr.w r4, vg_data
    movs r0, #1
    strb r0, [r4, #1]
    ldr r3, =VG_RESET_STOCK
    blx r3
    movs r1, #0
    strb r1, [r4]
    strb r1, [r4, #1]
    pop {r4, pc}

.ltorg
vg_ids:
    .byte 106, 107, 108, 0
.balign 4
vg_data:
    .space 16
