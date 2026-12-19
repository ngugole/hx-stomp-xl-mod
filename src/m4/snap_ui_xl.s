@ snap_ui_xl.s - HX Stomp XL 3.80.0 Snapshot UI enhancements (100% stock 4-snapshot compatible):
@   1. Fix LED + box lit on snapshot-cycling footswitches (snap_press_hook at 0x28dd81c6 & 0x28dcc324)
@   2. Top-right 18x18 folded corner in the next snapshot's colour on Stomp-mode cycling footswitches (FS1..FS6)
@   3. Coloured top-right snapshot camera icon (VIEW + 0x14) matching the active snapshot's colour (Auto keeps stock)
@   (Paired with tools/snap_ui_assets.py whitening Play_Gray/Play_GrayLong; stock 0x28dca0d4 already sets black text
@   on all light lit snapshot boxes: White, LtOrange, Yellow, Green, Turquoise.)
@
@ Build-generated snap_ui.inc supplies SNAP_CAM_BASE and SNAP_EAR_BASE (Entry 7 IDs).
.syntax unified
.thumb
.include "snap_ui.inc"

.equ EAR_SIZE,        18
.equ EAR_SZ,          0x4c          @ image widget (0x24) + node (0x28)
.equ EARS_N,          6             @ FS1..FS6 (CC slots 6..11)
.equ SNAP_COLOURS_N,  10            @ snapshot colours 1..10 (White..Pink)
.equ CC_SNAPSHOT,     15            @ Command Center Snapshot command type

@ Snapshot manager record layout (stock 4 snapshots 0..3)
.equ SN_RECS,         0x0c
.equ SN_REC,          0x278
.equ SN_FS_OFF,       0x1e8
.equ SN_FS_SZ,        9
.equ SN_SWITCHES,     0xa02

@ HX Stomp XL 3.80.0 addresses (Thumb + 1 for blx)
.equ VIEW,            0x2812b5e8
.equ ICON_W,          VIEW + 0x14   @ top-right snapshot camera image widget
.equ BOX_IMG,         VIEW + 0x60   @ 6 box image widgets, stride 0x24 (+0x0c x, +0x10 y, +0x1d vis)
.equ BOX_IMG_NODE,    VIEW + 0x138  @ 6 box image nodes, stride 0x28 (+0x24 dirty)
.equ BOX_T1_NODE,     VIEW + 0x348  @ 6 box text1 nodes, stride 0x28 (+0x24 dirty)
.equ BOX_T2_NODE,     VIEW + 0x5c0  @ 6 box text2 nodes, stride 0x28 (+0x24 dirty)

.equ SNAP_MANAGER,    0x28d98c35    @ () -> manager
.equ SNAP_CURRENT,    0x28de958d    @ (manager) -> 0..3
.equ SNAP_COLOUR_OF,  0x28de8dbd    @ (manager, snap 0..3) -> 0 (Auto) or 1..10
.equ CC_GET,          0x28d98c25    @ () -> Command Center (+0x74+s type, +0x84+7*s params)
.equ CC_VALUE,        0x28dec71d    @ (cc, slot, param) -> value
.equ FS_CTRL,         0x28d98cb5    @ () -> footswitch controller (+0x4d mode: 0 = Stomp)
.equ GET_VALUE,       0x28e25c71    @ (id, out_buf) -> status; value at out_buf + 4

@ Widget veneers
.equ WLOCK,           0x28e2ad41
.equ WUNLOCK,         0x28e2adf1
.equ IMG_INIT,        0x28e2af59
.equ IMG_POS,         0x28e2ae51
.equ IMG_ANCHOR,      0x28e2ae19
.equ IMG_VIS,         0x28e2afa9
.equ IMG_SET,         0x28e2ade1
.equ IMG_ERASE,       0x28e2ad71
.equ IMG_DRAW,        0x28e2b001

