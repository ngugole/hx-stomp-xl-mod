@ vs_guard_xl.s - HX Stomp XL 3.80.0: keeps our virtual Global Settings container (ID 107: DSP Usage Display)
@ intact when HX Edit imports a preset or pushes Global Settings over USB, while letting Global Settings Reset clear it.
@ Adapted from stomp-dxl's src/m4/vs_guard.s (GPL-3.0).
.syntax unified
.thumb

.equ VG_RECORDS,     0x28461654     @ main-store records of 40 bytes: type +8, value +0xc
.equ VG_CONTAINER,   107            @ container holding virtual IDs 0xe3, 0xe4, 0xe5
.equ VG_REC_ADDR,    VG_RECORDS + VG_CONTAINER * 40
.equ VG_LOCK,        0x28461640     @ the settings store's mutex
.equ VG_DIRTY,       0x2846164d     @ the main store's unsaved flag
.equ VG_MLOCK,       0x28e2ae81
.equ VG_MUNLOCK,     0x28e2aef9
.equ VG_INT,         2
.equ VG_USB_STOCK,   0x28df00dd     @ (data, length, how): Global Settings received over USB
.equ VG_RESET_STOCK, 0x28e26755     @ (): reset all records to defaults
.equ VG_LED_SLEEP,   0x28e2aee1     @ (us): LED task 1 ms sleep (at 0x28dbb0a6)
@ vg_data: +0 noted (byte), +1 paused (byte), +4 noted value (word)

.balign 4
.thumb_func
.global vg_led_tick
vg_led_tick:                        @ replaces bl 0x28e2aee0 at 0x28dbb0a6
    push {r0, lr}
    bl vg_tick
    pop {r0, lr}
    ldr r12, =VG_LED_SLEEP
    bx r12

.thumb_func
vg_tick:                            @ (): checks container 107; restores last noted int if overwritten
    push {r4, r5, lr}
    adr.w r4, vg_data
    ldrb r0, [r4, #1]
    cbnz r0, 9f
    ldr r5, =VG_REC_ADDR
    ldrb r1, [r5, #8]
    cmp r1, #VG_INT
    bne 3f
    ldr r1, [r5, #12]
    str r1, [r4, #4]
    movs r1, #1
    strb r1, [r4]
    b 9f
3:  ldrb r1, [r4]
    cbz r1, 9f
    ldr r0, =VG_LOCK
    ldr r3, =VG_MLOCK
    blx r3
    ldrb r1, [r4, #1]
    cbnz r1, 4f
    ldrb r1, [r5, #8]
    cmp r1, #VG_INT
    beq 4f
    ldr r1, [r4, #4]
    str r1, [r5, #12]
    movs r1, #VG_INT
    strb r1, [r5, #8]
    ldr r0, =VG_DIRTY
    movs r1, #1
    strb r1, [r0]
4:  ldr r0, =VG_LOCK
    ldr r3, =VG_MUNLOCK
    blx r3
9:  pop {r4, r5, pc}

.thumb_func
.global vg_usb
vg_usb:                             @ replaces bl 0x28df00dc at 0x28e2238a: preserves container 107 across USB write
    push {r4, r5, r6, lr}
    ldr r4, =VG_REC_ADDR
    ldrb r5, [r4, #8]               @ saved type
    ldr r6, [r4, #12]               @ saved value
    ldr r12, =VG_USB_STOCK
    blx r12
    push {r0}
    cmp r5, #VG_INT
    bne 5f
    ldr r0, =VG_LOCK
    ldr r3, =VG_MLOCK
    blx r3
    ldrb r1, [r4, #8]
    cmp r1, #VG_INT
    bne 4f
    ldr r1, [r4, #12]
    cmp r1, r6
    beq 3f
4:  str r6, [r4, #12]
    movs r1, #VG_INT
    strb r1, [r4, #8]
    ldr r0, =VG_DIRTY
    movs r1, #1
    strb r1, [r0]
3:  ldr r0, =VG_LOCK
    ldr r3, =VG_MUNLOCK
    blx r3
5:  pop {r0}
    pop {r4, r5, r6, pc}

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
.balign 4
vg_data:
    .space 8
