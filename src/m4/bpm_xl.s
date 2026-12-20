@ bpm_xl.s - HX Stomp XL 3.80.0: HXtra's BPM Display (src/m4/bpm.s, wisemandenny, GPL-3.0) ported to XL 3.80.0
@ using the verified addresses in stomp-dxl's BPM_XL_MAP.md.
@
@ Shows the tempo as text at the top left of the Home screen (2, 238) in the Font Size and Color selected in
@ Global Settings > BPM Display, plus an optional 30 px beat dot (Left, Right, Both, Off) synced to the TAP
@ footswitch's ring (red on tap, dimmed when unlit).
@ Virtual Global Settings IDs (container 106, matching HXtra):
@   0xce  bpm.font   (0..4: XL, L, M, S, Off; default 1 = L)
@   0xcf  bpm.color  (0..9: White, Gray, Red, Orange, Yellow, Green, Cyan, Blue, Purple, Tempo; default 0 = White)
@   0xd0  bpm.dot    (0..3: Left, Right, Both, Off; default 0 = Left)
.syntax unified
.thumb

.equ BPM_DOTS,        8             @ rectangles: 4 per 14 px dot (Left + Right)
.equ BPM_DOT_R_X,     242           @ Right dot x0 (242..255, left of snapshot camera)
.equ BPM_DOT_R_TOP,   229           @ Right dot top (aligned with preset number 01A)
.equ SHOW_MS,         1000          @ wait 1 s after first main-view paint, then repaint until 1.5 s (boot bar fix)

.equ SETTING_BPM_FONT,         0xce
.equ SETTING_BPM_FONT_MAX,     4
.equ SETTING_BPM_FONT_DEFAULT, 1
.equ SETTING_BPM_COLOR,        0xcf
.equ SETTING_BPM_COLOR_MAX,    9
.equ SETTING_BPM_COLOR_DEFAULT,0
.equ SETTING_BPM_DOT,          0xd0
.equ SETTING_BPM_DOT_MAX,      3
.equ SETTING_BPM_DOT_DEFAULT,  0
.equ SETTING_TAP_COLOR,        0xd4
.equ SETTING_TAP_COLOR_MAX,    11   @ 0..9 Red..White, 10 Rainbow, 11 Random
.equ SETTING_TAP_COLOR_DEFAULT,0
.equ TAP_RB_STEPS,             24

@ HX Stomp XL 3.80.0 addresses (all Thumb + 1 for blx/bx where called)
.equ BPM_HOME_CTOR,   0x28dccb99    @ main view constructor (bl at 0x28d99834)
.equ BPM_HOME_PAINT,  0x28dcc98d    @ main view paint (literal at 0x28d99a44)
.equ BPM_STORE_WRITE, 0x28e25505    @ settings store write (bl at 0x28e258be, 0x28e25d62, 0x28e25ffa)
.equ BPM_GET_VALUE,   0x28e25c71    @ GET_VALUE(id, out) -> value at out + 4
.equ BPM_REPAINT,     0x28dbb631    @ (list B, list A): XL main view is on list B -> (1, 0)
.equ BPM_CLOCK,       0x28da93ad    @ () -> us clock
.equ BPM_EXTRNL,      0x28d994cd    @ () -> Extrnl tempo flag
.equ BPM_LED_COLOUR,  0x28dbb309    @ (led, 0xCCBBGGRR) -> set physical ring colour
.equ BPM_BEAT_TURN,   0x281ce1b4    @ stock beat's last turn (us)
.equ BPM_FS_FUNCS,    0x28128d6c    @ footswitch function bytes, stride 2 (slots 0..7; 1 = TAP)
.equ BPM_TAP_CONT,    0x28d9eed9    @ tap core past prologue `push {r4, lr}; sub sp, #0x18` (0x28d9eed4)
.equ BPM_LEDSEND_LIT, 0x281ca1cc    @ literal loaded by LED send prologue at 0x28d9bc64
.equ BPM_LEDSEND_CONT,0x28d9bc69    @ LED send past `push {lr}; ldr r3, [pc, #0x8c]`