@ ----------------------------------------------------------------------------
@ 1. Fix LED + box lit on snapshot-cycling footswitches
@ ----------------------------------------------------------------------------
.balign 4
.thumb_func
.global snap_press_hook
snap_press_hook:                    @ replaces bl 0x28dec71c at 0x28dd81c6 (LED) & 0x28dcc324 (box label)
    push {r4, lr}                   @ (cc, slot, param=2) -> Press value, or cur+3 if cur is in switch's cycle
    mov r4, r1
    ldr r3, =CC_VALUE
    blx r3
    mov r1, r4
    bl snap_shown
    pop {r4, pc}

snap_shown:                         @ (value, CC slot) -> shown value (cur+3 if active snap is in switch's cycle)
    cmp r0, #3                      @ 0=None, 1=Next, 2=Prev stay untouched; 3..6 = Snap 1..4
    blo 9f
    push {r0, r4, r5, lr}
    mov r5, r1
    ldr r3, =SNAP_MANAGER
    blx r3
    mov r4, r0
    mov r1, r5
    bl snaps_fs_set                 @ r0 = 4-bit mask of snapshots 0..3 called by slot
    mov r5, r0
    mov r0, r4
    ldr r3, =SNAP_CURRENT
    blx r3                          @ r0 = current snapshot 0..3
    cmp r0, #4
    bhs 8f
    lsr.w r1, r5, r0
    tst r1, #1
    beq 8f
    adds r0, #3
    str r0, [sp]                    @ overwrite saved r0 with cur + 3
8:  pop {r0, r4, r5, pc}
9:  bx lr

snaps_fs_set:                       @ (manager, CC slot) -> r0 bitmask (bits 0..3) of snapshots called by slot
    push {r4, r5, r6, r7, r8, lr}
    mov r4, r0
    mov r7, r1
    ldrb.w r5, [r4, #SN_SWITCHES]
    cmp r5, #14
    it hi
    movhi r5, #14
    movs r6, #0
1:  cmp r6, r5
    bhs 8f
    movs r0, #SN_FS_SZ
    mla r8, r0, r6, r4
    ldrb.w r0, [r8, #SN_RECS + SN_FS_OFF]
    cmp r0, r7
    beq 2f
    adds r6, #1
    b 1b
2:  movs r0, #SN_FS_SZ              @ r8 = entry offset inside each record
    mul r8, r0, r6
    add.w r8, r8, #SN_FS_OFF
    movs r6, #0                     @ bitmask
    movs r5, #0                     @ snapshot 0..3
3:  mov.w r3, #SN_REC
    mla r0, r3, r5, r4
    add r0, r8
    ldrb.w r1, [r0, #SN_RECS]       @ verify entry belongs to this slot
    cmp r1, r7
    bne 6f
    ldrb.w r1, [r0, #SN_RECS + 3]   @ Press (param 2)
    cbnz r1, 5f
    ldrb.w r1, [r0, #SN_RECS + 4]   @ Release (param 3)
5:  subs r1, #3
    cmp r1, #4
    bhs 6f
    movs r0, #1
    lsls r0, r1
    orrs r6, r0
6:  adds r5, #1
    cmp r5, #4
    blo 3b
    mov r0, r6
    pop {r4, r5, r6, r7, r8, pc}
8:  movs r0, #0
    pop {r4, r5, r6, r7, r8, pc}

snaps_fs_val:                       @ (manager, CC slot, snap 0..3) -> Press (else Release) value in snap's record, or 0
    push {r4, r5, r6, lr}
    cmp r2, #4
    bhs 8f
    ldrb.w r5, [r0, #SN_SWITCHES]
    cmp r5, #14
    it hi
    movhi r5, #14
    mov.w r3, #SN_REC
    mla r4, r3, r2, r0
    add.w r4, r4, #SN_RECS + SN_FS_OFF
    movs r6, #0
1:  cmp r6, r5
    bhs 8f
    ldrb r3, [r4]
    cmp r3, r1
    beq 2f
    adds r4, #SN_FS_SZ
    adds r6, #1
    b 1b
2:  ldrb r0, [r4, #3]               @ Press
    cbnz r0, 9f
    ldrb r0, [r4, #4]               @ Release
9:  pop {r4, r5, r6, pc}
8:  movs r0, #0
    pop {r4, r5, r6, pc}

ear_next_col:                       @ (manager, cc, slot) -> colour index 0..9 (colours 1..10), or 10 (Auto/grey)
    push {r4, r5, r6, lr}
    mov r4, r0                      @ manager
    mov r5, r2                      @ slot
    movs r3, #7
    mla r3, r3, r5, r1
    ldrb.w r0, [r3, #0x84 + 2]      @ live Press
    cbnz r0, 1f
    ldrb.w r0, [r3, #0x84 + 3]      @ live Release
1:  mov r1, r5
    bl snap_shown                   @ snapshot shown on box (active if in cycle, else next press)
    subs r2, r0, #3
    cmp r2, #4
    bhs 8f
    mov r0, r4
    mov r1, r5
    bl snaps_fs_val                 @ snapshot recalled on next press from shown snapshot
    subs r1, r0, #3
    cmp r1, #4
    bhs 8f
    mov r0, r4
    ldr r3, =SNAP_COLOUR_OF
    blx r3
    subs r0, #1
    cmp r0, #SNAP_COLOURS_N
    blo 9f
8:  movs r0, #SNAP_COLOURS_N        @ 10 = grey (Auto / uncoloured)
9:  pop {r4, r5, r6, pc}

snap_get_setting:                   @ (setting_id) -> value, or 0 on error
    push {r4, lr}
    sub sp, #16
    mov r1, sp
    ldr r3, =GET_VALUE
    blx r3
    ldr r1, [sp, #4]
    add sp, #16
    cmp r0, #0
    ite lt
    movlt r0, #0
    movge r0, r1
    pop {r4, pc}

@ ----------------------------------------------------------------------------
@ 2. Constructor: init 6 folded-corner image widgets (hidden)
@ ----------------------------------------------------------------------------
.thumb_func
.global snap_ui_ctor
snap_ui_ctor:                       @ called after stock HOME_CTOR
    push {r4, r5, r6, lr}
    adr.w r4, snap_ears
    movs r5, #0
1:  mov r0, r4
    add.w r1, r4, #0x24             @ node right after image widget
    ldr r3, =IMG_INIT
    blx r3
    mov r0, r4
    movs r1, #6                     @ top-left anchor, matching stock boxes
    ldr r3, =IMG_ANCHOR
    blx r3
    mov r0, r4
    movs r1, #0
    ldr r3, =IMG_VIS
    blx r3
    movs r0, #0
    strb.w r0, [r4, #0x48]          @ clear initial dirty flag on never-shown ear node
    adds r4, #EAR_SZ
    adds r5, #1
    cmp r5, #EARS_N
    blo 1b
    adr.w r4, snap_state
    movs r0, #1
    strb r0, [r4, #0]               @ inited = 1
    pop {r4, r5, r6, pc}

@ ----------------------------------------------------------------------------
@ 3. Pre-paint: colour top-right snapshot camera + update & erase folded corners
@ ----------------------------------------------------------------------------
.thumb_func
.global snap_ui_before
snap_ui_before:                     @ (r0=fb, r1=view) before stock HOME_PAINT
    push {r4-r11, lr}
    sub sp, #12                     @ [sp+0]=fb, [sp+4]=view, [sp+8]=box_w (or 0 if not Stomp/boxes hidden)
    str r0, [sp, #0]
    str r1, [sp, #4]
    adr.w r4, snap_state
    ldrb r2, [r4, #0]
    cmp r2, #0
    beq.w 99f                       @ not initialized yet

    @ --- Part A: Coloured top-right snapshot camera icon (VIEW + 0x14) ---
    ldr r3, =SNAP_MANAGER
    blx r3
    mov r6, r0                      @ r6 = manager
    ldr r3, =SNAP_CURRENT
    blx r3
    mov r5, r0                      @ r5 = current snap 0..3
    cmp r5, #4
    bhs 20f
    mov r0, r6
    mov r1, r5
    ldr r3, =SNAP_COLOUR_OF
    blx r3                          @ r0 = colour 0 (Auto) or 1..10
    subs r1, r0, #1
    cmp r1, #SNAP_COLOURS_N
    bhs 10f
    movw r2, #SNAP_CAM_BASE
    add.w r2, r2, r1, lsl #2        @ SNAP_CAM_BASE + (col - 1) * 4 + snap
    add r7, r2, r5
    b 12f
10: movs r0, #0x49                  @ Auto: keep stock Recall (white) vs Discard (red) camera
    bl snap_get_setting
    cbnz r0, 11f
    adr.w r2, stock_cam_white
    b 13f
11: adr.w r2, stock_cam_red
13: ldrh.w r7, [r2, r5, lsl #1]
12: ldr r4, =ICON_W
    ldr r0, [r4]                    @ current image ID on VIEW + 0x14
    cmp r0, r7
    beq 20f
    ldr r3, =WLOCK
    blx r3
    mov r0, r4
    mov r1, r7
    ldr r3, =IMG_SET
    blx r3
    ldr r3, =WUNLOCK
    blx r3

    @ --- Part B: Folded corners on Stomp-mode snapshot-cycling footswitches ---
20: movs r0, #0
    str r0, [sp, #8]                @ box_w = 0 -> hide all corners
    ldr r1, [sp, #4]                @ view
    ldrb r2, [r1, #3]               @ [view + 3] != 0 -> boxes hidden by overlay
    cbnz r2, 22f
    ldr r3, =FS_CTRL
    blx r3
    cbz r0, 22f
    ldrb.w r2, [r0, #0x4d]          @ footswitch mode: 0 = Stomp
    cbnz r2, 22f
    ldr r3, =CC_GET
    blx r3
    mov r8, r0                      @ r8 = Command Center
    cbz r0, 22f
    movs r0, #0x13                  @ Stomp Mode setting: 1 = 6 Switches (102 px), 0 = 4 Switches (121 px)
    bl snap_get_setting
    cmp r0, #1
    ite eq
    moveq r0, #102
    movne r0, #121
    str r0, [sp, #8]
    b 23f
22: movs r8, #0
23: adr.w r4, snap_state
    movs r0, #0
    strb r0, [r4, #1]               @ snap_ear_drawn = 0

    ldr r3, =WLOCK
    blx r3

    movs r5, #0                     @ k = 0..5
    adr.w r9, snap_ears             @ r9 = &snap_ears[k]
    ldr r10, =BOX_IMG               @ r10 = &BOX_IMG[k]
30: movs r7, #0                     @ r7 = want_pic (0 = hidden)
    ldr r0, [sp, #8]                @ box_w
    cbz r0, 40f
    ldrb r1, [r10, #0x1d]           @ box visible?
    cbz r1, 40f
    add.w r1, r8, r5
    ldrb.w r1, [r1, #0x74 + 6]      @ CC command type for slot 6 + k
    cmp r1, #CC_SNAPSHOT
    bne 40f
    mov r0, r6                      @ manager
    adds r1, r5, #6                 @ slot 6 + k
    bl snaps_fs_set
    subs r1, r0, #1                 @ 2+ snapshots iff (mask & (mask - 1)) != 0
    ands r0, r1
    beq 40f
    mov r0, r6                      @ manager
    mov r1, r8                      @ cc
    adds r2, r5, #6                 @ slot 6 + k
    bl ear_next_col                 @ 0..10
    movw r1, #SNAP_EAR_BASE
    add r7, r0, r1                  @ want_pic = SNAP_EAR_BASE + col_idx

40: adr.w r4, snap_state
    add.w r11, r4, #2               @ snap_ear_on[0..5]
    ldrb r0, [r11, r5]
    cbz r7, 45f

    @ Show / update ear k at box's top-right corner: (box_x + box_w - EAR_SIZE, box_y)
    ldr r1, [r10, #0x0c]            @ box_x
    ldr r2, [sp, #8]                @ box_w
    add r1, r2
    subs r1, #EAR_SIZE
    ldr r2, [r10, #0x10]            @ box_y
    ldr r3, [r9, #0x0c]
    cmp r3, r1
    bne 41f
    ldr r3, [r9, #0x10]
    cmp r3, r2
    beq 42f
41: push {r0, r4}
    mov r0, r9
    ldr r3, =IMG_POS
    blx r3
    pop {r0, r4}
42: add.w r3, r4, #8                @ snap_ear_pic[0..5] (halfwords)
    ldrh.w r2, [r3, r5, lsl #1]
    cmp r2, r7
    beq 43f
    strh.w r7, [r3, r5, lsl #1]
    push {r0, r4}
    mov r0, r9
    mov r1, r7
    ldr r3, =IMG_SET
    blx r3
    pop {r0, r4}
43: cbnz r0, 50f                    @ already visible
    movs r0, #1
    strb r0, [r11, r5]
    mov r0, r9
    movs r1, #1
    ldr r3, =IMG_VIS
    blx r3
    b 50f

45: cbz r0, 50f                     @ already hidden
    movs r0, #0
    strb r0, [r11, r5]
    mov r0, r9
    movs r1, #0
    ldr r3, =IMG_VIS
    blx r3
    @ Mark box k's image node dirty so HOME_PAINT restores the corner under the erased ear
    movs r1, #0x28
    ldr r2, =BOX_IMG_NODE
    mla r2, r1, r5, r2
    movs r0, #1
    strb.w r0, [r2, #0x24]

    @ Dirty propagation: if ear k is visible and box k (or its texts) is dirty, mark ear k dirty too
50: ldrb r0, [r9, #0x1d]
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
    ldr r2, [r9, #0x20]             @ ear node ptr
    cbz r2, 52f
    movs r0, #1
    strb.w r0, [r2, #0x24]

    @ Erase ear k if its node is dirty, and record bit k for snap_ui_after
52: ldr r2, [r9, #0x20]
    cbz r2, 55f
    ldrb.w r0, [r2, #0x24]
    cbz r0, 55f
    adr.w r4, snap_state
    ldrb r1, [r4, #1]
    movs r0, #1
    lsls r0, r5
    orrs r1, r0
    strb r1, [r4, #1]
    ldr r0, [sp, #0]                @ fb
    mov r1, r0
    mov r2, r9
    ldr r3, =IMG_ERASE
    blx r3

55: adds r9, #EAR_SZ
    adds r10, #0x24
    adds r5, #1
    cmp r5, #EARS_N
    blo 30b

    ldr r3, =WUNLOCK
    blx r3
99: add sp, #12
    pop {r4-r11, pc}

@ ----------------------------------------------------------------------------
@ 4. Post-paint: draw dirty folded corners on top of the stock boxes
@ ----------------------------------------------------------------------------
.thumb_func
.global snap_ui_after
snap_ui_after:                      @ (r0=fb, r1=view) after stock HOME_PAINT
    adr.w r2, snap_state
    ldrb r3, [r2, #1]               @ snap_ear_drawn mask
    cbz r3, 9f
    push {r4, r5, r6, r7, r8, lr}
    mov r4, r0                      @ fb
    mov r5, r3                      @ mask
    movs r0, #0
    strb r0, [r2, #1]
    ldr r3, =WLOCK
    blx r3
    movs r6, #0
    adr.w r7, snap_ears
1:  lsr.w r0, r5, r6
    tst r0, #1
    beq 2f
    mov r0, r4
    mov r1, r4
    mov r2, r7
    ldr r3, =IMG_DRAW
    blx r3
2:  adds r7, #EAR_SZ
    adds r6, #1
    cmp r6, #EARS_N
    blo 1b
    ldr r3, =WUNLOCK
    blx r3
    pop {r4, r5, r6, r7, r8, pc}
9:  bx lr

.ltorg
.balign 4
stock_cam_white:                    @ stock Icon_Snapshot1..4 (Snapshot Edits = Recall)
    .hword 416, 113, 271, 436
stock_cam_red:                      @ stock Icon_Snapshot1Red..4Red (Snapshot Edits = Discard)
    .hword 342, 261, 79, 53
.balign 4
snap_state:                         @ +0 inited, +1 drawn_mask, +2..+7 ear_on[6], +8..+19 ear_pic[6]
    .space 20
.balign 4
snap_ears:                          @ 6 x (0x24 image widget + 0x28 node) = 456 bytes
    .space EARS_N * EAR_SZ
.balign 4
