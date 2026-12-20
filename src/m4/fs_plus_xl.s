@ fs_plus_xl.s - HX Stomp XL 3.80.0 Footswitches+:
@   1. MODE Switch (slot 6, in Stomp mode, Global Settings > Footswitches+ > MODE Switch, ID 0xd1):
@        0 = Stock (stock MODE switch)
@        1 = Preset +/- (Click = Preset Up, Hold = Preset Down)
@        2 = Snap +/-   (Click = Snapshot Up, Hold = Snapshot Down)
@      TAP/TUNER (slot 7) stays 100% stock!
@   2. Virtual Footswitches FS9..FS14 (MIDI CC 20..25) on FS1..FS6 Hold (Global Settings > Footswitches+ > Virtual FS, ID 0xd2):
@        - Active ONLY on switches that have at least one block or parameter assigned to CC 20+k (and no Looper / Momentary),
@          so switches without a virtual assignment stay 100% instant on press (zero latency).
@        - Bypass Assign > MIDI In and Controller Assign > MIDI CC jump straight to FS9 (CC 20) and display FS9..FS14.
@        - Clean 7 px ON/OFF indicator bar at the bottom of Stomp boxes that have a virtual assignment.
@   3. Hold Time (Global Settings > Footswitches+ > Hold Time, ID 0xd3): 0.4s / 0.5s / 0.6s / 0.8s / 1.0s (default 0.6s)
@      for FS1..FS6, MODE, and TAP/TUNER.
.syntax unified
.thumb

@ Virtual Global Settings IDs (container 108)
.equ SET_MODE_SW,     0xd1          @ 0 Stock, 1 Preset +/-, 2 Snap +/-
.equ SET_VFS,         0xd2          @ 0 On, 1 Off
.equ SET_HOLD,        0xd3          @ 0..4: 0.4, 0.5, 0.6, 0.8, 1.0 s (default 2 = 0.6 s)

@ Key event constants
.equ LP_PRESS,        1
.equ LP_RELEASE,      2
.equ LP_CLICK,        3
.equ LP_HOLD,         5
.equ LP_FS1_CODE,     0x11          @ FS1..FS6 = 0x11..0x16, MODE = 0x17, TAP = 0x18
.equ LP_TOUCH_CODE,   9             @ touches for slots 0..7
.equ LP_MODE_SLOT,    6
.equ LP_VIRTUAL,      6             @ FS9..FS14 = MIDI CC 20..25
.equ LP_CC,           20
.equ LP_TOUCHED,      0x82          @ handler obj +0x82 + slot
.equ STOMP_FN,        2
.equ SNAP_FN_LO,      0xd
.equ SNAP_FN_HI,      0xe
.equ MIDI_CC_KIND,    0xb
.equ CTRL_NODES,      0xdc
.equ LP_INFO,         0x34

@ Bar geometry (3 rects per box: outline, ring, inner fill)
.equ BAR_LAYERS,      3
.equ BAR_SZ,          0x44          @ rect widget (0x1c) + node (0x28)
.equ BAR_N,           6 * BAR_LAYERS
.equ BAR_IN,          8
.equ BAR_H,           7
.equ BAR_OFF_Y,       59            @ box_y - 59 -> sits 4..11 px above box bottom (stock box height = 70)

@ HX Stomp XL 3.80.0 addresses (Thumb + 1 for blx)
.equ VIEW,            0x2812b5e8
.equ BOX_IMG,         VIEW + 0x60
.equ BOX_IMG_NODE,    VIEW + 0x138
.equ BOX_T1_NODE,     VIEW + 0x348
.equ BOX_T2_NODE,     VIEW + 0x5c0

.equ HANDLER_BODY,    0x28dd9c0d    @ stock event handler past `push.w {r4-r9, lr}`
.equ GETTER,          0x28d98c0d    @ () -> footswitch state (+4 + 2*slot)
.equ ASSIGN,          0x28d98c15    @ () -> preset footswitch assignments
.equ CONTROLLERS,     0x28d98c1d    @ () -> parameter controllers (+4 lock, +0xdc nodes)
.equ SNAP_MANAGER,    0x28d98c35    @ () -> snapshot manager
.equ FS_CTRL,         0x28d98cb5    @ () -> footswitch controller (+0x4d mode: 0 = Stomp)
.equ TONE,            0x28d95249    @ () -> tone
.equ PRESET_GET,      0x28df6285    @ (0, &cur, 0)
.equ PRESET_SET,      0x28df6339    @ (0, idx 0..127)
.equ SNAP_CURRENT,    0x28de958d    @ (mgr) -> 0..3
.equ SNAP_SELECT,     0x28de8dcd    @ (mgr, idx 0..3)
.equ CC_SET,          0x28de40d1    @ (controllers, kind, cc, float_val)
.equ BYPASS_OF,       0x28e0a825    @ (tone, block, &bypassed)
.equ PARAM_GET,       0x28e0aa8d    @ (tone, block, ref, out)
.equ BLOCK_CAT,       0x28e15515    @ (tone, block, 1, &cat)
.equ BLOCK_INFO,      0x28e162bd    @ (tone, block, info)
.equ IS_LOOPER,       0x28ded7c1
.equ IS_SHUF_LOOPER,  0x28ded7d1
.equ MOMENTARY,       0x28de05ad    @ (assignments, slot) -> 1 if momentary
.equ GET_VALUE,       0x28e25c71    @ (id, out) -> status; value at out + 4
.equ REPAINT,         0x28dbb631    @ (1, 0) -> repaint main view
.equ LP_ITOA,         0x28dadf09    @ (num, buf)
.equ LP_KNOB_LABEL,   0x28dc9511    @ (knob, text)
.equ CTRL_LOCK,       0x28e2ae81
.equ CTRL_UNLOCK,     0x28e2aef9
.equ MEMSET,          0x28e2afb9