@ XL widget veneers
.equ BPM_WLOCK,       0x28e2ad41
.equ BPM_WUNLOCK,     0x28e2adf1
.equ BPM_T_INIT,      0x28e2b009
.equ BPM_T_POS,       0x28e2af01
.equ BPM_T_ANCHOR,    0x28e2ade9
.equ BPM_T_FONT,      0x28e2ae41
.equ BPM_T_COLOUR,    0x28e2ae79
.equ BPM_T_SETTEXT,   0x28e2adc9
.equ BPM_T_VIS,       0x28e2ae89
.equ BPM_T_ERASE,     0x28e2aef1
.equ BPM_T_DRAW,      0x28e2ae39
.equ BPM_R_INIT,      0x28e2aea1
.equ BPM_R_ANCHOR,    0x28e2afd1
.equ BPM_R_POS,       0x28e2aeb9
.equ BPM_R_SIZE,      0x28e2aed1
.equ BPM_R_COLOUR,    0x28e2ad91
.equ BPM_R_VIS,       0x28e2afc1
.equ BPM_R_ERASE,     0x28e2ad99
.equ BPM_R_DRAW,      0x28e2ae11

.balign 4
.thumb_func
.global bpm_ctor_wrap
bpm_ctor_wrap:                      @ replaces bl 0x28dccb98 at 0x28d99834
    push {r4, r5, lr}
    ldr r3, =BPM_HOME_CTOR
    blx r3
    mov r4, r0
    mov r5, r1
    bl bpm_construct
    mov r0, r4
    mov r1, r5
    pop {r4, r5, pc}

.thumb_func
.global bpm_paint_wrap
bpm_paint_wrap:                     @ replaces paint literal 0x28dcc98d at 0x28d99a44
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    bl bpm_before
    mov r0, r4
    mov r1, r5
    ldr r3, =BPM_HOME_PAINT
    blx r3
    mov r6, r0
    mov r0, r4
    mov r1, r5
    bl bpm_after
    mov r0, r6
    pop {r4, r5, r6, pc}

.thumb_func
.global bpm_store_wrap
bpm_store_wrap:                     @ replaces bl 0x28e25504 at 0x28e258be, 0x28e25d62, 0x28e25ffa
    push {r4, r5, r6, lr}
    mov r4, r0                      @ save setting ID
    ldr r3, =BPM_STORE_WRITE
    blx r3
    mov r5, r0
    mov r6, r1
    mov r0, r4
    bl bpm_written
    mov r0, r5
    mov r1, r6
    pop {r4, r5, r6, pc}

.thumb_func
.global bpm_tapled_wrap
bpm_tapled_wrap:                    @ replaces bl GET_VALUE at 0x28d9f044 & 0x28dd7cca (Tap Tempo LED ID 26)
    push {r4, lr}
    mov r4, r1                      @ out ptr
    ldr r3, =BPM_GET_VALUE
    blx r3
    cmp r0, #0
    blt 1f
    ldr r2, [r4, #4]
    adr.w r3, bpm_data
    strb r2, [r3, #6]               @ save real Tap Tempo LED setting
    movs r2, #1
    str r2, [r4, #4]                @ force On so stock keeps blinking for the beat dot
1:  pop {r4, pc}

.thumb_func
.global bpm_tap_wrap
bpm_tap_wrap:                       @ b.w from 0x28d9eed4 (push {r4, lr}; sub sp, #0x18)
    push {r0-r3, lr}
    bl bpm_tap
    pop {r0-r3, lr}
    push {r4, lr}
    sub sp, #0x18
    ldr r12, =BPM_TAP_CONT
    bx r12

.thumb_func
.global bpm_tap_led_beat
bpm_tap_led_beat:                   @ replaces bl LED_COLOUR at 0x28d9eddc (internal beat turn -> advances Rainbow/Random)
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    movs r0, #1
    bl tap_pick_colour              @ r0 = 0x00BBGGRR LED colour
    and r5, r5, #0xff000000         @ keep top control byte (0xc0)
    orr r1, r5, r0
    mov r0, r4
    ldr r3, =BPM_LED_COLOUR
    blx r3
    pop {r4, r5, r6, pc}

.thumb_func
.global bpm_tap_led_again
bpm_tap_led_again:                  @ replaces bl LED_COLOUR at 0x28d9ee84 & 0x28d9f0f8 (tap / enable -> current colour)
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    movs r0, #0
    bl tap_pick_colour
    and r5, r5, #0xff000000
    orr r1, r5, r0
    mov r0, r4
    ldr r3, =BPM_LED_COLOUR
    blx r3
    pop {r4, r5, r6, pc}

tap_pick_colour:                    @ (advance 0/1) -> r0 = 0x00BBGGRR LED colour; updates bpm_tap_rgb (0x00RRGGBB)
    push {r4, r5, r6, lr}
    mov r4, r0
    movs r0, #SETTING_TAP_COLOR
    movs r1, #SETTING_TAP_COLOR_MAX
    movs r2, #SETTING_TAP_COLOR_DEFAULT
    bl bpm_setting_get              @ 0..11
    cmp r0, #10
    blo 1f
    adr.w r5, tap_state
    cmp r0, #10
    bne 2f
    @ Rainbow: 24 smooth steps around the wheel
    ldrb r1, [r5, #0]
    cbz r4, 3f
    adds r1, #1
    cmp r1, #TAP_RB_STEPS
    it hs
    movhs r1, #0
    strb r1, [r5, #0]
3:  adr.w r2, tap_rb_texts
    ldr.w r3, [r2, r1, lsl #2]
    str r3, [r5, #8]                @ bpm_tap_rgb
    adr.w r2, tap_rb_leds
    ldr.w r0, [r2, r1, lsl #2]
    pop {r4, r5, r6, pc}
2:  @ Random: LCG step over 0..9 palette (never repeating previous colour)
    ldrb r1, [r5, #1]
    cbz r4, 4f
    ldr r2, [r5, #4]
    ldr r3, =1664525
    mul r2, r2, r3
    ldr r3, =1013904223
    add r2, r3
    str r2, [r5, #4]
    lsrs r2, r2, #16
    movs r3, #9
    udiv r0, r2, r3
    mls r2, r0, r3, r2              @ 0..8
    cmp r2, r1
    it hs
    addhs r2, #1                    @ 0..9 != old r1
    mov r1, r2
    strb r1, [r5, #1]
4:  mov r0, r1
1:  adr.w r2, tap_texts
    ldr.w r3, [r2, r0, lsl #2]
    adr.w r5, tap_state
    str r3, [r5, #8]                @ bpm_tap_rgb
    adr.w r2, tap_leds
    ldr.w r0, [r2, r0, lsl #2]
    pop {r4, r5, r6, pc}

.thumb_func
bpm_written:                        @ r0 setting ID: repaint main view on Tempo Select / Global BPM / Preset BPM
    subs r0, #14
    cmp r0, #2
    bls bpm_repaint
    bx lr

bpm_repaint:                        @ request main view repaint (list B = (1, 0) on XL)
    adr.w r1, bpm_data
    ldr r0, [r1]
    cbz r0, bpm_unpainted
    ldrb r0, [r1, #7]
    cbz r0, bpm_unpainted
    movs r0, #1
    movs r1, #0
    ldr r3, =BPM_REPAINT
    bx r3
bpm_unpainted:
    bx lr

.thumb_func
.global bpm_ledsend
bpm_ledsend:                        @ b.w from 0x28d9bc64 (push {lr}; ldr r3, =0x281ca1cc)
    push {lr}
    cmp r0, #7                      @ XL has 8 footswitch LEDs (0..7)
    bhi bpm_sent
    lsls r2, r1, #8                 @ low 3 bytes = colour; 0 = off
    it ne
    movne r2, #1
    adr.w r3, bpm_rings
    strb r2, [r3, r0]
    cbz r2, bpm_sent
    ldr r3, =BPM_FS_FUNCS
    ldrb.w r2, [r3, r0, lsl #1]
    cmp r2, #1
    bne bpm_sent
    adr.w r3, bpm_data
    ldrb r2, [r3, #6]
    cmp r2, #0
    it eq
    moveq r1, #0                    @ Tap Tempo LED is Off: keep physical ring dark
bpm_sent:
    ldr r3, =BPM_LEDSEND_LIT
    ldr r12, =BPM_LEDSEND_CONT
    bx r12

.thumb_func
.global bpm_tick
bpm_tick:                           @ called after LED task's 1 ms sleep: keeps beat dot in sync with TAP ring
    push {r4, lr}
    adr.w r4, bpm_data
    ldr r0, [r4]
    cmp r0, #0
    beq bpm_ticked
    ldr r0, [r4, #8]
    movw r1, #1500
    cmp r0, r1
    bhs bpm_booted
    adds r0, #1
    str r0, [r4, #8]
    cmp r0, #SHOW_MS
    blo bpm_booted
    movs r1, #20
    udiv r2, r0, r1
    mls r0, r2, r1, r0
    cmp r0, #0
    it eq
    bleq bpm_repaint                @ repaint every 20 ms from 1.0..1.5 s after first paint
bpm_booted:
    ldr r1, =BPM_FS_FUNCS
    movs r2, #0
bpm_findtap:
    ldrb.w r0, [r1, r2, lsl #1]
    cmp r0, #1
    beq bpm_tapring
    adds r2, #1
    cmp r2, #8                      @ XL has 8 footswitch slots (0..7)
    bne bpm_findtap
    ldr r0, [r4, #16]               @ no TAP switch in this mode: run dot from stored period
    cbz r0, bpm_ticked
    ldr r3, =BPM_CLOCK
    blx r3
    ldr r2, [r4, #16]
    ldr r1, [r4, #12]
    subs r1, r0, r1
    movw r3, #1000
    udiv r1, r1, r3
    cmp r1, r2
    bhi bpm_restart
    cmp.w r1, r2, lsr #1
    bls bpm_ticked
    mul r2, r2, r3
    ldr r1, [r4, #12]
    add.w r1, r1, r2, lsr #1
    str r1, [r4, #12]
    ldrb r0, [r4, #4]
    eor r0, r0, #1
    b bpm_turn
bpm_restart:
    str r0, [r4, #12]
    b bpm_ticked
bpm_tapring:
    adr.w r1, bpm_rings
    ldrb r0, [r1, r2]
    ldrb r1, [r4, #4]
    cmp r0, r1
    beq bpm_ticked
    ldr r1, =BPM_BEAT_TURN
    ldr r1, [r1]
    str r1, [r4, #12]
bpm_turn:
    strb r0, [r4, #4]
    movs r0, #0
    strb r0, [r4, #5]               @ tap red ends at ring's next turn
    bl bpm_repaint
bpm_ticked:
    pop {r4, pc}

bpm_tap:                            @ before tap tempo core: light dot red immediately
    adr.w r0, bpm_data
    movs r1, #1
    strb r1, [r0, #4]
    strb r1, [r0, #5]
    b bpm_repaint

bpm_construct:                      @ after main view constructor: init widgets (hidden until SHOW_MS)
    push {r4, r5, r6, lr}
    adr.w r4, bpm_widget
    mov r0, r4
    adr.w r1, bpm_node
    ldr r3, =BPM_T_INIT
    blx r3
    mov r0, r4
    movs r1, #2
    movs r2, #238
    ldr r3, =BPM_T_POS
    blx r3
    mov r0, r4
    movs r1, #6                     @ top-left anchor
    ldr r3, =BPM_T_ANCHOR
    blx r3
    mov r0, r4
    movs r1, #2
    ldr r3, =BPM_T_FONT
    blx r3
    mov r0, r4
    adr.w r1, bpm_text
    movs r2, #16
    ldr r3, =BPM_T_SETTEXT
    blx r3
    mov r0, r4
    movs r1, #0
    ldr r3, =BPM_T_VIS
    blx r3
    adr.w r4, bpm_dot
    adr.w r5, bpm_dotnodes
    mov r6, r5
bpm_dotmake:
    mov r0, r4
    mov r1, r5
    ldr r3, =BPM_R_INIT
    blx r3
    mov r0, r4
    movs r1, #6
    ldr r3, =BPM_R_ANCHOR
    blx r3
    mov r0, r4
    movs r1, #0
    ldr r3, =BPM_R_VIS
    blx r3
    adds r4, #0x1c
    adds r5, #0x28
    cmp r4, r6
    bne bpm_dotmake
    pop {r4, r5, r6, pc}

bpm_before:                         @ before main view paint: read settings, format BPM, update & erase widgets
    push {r3-r9, lr}
    mov r8, r0
    adr.w r0, bpm_data
    movs r1, #1
    str r1, [r0]
    ldr r1, [r0, #8]
    cmp r1, #SHOW_MS
    it lo
    poplo {r3-r9, pc}
    movs r0, #SETTING_BPM_DOT
    movs r1, #SETTING_BPM_DOT_MAX
    movs r2, #SETTING_BPM_DOT_DEFAULT
    bl bpm_setting_get
    add.w r9, r0, #1                @ 1 left, 2 right, 3 both, 4 off
    movs r0, #SETTING_BPM_FONT
    movs r1, #SETTING_BPM_FONT_MAX
    movs r2, #SETTING_BPM_FONT_DEFAULT
    bl bpm_setting_get
    adr.w r1, bpm_data
    strb r0, [r1, #20]              @ remember Font Size index 0..4 for per-font dot alignment
    adr.w r1, bpm_fonts
    ldrb r5, [r1, r0]
    and r0, r9, #3
    orrs r0, r5
    adr.w r1, bpm_data
    strb r0, [r1, #7]
    movs r0, #SETTING_BPM_COLOR
    movs r1, #SETTING_BPM_COLOR_MAX
    movs r2, #SETTING_BPM_COLOR_DEFAULT
    bl bpm_setting_get
    cmp r0, #9                      @ Color = Tempo: follow Global Settings > Displays > Tap LED Color
    bne 1f
    movs r0, #SETTING_TAP_COLOR
    movs r1, #SETTING_TAP_COLOR_MAX
    movs r2, #SETTING_TAP_COLOR_DEFAULT
    bl bpm_setting_get
    cmp r0, #10
    blo 2f
    adr.w r1, tap_state
    ldr r6, [r1, #8]                @ live Rainbow / Random beat text RGB
    b 3f
2:  adr.w r1, tap_texts
    ldr.w r6, [r1, r0, lsl #2]
    b 3f
1:  adr.w r1, bpm_colours
    ldr.w r6, [r1, r0, lsl #2]
3:  mov r0, r5
    bl bpm_format
    adr.w r7, bpm_widget
    movs r1, #0
    cbz r5, bpm_textshow
    mov r0, r7
    mov r1, r5
    ldr r3, =BPM_T_FONT
    blx r3
    mov r0, r7
    mov r1, r6
    ldr r3, =BPM_T_COLOUR
    blx r3
    mov r0, r7
    adr.w r1, bpm_text
    movs r2, #16
    ldr r3, =BPM_T_SETTEXT
    blx r3
    movs r1, #1
bpm_textshow:
    mov r0, r7
    ldr r3, =BPM_T_VIS
    blx r3
    adr.w r1, bpm_data
    ldrb r0, [r1, #5]
    cmp r0, #0
    it ne
    movne r6, #0xff0000             @ tapped red
    ldrb r0, [r1, #4]
    cmp r0, #0
    it eq
    ldreq r6, =0x404040             @ unlit dark grey
    adr.w r5, bpm_dotshape
    adr.w r7, bpm_dot
bpm_dotplace:
    ldrb r0, [r5, #4]
    tst r0, r9
    beq bpm_dothide
    cmp r0, #1
    bne bpm_dotright
    adr.w r1, bpm_data
    ldrb r1, [r1, #20]              @ Font Size index 0..4
    adr.w r2, bpm_dot_lpos
    add.w r2, r2, r1, lsl #1
    ldrb r1, [r2, #0]               @ left_x for this font
    ldrb r2, [r2, #1]               @ dot_top for this font
    b bpm_dotxy
bpm_dotright:
    movs r1, #BPM_DOT_R_X
    movs r2, #BPM_DOT_R_TOP
bpm_dotxy:
    ldrb r3, [r5, #0]               @ dx inside 14x14 circle
    add r1, r3
    ldrb r3, [r5, #1]               @ dy below dot_top
    subs r2, r2, r3
    mov r0, r7
    ldr r3, =BPM_R_POS
    blx r3
    mov r0, r7
    ldrb r1, [r5, #2]
    ldrb r2, [r5, #3]
    ldr r3, =BPM_R_SIZE
    blx r3
    mov r0, r7
    mov r1, r6
    ldr r3, =BPM_R_COLOUR
    blx r3
    movs r1, #1
    b bpm_dotshow
bpm_dothide:
    movs r1, #0
bpm_dotshow:
    mov r0, r7
    ldr r3, =BPM_R_VIS
    blx r3
    adds r5, #6
    adds r7, #0x1c
    adr.w r0, bpm_dotnodes
    cmp r7, r0
    bne bpm_dotplace
    mov r0, r8
    ldr r3, =BPM_T_ERASE
    bl bpm_each
    mov r0, r8
    ldr r3, =BPM_R_ERASE
    bl bpm_doteach
    pop {r3-r9, pc}

bpm_after:                          @ after main view paint: draw BPM text and dot
    push {r4, lr}
    mov r4, r0
    ldr r3, =BPM_T_DRAW
    bl bpm_each
    mov r0, r4
    ldr r3, =BPM_R_DRAW
    bl bpm_doteach
    pop {r4, pc}

bpm_each:
    adr.w r1, bpm_widget
    movs r2, #1
    b bpm_foreach
bpm_doteach:
    adr.w r1, bpm_dot
    ldr r2, =(0x1c << 16) | BPM_DOTS
bpm_foreach:
    push {r4-r8, lr}
    mov r4, r0
    mov r5, r1
    uxth r6, r2
    lsrs r7, r2, #16
    mov r8, r3
    ldr r3, =BPM_WLOCK
    blx r3
bpm_next:
    mov r0, r4
    mov r1, r4
    mov r2, r5
    blx r8
    add r5, r7
    subs r6, #1
    bne bpm_next
    ldr r3, =BPM_WUNLOCK
    blx r3
    pop {r4-r8, pc}

bpm_setting_get:                    @ r0 ID, r1 max, r2 default -> r0 value
    push {r1, r2, r4, lr}
    sub sp, #16
    mov r1, sp
    ldr r3, =BPM_GET_VALUE
    blx r3
    ldr r1, [sp, #4]
    add sp, #16
    pop {r2, r3}
    cmp r0, #0
    blt 1f
    cmp r1, r2
    it ls
    movls r3, r1
1:  mov r0, r3
    pop {r4, pc}

bpm_get:                            @ r0 stock setting ID -> r0 raw value, -1 on error
    push {r4, lr}
    sub sp, #16
    mov r1, sp
    ldr r3, =BPM_GET_VALUE
    blx r3
    cmp r0, #0
    ldr r0, [sp, #4]
    it lt
    movlt r0, #-1
    add sp, #16
    pop {r4, pc}

bpm_format:                         @ r0 font -> bpm_text holds whole BPM (" X" if Extrnl) or "--"
    push {r4-r7, lr}
    mov r7, r0
    movs r0, #14                    @ Tempo Select: Global (2) vs Preset
    bl bpm_get
    cmp r0, #2
    ite eq
    moveq r0, #15
    movne r0, #16
    bl bpm_get
    adr.w r4, bpm_text
    movs r6, #0
    strb r6, [r4]
    adr.w r3, bpm_data
    str r6, [r3, #16]
    ubfx r2, r0, #23, #8
    subs r2, #127
    cmp r2, #9
    bhi bpm_none                    @ not 1..1023
    vmov s15, r0
    ldr r1, =0x476a6000             @ 60000.0f: beat period in ms
    vmov s14, r1
    vdiv.f32 s15, s14, s15
    vcvt.u32.f32 s15, s15
    vstr s15, [r3, #16]
    ubfx r1, r0, #0, #23
    orr r1, r1, #0x800000
    movs r3, #10
    mul r1, r1, r3
    rsb.w r2, r2, #23
    subs r3, r2, #1
    movs r0, #1
    lsls r0, r3
    add r1, r0
    lsrs r1, r2                     @ tenths, rounded
    adds r1, #5
    movs r3, #10
    udiv r1, r1, r3                 @ whole BPM < 1000
    movs r5, #100
    udiv r2, r1, r5
    mls r1, r2, r5, r1
    movs r5, #10
    udiv r3, r1, r5
    mls r1, r3, r5, r1
    cbz r2, bpm_tens
    adds r2, #'0'
    strb r2, [r4], #1
    b bpm_tens_digit
bpm_tens:
    cbz r3, bpm_ones
bpm_tens_digit:
    adds r3, #'0'
    strb r3, [r4], #1
bpm_ones:
    adds r1, #'0'
    strb r1, [r4], #1
    cbz r7, bpm_end                 @ digit-only fonts (0, 4) have no 'X'
    cmp r7, #4
    beq bpm_end
    ldr r3, =BPM_EXTRNL
    blx r3
    cbz r0, bpm_end
    movs r0, #' '
    strb r0, [r4], #1
    movs r0, #'X'
    strb r0, [r4], #1
bpm_end:
    movs r0, #0
    strb r0, [r4]
    pop {r4-r7, pc}
bpm_none:
    cmp r7, #0
    beq bpm_end
    cmp r7, #4
    beq bpm_end
    movs r0, #'-'
    strb r0, [r4], #1
    strb r0, [r4], #1
    b bpm_end

.ltorg
.balign 4
bpm_colours:                        @ White, Gray, Red, Orange, Yellow, Green, Cyan, Blue, Purple, Tempo (dynamic)
    .word 0xffffff, 0xb1b1b1, 0xff0000, 0xff7f00, 0xffff00, 0x00ff00, 0x00ffff, 0x0080ff, 0xb000ff, 0xff0000
tap_leds:                           @ Displays > Tap LED Color (0..9 Red..White), 0x00BBGGRR LED driver palette
    .word 0x0300ff, 0x002dff, 0x00afd0, 0x00ff84, 0x00ff06, 0x80ff00, 0xff3200, 0xff0032, 0x2800ff, 0xceff6b
tap_texts:                          @ matching screen RGB palette (0x00RRGGBB) for BPM Color = Tempo
    .word 0xff0000, 0xff5a18, 0xf5911e, 0xead82f, 0x43ff40, 0x3cceb5, 0x0097e4, 0xb049db, 0xf12f91, 0xb1b1b1
tap_rb_leds:                        @ 24 smooth Rainbow steps (0x00BBGGRR)
    .word 0x0300ff, 0x020bff, 0x0217ff, 0x0122ff, 0x002dff, 0x0062e0
    .word 0x0096c2, 0x00cba3, 0x00ff84, 0x00ff65, 0x00ff45, 0x00ff26
    .word 0x00ff06, 0x40cc05, 0x809903, 0xbf6502, 0xff3200, 0xff260d
    .word 0xff1919, 0xff0d26, 0xff0032, 0xc00065, 0x810099, 0x4200cc
tap_rb_texts:                       @ 24 smooth Rainbow steps (0x00RRGGBB)
    .word 0xff0000, 0xff1706, 0xff2d0c, 0xff4412, 0xff5a18, 0xfa7a1e
    .word 0xf59924, 0xefb929, 0xead82f, 0xc0e233, 0x97ec38, 0x6df53c
    .word 0x43ff40, 0x32e569, 0x22cb92, 0x11b1bb, 0x0097e4, 0x2c84e2
    .word 0x5870e0, 0x845ddd, 0xb049db, 0xc437a4, 0xd8256e, 0xeb1237
tap_state:                          @ +0 rainbow_idx, +1 random_idx, +4 lcg_seed, +8 live bpm_tap_rgb
    .word 0, 0x12345678, 0xff0000
bpm_fonts:                          @ XL (35 Bold), L (41 Lite), M (28 Bold), S (21 Reg), Off
    .byte 4, 5, 2, 1, 0
.balign 4
bpm_dot_lpos:                       @ per Font Size (0=XL, 1=L, 2=M, 3=S, 4=Off): (left_x, dot_top)
    .byte 68, 229                   @ XL  (35 Bold):  x=68..81, y_top=11..24 (center 17.5)
    .byte 64, 228                   @ L   (41 Lite):  x=64..77, y_top=12..25 (center 18.5)
    .byte 52, 232                   @ M   (28 Bold):  x=52..65, y_top=8..21  (center 14.5)
    .byte 42, 235                   @ S   (21 Reg):   x=42..55, y_top=5..18  (center 11.5)
    .byte  8, 229                   @ Off (no text):  x=8..21,  y_top=11..24 (center 17.5)
.balign 4
bpm_dotshape:                       @ dx, dy below dot_top, w, h, Dot Position bit (1=left, 2=right), 0
    .byte 4, 0,  6, 14, 1, 0        @ 14x14 Left dot
    .byte 2, 1, 10, 12, 1, 0
    .byte 1, 2, 12, 10, 1, 0
    .byte 0, 4, 14,  6, 1, 0
    .byte 4, 0,  6, 14, 2, 0        @ 14x14 Right dot
    .byte 2, 1, 10, 12, 2, 0
    .byte 1, 2, 12, 10, 2, 0
    .byte 0, 4, 14,  6, 2, 0
.balign 4
bpm_data:                           @ +0 painted, +4 dot lit, +5 tapped red, +6 Tap LED on, +7 shown, +8 ms, +12 last turn, +16 period ms, +20 font_idx
    .word 0, 0x01010000, 0, 0, 0, 1
bpm_rings:                          @ 8 footswitch ring states (XL slots 0..7)
    .space 8
bpm_text:
    .space 16
bpm_widget:
    .space 0x30
bpm_node:
    .space 0x28
bpm_dot:
    .space BPM_DOTS * 0x1c
bpm_dotnodes:
    .space BPM_DOTS * 0x28
.balign 4