@ Widget veneers
.equ WLOCK,           0x28e2ad41
.equ WUNLOCK,         0x28e2adf1
.equ R_INIT,          0x28e2aea1
.equ R_ANCHOR,        0x28e2afd1
.equ R_POS,           0x28e2aeb9
.equ R_SIZE,          0x28e2aed1
.equ R_COLOUR,        0x28e2ad91
.equ R_VIS,           0x28e2afc1
.equ R_ERASE,         0x28e2ad99
.equ R_DRAW,          0x28e2ae11

@ ----------------------------------------------------------------------------
@ 1. Footswitch Event Handler (MODE Switch + Virtual FS FS9..FS14)
@ ----------------------------------------------------------------------------
.balign 4
.thumb_func
.global fs_event_entry
fs_event_entry:                     @ b.w from 0x28dd9c08 (replaces `push.w {r4-r9, lr}`)
    adr.w r2, fs_stock_handler
    adds r2, #1
    b fs_event

fs_stock_handler:
    push.w {r4, r5, r6, r7, r8, r9, lr}
    ldr r12, =HANDLER_BODY
    bx r12

fs_event:                           @ (r0=event, r1=obj, r2=stock_handler)
    push {r4, r5, r6, r7, r8, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    ldrb r0, [r4]
    cmp r0, #1
    bne fs_pass
    ldrb r7, [r4, #1]
    subs r7, #LP_FS1_CODE
    cmp r7, #7                      @ slots 0..5 (FS1..FS6) and slot 6 (MODE); slot 7 (TAP) untouched
    bhs fs_touch

    adr.w r8, fs_pending
    ldr r0, [r4, #4]                @ event type
    cmp r0, #LP_PRESS
    beq fs_on_press
    cmp r0, #LP_CLICK
    beq fs_on_click
    cmp r0, #LP_HOLD
    beq fs_on_hold
    cmp r0, #LP_RELEASE
    beq fs_on_release
    b fs_pass

fs_on_press:
    bl fs_refresh_hold              @ keep Hold Time fresh on every press
    cmp r7, #LP_MODE_SLOT
    beq fs_press_mode
    @ FS1..FS6: check Virtual FS enabled, Stomp mode, eligible & has CC 20+k assignment
    ldrb.w r0, [r5, #0x4d]
    cmp r0, #0
    bne fs_pass
    movs r0, #SET_VFS
    movs r1, #1
    movs r2, #0
    bl fs_setting_get
    cmp r0, #0
    bne fs_pass                     @ 1 = Off
    mov r0, r7
    bl fs_eligible
    strb.w r0, [r8, r7]
    cmp r0, #0
    beq fs_pass
    b fs_out

fs_press_mode:
    ldrb.w r0, [r5, #0x4d]          @ Stomp mode only
    cmp r0, #0
    bne fs_pass
    movs r0, #SET_MODE_SW
    movs r1, #2
    movs r2, #0
    bl fs_setting_get
    cmp r0, #0
    beq fs_pass                     @ 0 = Stock MODE
    strb.w r0, [r8, r7]             @ store 1 (Preset +/-) or 2 (Snap +/-)
    b fs_out

fs_on_click:
    ldrb.w r0, [r8, r7]
    cmp r0, #0
    beq fs_pass
    cmp r0, #0x80
    beq fs_out
    movs r1, #0
    strb.w r1, [r8, r7]
    cmp r7, #LP_MODE_SLOT
    beq fs_click_mode
    add.w r0, r7, #LP_FS1_CODE
    bl fs_replay
    b fs_out

fs_click_mode:
    cmp r0, #1
    beq fs_do_preset_up
    bl fs_snap_up
    b fs_out
fs_do_preset_up:
    bl fs_preset_up
    b fs_out

fs_on_hold:
    ldrb.w r0, [r8, r7]
    cmp r0, #0
    beq fs_pass
    cmp r0, #0x80
    beq fs_out
    movs r1, #0x80                  @ mark Hold fired so trailing Release is also swallowed
    strb.w r1, [r8, r7]
    movs r1, #0
    add.w r2, r5, r7
    strb.w r1, [r2, #LP_TOUCHED]    @ suppress touch-hold "Assign?" popup
    cmp r7, #LP_MODE_SLOT
    beq fs_hold_mode
    mov r0, r7
    bl fs_toggle_cc
    b fs_out

fs_hold_mode:
    cmp r0, #1
    beq fs_do_preset_dn
    bl fs_snap_down
    b fs_out
fs_do_preset_dn:
    bl fs_preset_down
    b fs_out

fs_on_release:
    ldrb.w r0, [r8, r7]
    cmp r0, #0
    beq fs_pass
    cmp r0, #0x80                   @ trailing Release after Hold -> clear state and swallow
    bne fs_out                      @ Release before Click -> keep pending intact and swallow!
    movs r1, #0
    strb.w r1, [r8, r7]
    b fs_out

fs_touch:                           @ suppress touch-hold while switch press is pending
    adds r7, #LP_FS1_CODE - LP_TOUCH_CODE
    cmp r7, #7
    bhs fs_pass
    ldr r0, [r4, #4]
    cmp r0, #LP_HOLD
    bne fs_pass
    adr.w r8, fs_pending
    ldrb.w r0, [r8, r7]
    cbnz r0, fs_out

fs_pass:
    mov r0, r4
    mov r1, r5
    blx r6
fs_out:
    pop {r4, r5, r6, r7, r8, pc}

fs_replay:                          @ r0 = key code -> replay Press + Release through stock handler (r5, r6)
    push {r4, lr}
    sub sp, #8
    movs r1, #1
    strb r1, [sp, #0]
    strb r0, [sp, #1]
    movs r1, #0
    strh r1, [sp, #2]
    movs r1, #LP_PRESS
    str r1, [sp, #4]
    mov r0, sp
    mov r1, r5
    blx r6
    movs r1, #LP_RELEASE
    str r1, [sp, #4]
    mov r0, sp
    mov r1, r5
    blx r6
    add sp, #8
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ Preset Up/Down & Snapshot Up/Down primitives (exact stock XL calls)
@ ----------------------------------------------------------------------------
fs_preset_up:
    push {r4, lr}
    sub sp, #8
    movs r0, #0
    mov r1, sp
    movs r2, #0
    ldr r3, =PRESET_GET
    blx r3
    ldr r1, [sp]
    adds r1, #1
    cmp r1, #0x80
    it ge
    movge r1, #0
    movs r0, #0
    ldr r3, =PRESET_SET
    blx r3
    add sp, #8
    pop {r4, pc}

fs_preset_down:
    push {r4, lr}
    sub sp, #8
    movs r0, #0
    mov r1, sp
    movs r2, #0
    ldr r3, =PRESET_GET
    blx r3
    ldr r1, [sp]
    subs r1, #1
    it mi
    movmi r1, #0x7f
    movs r0, #0
    ldr r3, =PRESET_SET
    blx r3
    add sp, #8
    pop {r4, pc}

fs_snap_up:
    push {r4, lr}
    ldr r3, =SNAP_MANAGER
    blx r3
    mov r4, r0
    ldr r3, =SNAP_CURRENT
    blx r3
    adds r1, r0, #1
    cmp r1, #4
    it hs
    movhs r1, #0
    mov r0, r4
    ldr r3, =SNAP_SELECT
    blx r3
    pop {r4, pc}

fs_snap_down:
    push {r4, lr}
    ldr r3, =SNAP_MANAGER
    blx r3
    mov r4, r0
    ldr r3, =SNAP_CURRENT
    blx r3
    subs r1, r0, #1
    it mi
    movmi r1, #3
    mov r0, r4
    ldr r3, =SNAP_SELECT
    blx r3
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ Virtual FS Eligibility, Controller Queries & CC Toggle
@ ----------------------------------------------------------------------------
fs_eligible:                        @ (r0 = slot 0..5, r5 = obj) -> 1 if hold should toggle FS9+k
    push {r4, lr}
    mov r4, r0
    ldr r3, =GETTER
    blx r3
    add.w r0, r0, r4, lsl #1
    ldrb r0, [r0, #4]
    cmp r0, #STOMP_FN
    beq 1f
    cmp r0, #SNAP_FN_LO
    beq 1f
    cmp r0, #SNAP_FN_HI
    bne 8f
1:  @ Zero latency on switches that have NO block or parameter assigned to CC 20+k!
    add.w r0, r4, #LP_CC
    bl fs_cc_block
    adds r1, r0, #1
    bne 2f
    add.w r0, r4, #LP_CC
    movs r1, #0
    bl fs_cc_node
    adds r1, r0, #1
    beq 8f                          @ nothing assigned to FS9+k -> keep stock instant press!
2:  mov r0, r4
    bl fs_hosts_looper
    tst r0, #1
    bne 8f
    tst r0, #2
    beq 7f
    ldr r3, =ASSIGN
    blx r3
    mov r1, r4
    ldr r3, =MOMENTARY
    blx r3
    cbnz r0, 8f
7:  movs r0, #1
    pop {r4, pc}
8:  movs r0, #0
    pop {r4, pc}

fs_hosts_looper:                    @ (slot) -> bit 0 = looper, bit 1 = any block
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #LP_INFO + 4            @ 56 bytes (8-byte aligned with 6 regs = 24 + 56 = 80)
    mov r4, r0
    movs r7, #0
    ldr r3, =WLOCK
    blx r3
    ldr r3, =ASSIGN
    blx r3
    add.w r6, r0, r4, lsl #5
    adds r6, #0x20
    mov r5, r6
1:  ldr r5, [r5]
    cmp r5, r6
    beq 3f
    ldrb r0, [r5, #9]
    cmp r0, #1
    bne 1b
    orr r7, r7, #2
    mov r0, sp
    movs r1, #0
    movs r2, #LP_INFO
    ldr r3, =MEMSET
    blx r3
    ldr r3, =TONE
    blx r3
    ldr r1, [r5, #0xc]
    mov r2, sp
    ldr r3, =BLOCK_INFO
    blx r3
    cmp r0, #0
    blt 1b
    ldrh.w r0, [sp, #1]
    ldr r3, =IS_LOOPER
    blx r3
    cbnz r0, 2f
    ldrh.w r0, [sp, #1]
    ldr r3, =IS_SHUF_LOOPER
    blx r3
    cmp r0, #0
    beq 1b
2:  orr r7, r7, #1
3:  ldr r3, =WUNLOCK
    blx r3
    mov r0, r7
    add sp, #LP_INFO + 4
    pop {r4, r5, r6, r7, r8, pc}

fs_cc_block:                        @ (CC) -> first block index with bypass on CC, or -1
    movs r1, #2
fs_cc_node:                         @ (CC, kind: 0=param, 2=bypass) -> first block index, or -1
    push {r4, r5, r6, r7, r8, lr}
    mov r4, r0
    mov r7, r1
    ldr r3, =CONTROLLERS
    blx r3
    mov r5, r0
    adds r0, r5, #4
    ldr r3, =CTRL_LOCK
    blx r3
    mvn r6, #0
    add.w r3, r5, #CTRL_NODES
    movs r2, #64
1:  ldrb r1, [r3, #0x44]
    cmp r1, #0x40
    beq 2f
    ldrb r1, [r3, #0x28]
    cmp r1, r7
    bne 2f
    ldrb r1, [r3, #0x10]
    cmp r1, #MIDI_CC_KIND
    bne 2f
    ldr r1, [r3, #0x14]
    cmp r1, r4
    bne 2f
    ldr r6, [r3, #0x2c]
    b 3f
2:  adds r3, #0x48
    subs r2, #1
    bne 1b
3:  adds r0, r5, #4
    ldr r3, =CTRL_UNLOCK
    blx r3
    mov r0, r6
    pop {r4, r5, r6, r7, r8, pc}

fs_param_at_max:                    @ (CC) -> 1 nearer Max, 0 nearer Min, -1 unknown
    push {r4, r5, r6, lr}
    sub sp, #40                     @ 16 + 40 = 56 (8-byte aligned)
    mov r4, r0
    ldr r3, =CONTROLLERS
    blx r3
    mov r5, r0
    adds r0, r5, #4
    ldr r3, =CTRL_LOCK
    blx r3
    movs r6, #0
    add.w r3, r5, #CTRL_NODES
    movs r2, #64
1:  ldrb r1, [r3, #0x44]
    cmp r1, #0x40
    beq 2f
    ldrb r1, [r3, #0x28]
    cbnz r1, 2f
    ldrb r1, [r3, #0x10]
    cmp r1, #MIDI_CC_KIND
    bne 2f
    ldr r1, [r3, #0x14]
    cmp r1, r4
    bne 2f
    ldr r1, [r3, #0x30]
    str r1, [sp, #0]
    ldr r1, [r3, #0x34]
    str r1, [sp, #4]
    ldrb r1, [r3, #0x38]
    str r1, [sp, #8]
    ldr r1, [r3, #0x2c]
    str r1, [sp, #12]
    ldrb r1, [r3, #0x18]
    str r1, [sp, #16]
    ldr r1, [r3, #0x1c]
    str r1, [sp, #20]
    ldr r1, [r3, #0x24]
    str r1, [sp, #24]
    movs r6, #1
    b 3f
2:  adds r3, #0x48
    subs r2, #1
    bne 1b
3:  adds r0, r5, #4
    ldr r3, =CTRL_UNLOCK
    blx r3
    mvn r4, #0
    cmp r6, #0
    beq 9f
    movs r0, #0
    str r0, [sp, #28]
    str r0, [sp, #32]
    ldr r3, =TONE
    blx r3
    ldr r1, [sp, #12]
    mov r2, sp
    add r3, sp, #28
    ldr r12, =PARAM_GET
    blx r12
    cmp r0, #0
    blt 9f
    ldr r0, [sp, #16]
    cmp r0, #1
    beq 4f
    cmp r0, #3
    beq 5f
    cmp r0, #2
    beq 6f
    cmp r0, #8
    beq 6f
    cmp r0, #9
    bne 9f
6:  ldr.w r0, [sp, #29]
    ldr r1, [sp, #24]
    subs r1, r0, r1
    it mi
    rsbmi r1, r1, #0
    ldr r2, [sp, #20]
    subs r2, r0, r2
    it mi
    rsbmi r2, r2, #0
    movs r4, #0
    cmp r1, r2
    it ls
    movls r4, #1
    b 9f
4:  ldrb.w r0, [sp, #29]
    ldrb.w r1, [sp, #24]
    movs r4, #0
    cmp r0, r1
    it eq
    moveq r4, #1
    b 9f
5:  ldr.w r0, [sp, #29]
    vmov s0, r0
    vldr s1, [sp, #20]
    vldr s2, [sp, #24]
    vsub.f32 s3, s0, s2
    vabs.f32 s3, s3
    vsub.f32 s4, s0, s1
    vabs.f32 s4, s4
    movs r4, #0
    vcmp.f32 s3, s4
    vmrs APSR_nzcv, fpscr
    it ls
    movls r4, #1
9:  mov r0, r4
    add sp, #40
    pop {r4, r5, r6, pc}

fs_toggle_cc:                       @ (slot 0..5) -> toggle blocks/params on MIDI CC 20+slot and repaint
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #8
    mov r8, r0
    add.w r4, r0, #LP_CC
    mov r0, r4
    bl fs_cc_block
    mov r6, r0
    movs r7, #0xff
    adds r0, r6, #1
    beq 1f
    strb r7, [sp]
    ldr r3, =TONE
    blx r3
    mov r1, r6
    mov r2, sp
    ldr r3, =BYPASS_OF
    blx r3
    ldrb r7, [sp]                   @ 1 if currently bypassed -> turn ON (1.0f)
    b 2f
1:  mov r0, r4
    bl fs_param_at_max
    adds r1, r0, #1
    beq 2f
    eor r7, r0, #1                  @ flip Max/Min
2:  adr.w r3, fs_latched
    cmp r7, #0xff
    bne 3f
    ldrb.w r7, [r3, r8]
    eor r7, r7, #1
3:  strb.w r7, [r3, r8]
    ldr r3, =CONTROLLERS
    blx r3
    movs r1, #MIDI_CC_KIND
    mov r2, r4
    movs r3, #0
    cmp r7, #0
    it ne
    movtne r3, #0x3f80              @ 1.0f
    ldr r12, =CC_SET
    blx r12
    movs r0, #1
    movs r1, #0
    ldr r3, =REPAINT
    blx r3
    add sp, #8
    pop {r4, r5, r6, r7, r8, pc}

@ ----------------------------------------------------------------------------
@ 2. Hold Time comparator (0x28dbbd8e) & Setting Helper
@ ----------------------------------------------------------------------------
.thumb_func
.global fs_hold_cmp
fs_hold_cmp:                        @ replaces `add r0, r7; cmp r0, r8` at 0x28dbbd8e (flags out; r1-r3, r12 preserved)
    add r0, r7
    push {r1}
    sub.w r1, r4, #LP_FS1_CODE
    cmp r1, #8                      @ FS1..FS6, MODE, TAP (keys 0x11..0x18)
    bhs 1f
    adr.w r1, fs_hold_us
    ldr r1, [r1]
    b 2f
1:  mov r1, r8
2:  cmp r0, r1
    pop {r1}
    bx lr

fs_setting_get:                     @ (id, max, default) -> value
    push {r4, r5, r6, lr}
    mov r4, r1
    mov r5, r2
    sub sp, #16
    mov r1, sp
    ldr r3, =GET_VALUE
    blx r3
    ldr r1, [sp, #4]
    add sp, #16
    cmp r0, #0
    blt 1f
    cmp r1, r4
    it ls
    movls r5, r1
1:  mov r0, r5
    pop {r4, r5, r6, pc}

fs_refresh_hold:                    @ update fs_hold_us from Hold Time setting 0xd3
    push {r4, lr}
    movs r0, #SET_HOLD
    movs r1, #4
    movs r2, #2                     @ default 0.6 s
    bl fs_setting_get
    adr.w r1, fs_hold_times
    ldr.w r0, [r1, r0, lsl #2]
    adr.w r1, fs_hold_us
    str r0, [r1]
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ 3. Bypass Assign & Controller Assign UI labels (FS9..FS14)
@ ----------------------------------------------------------------------------
.thumb_func
.global fs_itoa
fs_itoa:                            @ replaces bl itoa at 0x28dbe73e, 0x28dbed7a, 0x28d926fc
    push {r0, r1, r4, lr}
    ldr r3, =LP_ITOA
    blx r3
    pop {r0, r1}
    subs r0, #LP_CC
    cmp r0, #LP_VIRTUAL
    bhs 9f
    subs r1, #2
    movs r2, #'F'
    strb r2, [r1, #0]
    movs r2, #'S'
    strb r2, [r1, #1]
    adds r0, #9                     @ FS9..FS14
    movs r3, #0
    cmp r0, #10
    bhs 1f
    adds r0, #'0'
    strb r0, [r1, #2]
    strb r3, [r1, #3]
    pop {r4, pc}
1:  movs r2, #'1'
    strb r2, [r1, #2]
    adds r0, #'0' - 10
    strb r0, [r1, #3]
    strb r3, [r1, #4]
9:  pop {r4, pc}

.thumb_func
.global fs_ctrl_first
fs_ctrl_first:                      @ replaces `lsl.w r2, lr, #2` at 0x28d92f88 (kind in r1)
    movs r2, #0
    cmp r1, #MIDI_CC_KIND
    it eq
    moveq r2, #LP_CC
    bx lr

.thumb_func
.global fs_label_redraw
fs_label_redraw:                    @ Bypass Assign redraw (0x28dbe74e): node in r5
    mov r2, r5
    b fs_label_common
.thumb_func
.global fs_label_refresh
fs_label_refresh:                   @ Bypass Assign knob refresh (0x28dbed8a): node in r4
    mov r2, r4
fs_label_common:
    cbz r2, 9f
    ldr r3, [r2, #0x14]
    subs r3, #LP_CC
    cmp r3, #LP_VIRTUAL
    it lo
    adrlo.w r1, fs_footsw_in
9:  ldr r3, =LP_KNOB_LABEL
    bx r3

@ ----------------------------------------------------------------------------
@ 4. Virtual FS ON/OFF indicator bar at the bottom of Stomp boxes
@ ----------------------------------------------------------------------------
.thumb_func
.global fs_ui_ctor
fs_ui_ctor:
    push {r4, r5, r6, lr}
    adr.w r4, fs_bars
    movs r5, #0
1:  mov r0, r4
    add.w r1, r4, #0x1c
    ldr r3, =R_INIT
    blx r3
    mov r0, r4
    movs r1, #6                     @ top-left anchor
    ldr r3, =R_ANCHOR
    blx r3
    mov r0, r4
    movs r1, #0
    ldr r3, =R_VIS
    blx r3
    movs r0, #0
    strb.w r0, [r4, #0x40]          @ clear initial dirty byte [node + 0x24]
    adds r4, #BAR_SZ
    adds r5, #1
    cmp r5, #BAR_N
    blo 1b
    adr.w r4, fs_ui_state
    movs r0, #1
    strb r0, [r4, #0]               @ inited = 1
    pop {r4, r5, r6, pc}

fs_bar_ptr:                         @ (k 0..5, layer 0..2) -> r0 = &fs_bars[(3*k + layer) * BAR_SZ]
    add.w r0, r0, r0, lsl #1        @ 3*k
    add r0, r1
    movs r1, #BAR_SZ
    adr.w r2, fs_bars
    mla r0, r0, r1, r2
    bx lr

fs_bar_put:                         @ (rect, x, y, w | h<<16; r9 = colour)
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    uxth r1, r3
    lsrs r2, r3, #16
    ldr r3, =R_SIZE
    blx r3
    mov r0, r4
    mov r1, r5
    mov r2, r6
    ldr r3, =R_POS
    blx r3
    mov r0, r4
    mov r1, r9
    ldr r3, =R_COLOUR
    blx r3
    mov r0, r4
    movs r1, #1
    ldr r3, =R_VIS
    blx r3
    pop {r4, r5, r6, pc}

fs_vfs_info:                        @ (k 0..5) -> r0 = 0 (none) or (rgb & 0xffffff) | (on << 24) | (1 << 25)
    push {r4, r5, r6, r7, r8, lr}
    sub sp, #8
    mov r4, r0
    add.w r5, r0, #LP_CC
    mov r0, r5
    bl fs_cc_block
    mov r6, r0
    movs r7, #1                     @ kind 1 = bypass
    adds r0, r6, #1
    bne 1f
    mov r0, r5
    movs r1, #0
    bl fs_cc_node
    mov r6, r0
    movs r7, #2                     @ kind 2 = param
    adds r0, r6, #1
    beq 8f                          @ none
1:  @ Read block category for bar colour
    movs r0, #0xff
    strb r0, [sp, #0]
    ldr r3, =TONE
    blx r3
    mov r1, r6
    movs r2, #1
    mov r3, sp
    ldr r12, =BLOCK_CAT
    blx r12
    ldrb r0, [sp, #0]
    cmp r0, #24
    blo 2f
    ldr r8, =0xb4b4b4
    b 3f
2:  adr.w r1, fs_cat_rgb
    ldr.w r8, [r1, r0, lsl #2]
3:  @ Read ON/OFF state (bypassed == 0 -> ON, or param_at_max == 1 -> ON)
    movs r4, #1
    cmp r7, #1
    bne 4f
    movs r0, #0xff
    strb r0, [sp, #4]
    ldr r3, =TONE
    blx r3
    mov r1, r6
    add r2, sp, #4
    ldr r3, =BYPASS_OF
    blx r3
    ldrb r0, [sp, #4]
    cmp r0, #0
    ite eq
    moveq r4, #1
    movne r4, #0
    b 5f
4:  mov r0, r5
    bl fs_param_at_max
    cmp r0, #0
    it eq
    moveq r4, #0
5:  orr r0, r8, r4, lsl #24
    orr r0, r0, #0x02000000         @ bit 25 = present
    b 9f
8:  movs r0, #0
9:  add sp, #8
    pop {r4, r5, r6, r7, r8, pc}

.thumb_func
.global fs_ui_before
fs_ui_before:                       @ (r0=fb, r1=view) before stock HOME_PAINT
    push {r4-r11, lr}
    sub sp, #36                     @ [sp+0]=fb, [sp+4]=view, [sp+8]=box_w, [sp+12..35]=want_key[0..5]
    str r0, [sp, #0]
    str r1, [sp, #4]
    adr.w r4, fs_ui_state
    ldrb r2, [r4, #0]
    cmp r2, #0
    beq.w 99f
    bl fs_refresh_hold

    movs r0, #0
    str r0, [sp, #8]
    ldr r1, [sp, #4]
    ldrb r2, [r1, #3]               @ overlay hiding boxes?
    cbnz r2, 10f
    ldr r3, =FS_CTRL
    blx r3
    cbz r0, 10f
    ldrb.w r2, [r0, #0x4d]          @ Stomp mode only
    cbnz r2, 10f
    movs r0, #SET_VFS
    movs r1, #1
    movs r2, #0
    bl fs_setting_get
    cbnz r0, 10f                    @ Virtual FS Off
    movs r0, #0x13
    movs r1, #1
    movs r2, #1
    bl fs_setting_get
    cmp r0, #1
    ite eq
    moveq r0, #102
    movne r0, #121
    str r0, [sp, #8]

10: @ Query virtual FS assignments & state BEFORE WLOCK (no nested locks)
    movs r5, #0
    add r6, sp, #12
12: movs r0, #0
    ldr r1, [sp, #8]
    cbz r1, 14f
    mov r0, r5
    bl fs_vfs_info
14: str.w r0, [r6, r5, lsl #2]
    adds r5, #1
    cmp r5, #6
    blo 12b

    adr.w r4, fs_ui_state
    movs r0, #0
    strb r0, [r4, #1]               @ drawn_mask = 0

    ldr r3, =WLOCK
    blx r3

    movs r5, #0                     @ k = 0..5
    ldr r10, =BOX_IMG
20: add r6, sp, #12
    ldr.w r7, [r6, r5, lsl #2]      @ r7 = want_key (0 = hidden)
    cmp r7, #0
    beq 30f
    ldrb r1, [r10, #0x1d]           @ box visible?
    cmp r1, #0
    it eq
    moveq r7, #0

30: adr.w r4, fs_bar_key
    ldr.w r6, [r4, r5, lsl #2]      @ old key
    cmp r7, #0
    beq 45f

    @ Compute placement: (bx = box_x + BAR_IN, by = box_y - BAR_OFF_Y, bw = box_w - 2*BAR_IN)
    ldr r8, [r10, #0x0c]
    adds r8, #BAR_IN                @ r8 = bx
    ldr r11, [r10, #0x10]
    sub.w r11, r11, #BAR_OFF_Y      @ r11 = by
    ldr r0, [sp, #8]
    subs r0, #2 * BAR_IN            @ bw
    orr r1, r8, r11, lsl #12
    orr r1, r1, r0, lsl #24
    adr.w r2, fs_bar_xy
    ldr.w r3, [r2, r5, lsl #2]
    cmp r6, r7
    bne 35f
    cmp r3, r1
    beq 50f                         @ unchanged
35: str.w r7, [r4, r5, lsl #2]
    str.w r1, [r2, r5, lsl #2]

    @ Layer 0: black outline (bx-1, by+1, bw+2, BAR_H+2)
    movs r9, #0
    mov r0, r5
    movs r1, #0
    bl fs_bar_ptr
    sub.w r1, r8, #1
    add.w r2, r11, #1
    ldr r3, [sp, #8]
    subs r3, #2 * BAR_IN - 2
    orr r3, r3, #(BAR_H + 2) << 16
    bl fs_bar_put

    @ Layer 1: coloured border (bx, by, bw, BAR_H)
    bic r9, r7, #0xff000000
    mov r0, r5
    movs r1, #1
    bl fs_bar_ptr
    mov r1, r8
    mov r2, r11
    ldr r3, [sp, #8]
    subs r3, #2 * BAR_IN
    orr r3, r3, #BAR_H << 16
    bl fs_bar_put

    @ Layer 2: inner fill (bx+2, by-2, bw-4, BAR_H-4): solid colour if ON, dark #181818 if OFF
    tst r7, #0x01000000
    ite ne
    bicne r9, r7, #0xff000000
    ldreq r9, =0x181818
    mov r0, r5
    movs r1, #2
    bl fs_bar_ptr
    add.w r1, r8, #2
    sub.w r2, r11, #2
    ldr r3, [sp, #8]
    subs r3, #2 * BAR_IN + 4
    orr r3, r3, #(BAR_H - 4) << 16
    bl fs_bar_put

    @ Force all 3 layers dirty so back-to-front redraw is always complete
    movs r6, #0
38: mov r0, r5
    mov r1, r6
    bl fs_bar_ptr
    ldr r2, [r0, #0x18]
    cbz r2, 39f
    movs r0, #1
    strb.w r0, [r2, #0x24]
39: adds r6, #1
    cmp r6, #BAR_LAYERS
    blo 38b
    b 52f

45: cbz r6, 50f                     @ already hidden
    movs r0, #0
    str.w r0, [r4, r5, lsl #2]
    movs r6, #0
46: mov r0, r5
    mov r1, r6
    bl fs_bar_ptr
    movs r1, #0
    ldr r3, =R_VIS
    blx r3
    adds r6, #1
    cmp r6, #BAR_LAYERS
    blo 46b
    @ Mark box k (image + texts) dirty so stock repaints clean box foot
    movs r1, #0x28
    mul r1, r1, r5
    movs r0, #1
    ldr r2, =BOX_IMG_NODE
    add r2, r1
    strb.w r0, [r2, #0x24]
    ldr r2, =BOX_T1_NODE
    add r2, r1
    strb.w r0, [r2, #0x24]
    ldr r2, =BOX_T2_NODE
    add r2, r1
    strb.w r0, [r2, #0x24]

50: @ Dirty propagation: if bar is shown and box (or its texts) is dirty, mark all 3 bar layers dirty
    adr.w r4, fs_bar_key
    ldr.w r0, [r4, r5, lsl #2]
    cbz r0, 52f
    movs r1, #0x28
    mul r1, r1, r5
    ldr r2, =BOX_IMG_NODE
    add r2, r1
    ldrb.w r0, [r2, #0x24]
    ldr r2, =BOX_T1_NODE
    add r2, r1
    ldrb.w r3, [r2, #0x24]
    orrs r0, r3
    ldr r2, =BOX_T2_NODE
    add r2, r1
    ldrb.w r3, [r2, #0x24]
    orrs r0, r3
    cbz r0, 52f
    movs r6, #0
51: mov r0, r5
    mov r1, r6
    bl fs_bar_ptr
    ldr r2, [r0, #0x18]
    cbz r2, 510f
    movs r0, #1
    strb.w r0, [r2, #0x24]
510:
    adds r6, #1
    cmp r6, #BAR_LAYERS
    blo 51b

52: @ Erase any dirty layer and record bit k in drawn_mask
    movs r6, #0
53: mov r0, r5
    mov r1, r6
    bl fs_bar_ptr
    mov r7, r0
    ldr r2, [r7, #0x18]
    cbz r2, 54f
    ldrb.w r0, [r2, #0x24]
    cbz r0, 54f
    adr.w r4, fs_ui_state
    ldrb r1, [r4, #1]
    movs r0, #1
    lsls r0, r5
    orrs r1, r0
    strb r1, [r4, #1]
    ldr r0, [sp, #0]
    mov r1, r0
    mov r2, r7
    ldr r3, =R_ERASE
    blx r3
54: adds r6, #1
    cmp r6, #BAR_LAYERS
    blo 53b

    adds r10, #0x24
    adds r5, #1
    cmp r5, #6
    blo 20b

    ldr r3, =WUNLOCK
    blx r3
99: add sp, #36
    pop {r4-r11, pc}

.thumb_func
.global fs_ui_after
fs_ui_after:                        @ (r0=fb, r1=view) after stock HOME_PAINT
    adr.w r2, fs_ui_state
    ldrb r3, [r2, #1]
    cbz r3, 9f
    push {r4, r5, r6, r7, r8, lr}
    mov r4, r0
    mov r5, r3
    movs r0, #0
    strb r0, [r2, #1]
    ldr r3, =WLOCK
    blx r3
    movs r6, #0
1:  lsr.w r0, r5, r6
    tst r0, #1
    beq 3f
    movs r7, #0
2:  mov r0, r6
    mov r1, r7
    bl fs_bar_ptr
    mov r2, r0
    mov r0, r4
    mov r1, r4
    ldr r3, =R_DRAW
    blx r3
    adds r7, #1
    cmp r7, #BAR_LAYERS
    blo 2b
3:  adds r6, #1
    cmp r6, #6
    blo 1b
    ldr r3, =WUNLOCK
    blx r3
    pop {r4, r5, r6, r7, r8, pc}
9:  bx lr

.ltorg
.balign 4
fs_footsw_in:
    .asciz "FootswIn"
.balign 4
fs_hold_times:                      @ Hold Time 0..4: 0.4, 0.5, 0.6, 0.8, 1.0 s (counter > this)
    .word 399999, 499999, 599999, 799999, 999999
fs_hold_us:                         @ active hold threshold (default 0.6 s)
    .word 599999
fs_cat_rgb:                         @ 24 stock block category RGBs (0=Input .. 23=Looper)
    .word 0xb4b4b4, 0xb4b4b4, 0xb4b4b4, 0xb4b4b4    @ 0..3 In, Out, Split, Join
    .word 0xffae39, 0xffff00, 0xffff00, 0x2995de    @ 4..7 Dist, Dyn, EQ, Mod
    .word 0x00ff00, 0xee5920, 0xac48de, 0xac48de    @ 8..11 Delay, Reverb, Pitch, Synth
    .word 0xac48de, 0xac48de, 0x10ffff, 0x10ffff    @ 12..15 Filter, Wah, Vol, Pan
    .word 0xff0000, 0xff0000, 0xff0000, 0xee3094    @ 16..19 Amp, Preamp, Cab, IR
    .word 0x10ffff, 0x10ffff, 0x10ffff, 0xb4b4b4    @ 20..23 Send, Return, FX Loop, Looper
fs_pending:
    .space 8
fs_latched:
    .space 8
fs_ui_state:                        @ +0 inited, +1 drawn_mask
    .space 4
fs_bar_key:
    .space 24
fs_bar_xy:
    .space 24
fs_bars:
    .space BAR_N * BAR_SZ
.balign 4
