@ nam_ui_xl.s - HX Stomp XL 3.80.0: visual polish for NAM A2 Lite (HD2_DistNAMLite, preset ID 555, Xenomorph Fuzz donor).
@ Keeps preset ID 555 and parameter types intact for HX Edit compatibility while making the block look native red Amp:
@   - nam_slot / nam_slot_rebuild: signal flow slot icon uses Amp red (0x0c) instead of Distortion orange (0x02)
@   - nam_bcat_rec: Edit view / Controller Assign knob accent colour from browser category 0x0c (Amp, red 0xff0000)
@   - nam_ir_hdr:   Page 3 Model redraw (ir-title -> 0x28dc28d6) keeps Amp red icon (0x10) instead of pink IR (0x13)
@   - nam_format:   Model (slot 7, float 0..1000) formatted as integer "1".."128" or "Empty";
@                   High Cut (slot 10, float 0..1) formatted as "2.0kHz".."20.0kHz" (exact SHARC curve) or "Off"
@   - nam_slider_pos: Model slider bar normalised over 1..128 (0.0 on Empty) instead of 0..1000
@ Assembled by tools/m4asm.py; tools/patch_xl.py hooks the sites and updates Entry 3 metadata (category=amp, Model displayType=knob).
.syntax unified
.thumb

.equ NAM_PRESET_ID,  555            @ HD2_DistNAMLite (Xenomorph Fuzz Mono donor)
.equ NAM_BCAT_AMP,   0x0c           @ browser category 12 = Amp (red 0xff0000, icon 235/127)
.equ NAM_CAT_AMP,    0x10           @ block category 16 = Amp (red 0xff0000, icon 235/127)
.equ NAM_BCAT_FN,    0x28da0fc5     @ (bcat, out): copy browser category record (0x28e2ea20)
.equ NAM_CAT_FN,     0x28da0f99     @ (cat, out): copy block category record (0x28e2e5a8)
.equ NAM_FORMAT_FN,  0x28e04a61     @ (ctx, param, val_ptr, buf, [sp] len, [sp+4] is_e3) -> 0
.equ NAM_SLIDER_FN,  0x28e04341     @ (param, val_ptr, flag) -> float bits 0..1 in r0
.equ NAM_NAME_BOOST, 0x3b1          @ Entry 3 string index of 'Boost' (NAM Model, slot 7)
.equ NAM_NAME_PRES,  0x5b5          @ Entry 3 string index of 'Presence' (NAM High Cut, slot 10)
.equ NAM_F_ONE,      0x3f800000     @ 1.0f
.equ NAM_F_1000,     0x447a0000     @ 1000.0f

.balign 4
.thumb_func
.global nam_slot
nam_slot:                           @ at 0x28ddba8a, for ldrb.w r2, [sp, #0x10]: block info at sp+4, preset ID at +1
    ldrb.w r2, [sp, #0x10]
    ldr.w r12, [sp, #5]
    subw r12, r12, #NAM_PRESET_ID
    cmp r12, #0
    it eq
    moveq r2, #NAM_BCAT_AMP
    bx lr

.thumb_func
.global nam_slot_rebuild
nam_slot_rebuild:                   @ at 0x28ddb646, for ldrb.w r3, [sp, #0x40]: whole signal-flow build (info at sp+0x34)
    ldrb.w r3, [sp, #0x40]
    ldr.w r12, [sp, #0x35]
    subw r12, r12, #NAM_PRESET_ID
    cmp r12, #0
    it eq
    moveq r3, #NAM_BCAT_AMP
    bx lr

.thumb_func
.global nam_bcat_rec
nam_bcat_rec:                       @ at 0x28dc2862 / 0x28dcdc26 (bl 0x28da0fc4): r0 bcat, r1 out, r3 block info
    ldr.w r2, [r3, #1]
    movw r12, #NAM_PRESET_ID
    cmp r2, r12
    it eq
    moveq r0, #NAM_BCAT_AMP
    ldr r12, =NAM_BCAT_FN
    bx r12

.thumb_func
.global nam_ir_hdr
nam_ir_hdr:                         @ at 0x28dc28da (bl 0x28da0f98): r0 0x13 (IR), r1 out, r5 block info
    ldr.w r2, [r5, #1]
    movw r3, #NAM_PRESET_ID
    cmp r2, r3
    it eq
    moveq r0, #NAM_CAT_AMP
    ldr r12, =NAM_CAT_FN
    bx r12

.thumb_func
.global nam_slider_pos
nam_slider_pos:                     @ at callers of 0x28e04340: (r0 param, r1 val_ptr, r2 flag) -> float 0..1 in r0
    cbz r2, nam_sl_stock
    cbz r0, nam_sl_stock
    cbz r1, nam_sl_stock
    ldrb r3, [r1]
    cmp r3, #3                      @ float value
    bne nam_sl_stock
    ldr r3, [r0, #0x0c]             @ param type == 3 (float)
    cmp r3, #3
    bne nam_sl_stock
    ldr r3, [r0, #0x10]             @ slot == 7 (Model)
    cmp r3, #7
    bne nam_sl_stock
    ldr r3, [r0, #0x14]             @ min == 0.0f
    cbnz r3, nam_sl_stock
    ldr r3, [r0, #0x18]             @ max == 1000.0f
    ldr r12, =NAM_F_1000
    cmp r3, r12
    bne nam_sl_stock
    ldr r3, [r0, #0x1c]             @ default == 1.0f
    ldr r12, =NAM_F_ONE
    cmp r3, r12
    bne nam_sl_stock
    ldr r3, [r0, #0x08]             @ name == 'Boost'
    movw r12, #NAM_NAME_BOOST
    cmp r3, r12
    bne nam_sl_stock
    push {lr}
    ldr r0, [r1, #4]
    bl nam_ftrunc                   @ r0 = floor(val) clamped to 0..256
    subs r0, #1
    cmp r0, #127
    bhi 1f                          @ < 1 or > 128 ("Empty") -> 0.0f
    vmov s14, r0
    vcvt.f32.u32 s14, s14
    vldr s15, nam_f127
    vdiv.f32 s15, s14, s15
    vmov r0, s15
    pop {pc}
1:  movs r0, #0
    pop {pc}
nam_sl_stock:
    ldr r12, =NAM_SLIDER_FN
    bx r12

.thumb_func
.global nam_format
nam_format:                         @ at callers of 0x28e04a60: (ctx, param, val_ptr, buf, [sp] len, [sp+4] is_e3) -> 0
    ldrb.w r12, [sp, #4]
    cmp r12, #0
    beq nam_fmt_stock
    cbz r1, nam_fmt_stock
    cbz r2, nam_fmt_stock
    cbz r3, nam_fmt_stock
    ldr r12, [r1, #0x0c]            @ type == 3 (float)
    cmp r12, #3
    bne nam_fmt_stock
    ldr r12, [r1, #0x14]            @ min == 0.0f
    cmp r12, #0
    bne nam_fmt_stock
    ldrb r12, [r2]                  @ val_ptr->type == 3 (float)
    cmp r12, #3
    bne nam_fmt_stock
    push {r4, r5, r6, r7, lr}
    ldr r4, [sp, #20]               @ buf_len (was [sp] before 5 pushes)
    cbz r4, nam_fmt_fb
    ldr r5, [r1, #0x1c]             @ default == 1.0f
    ldr r6, =NAM_F_ONE
    cmp r5, r6
    bne nam_fmt_fb
    ldr r5, [r1, #0x10]             @ slot
    cmp r5, #7
    beq nam_fmt_model
    cmp r5, #10
    beq nam_fmt_hicut
nam_fmt_fb:
    pop {r4, r5, r6, r7, lr}
nam_fmt_stock:
    ldr r12, =NAM_FORMAT_FN
    bx r12

nam_fmt_model:
    ldr r5, [r1, #0x18]             @ max == 1000.0f
    ldr r6, =NAM_F_1000
    cmp r5, r6
    bne nam_fmt_fb
    ldr r5, [r1, #0x08]             @ name == 'Boost'
    movw r6, #NAM_NAME_BOOST
    cmp r5, r6
    bne nam_fmt_fb
    mov r5, r3                      @ buf
    ldr r0, [r2, #4]                @ float bits
    bl nam_ftrunc                   @ r0 = 0..256
    cmp r0, #1
    blo nam_fmt_empty
    cmp r0, #128
    bhi nam_fmt_empty
    @ write decimal integer 1..128 into r5 (max r4 bytes incl NUL)
    sub sp, #12
    mov r6, sp
    movs r7, #10
    cmp r0, #100
    blo 1f
    movs r1, #'1'
    strb r1, [r6], #1
    subs r0, #100
    b 2f                            @ always emit tens digit when >= 100
1:  cmp r0, #10
    blo 3f
2:  udiv r1, r0, r7
    mls r0, r1, r7, r0
    adds r1, #'0'
    strb r1, [r6], #1
3:  adds r0, #'0'
    strb r0, [r6], #1
    movs r0, #0
    strb r0, [r6]
    mov r0, r5
    mov r1, sp
    mov r2, r4
    bl nam_strcpy_n
    add sp, #12
    movs r0, #0
    pop {r4, r5, r6, r7, pc}

nam_fmt_empty:
    mov r0, r5
    adr.w r1, nam_str_empty
    mov r2, r4
    bl nam_strcpy_n
    movs r0, #0
    pop {r4, r5, r6, r7, pc}

nam_fmt_hicut:
    ldr r5, [r1, #0x18]             @ max == 1.0f (r6 already holds NAM_F_ONE)
    cmp r5, r6
    bne nam_fmt_fb
    ldr r5, [r1, #0x08]             @ name == 'Presence'
    movw r6, #NAM_NAME_PRES
    cmp r5, r6
    bne nam_fmt_fb
    mov r5, r3                      @ buf
    ldr r0, [r2, #4]                @ float bits
    bl nam_fstep100                 @ r0 = round(val * 100), clamped 0..100
    cmp r0, #100
    bhs nam_fmt_off
    adr.w r1, nam_hicut_tab
    ldrh.w r0, [r1, r0, lsl #1]     @ tenths of kHz: 20..200
    sub sp, #12
    mov r6, sp
    movs r7, #10
    udiv r1, r0, r7                 @ whole kHz: 2..20
    mls r2, r1, r7, r0              @ tenths: 0..9
    cmp r1, #10
    blo 1f
    udiv r0, r1, r7
    mls r1, r0, r7, r1
    adds r0, #'0'
    strb r0, [r6], #1
1:  adds r1, #'0'
    strb r1, [r6], #1
    movs r0, #'.'
    strb r0, [r6], #1
    adds r2, #'0'
    strb r2, [r6], #1
    movs r0, #'k'
    strb r0, [r6], #1
    movs r0, #'H'
    strb r0, [r6], #1
    movs r0, #'z'
    strb r0, [r6], #1
    movs r0, #0
    strb r0, [r6]
    mov r0, r5
    mov r1, sp
    mov r2, r4
    bl nam_strcpy_n
    add sp, #12
    movs r0, #0
    pop {r4, r5, r6, r7, pc}

nam_fmt_off:
    mov r0, r5
    adr.w r1, nam_str_off
    mov r2, r4
    bl nam_strcpy_n
    movs r0, #0
    pop {r4, r5, r6, r7, pc}

@ Pure-integer IEEE-754 float -> truncated int clamped to 0..256 (negative or <1 -> 0; >=256 or NaN -> 256)
nam_ftrunc:                         @ r0 = float bits -> r0 = 0..256; clobbers r1, r2
    tst r0, #0x80000000
    bne 1f
    ubfx r1, r0, #23, #8            @ exponent
    cmp r1, #127
    blo 1f
    cmp r1, #135
    bhs 2f
    ubfx r0, r0, #0, #23
    orr r0, r0, #0x800000
    rsb.w r2, r1, #150              @ 16..23
    lsr.w r0, r0, r2
    bx lr
1:  movs r0, #0
    bx lr
2:  movs r0, #256
    bx lr

@ Pure-integer IEEE-754 float in [0..1] -> round(val * 100) clamped to 0..100
nam_fstep100:                       @ r0 = float bits -> r0 = 0..100; clobbers r1, r2, r3
    tst r0, #0x80000000
    bne 1f
    ubfx r1, r0, #23, #8            @ exponent
    cmp r1, #127
    bhs 2f                          @ >= 1.0 (or NaN/Inf) -> 100
    cmp r1, #119                    @ < 2^-8 = 0.0039 -> val*100 < 0.39 -> rounds to 0
    blo 1f
    ubfx r0, r0, #0, #23
    orr r0, r0, #0x800000
    movs r2, #100
    mul r0, r0, r2                  @ < 2^31
    rsb.w r2, r1, #150              @ shift in 24..31
    subs r3, r2, #1                 @ 23..30
    movs r1, #1
    lsl.w r1, r1, r3                @ rounding half = 1 << (shift - 1)
    add r0, r1                      @ < 2^32 (no overflow)
    lsr.w r0, r0, r2
    cmp r0, #100
    it hi
    movhi r0, #100
    bx lr
1:  movs r0, #0
    bx lr
2:  movs r0, #100
    bx lr

@ Copy NUL-terminated string r1 to r0 with capacity r2 (> 0), always NUL-terminating
nam_strcpy_n:                       @ (dst r0, src r1, cap r2); clobbers r0..r3
    subs r2, #1
    beq 2f
1:  ldrb r3, [r1], #1
    strb r3, [r0], #1
    cbz r3, 3f
    subs r2, #1
    bne 1b
2:  movs r3, #0
    strb r3, [r0]
3:  bx lr

.ltorg
.balign 4
nam_f127:
    .word 0x42fe0000                @ 127.0f
nam_str_empty:
    .asciz "Empty"
nam_str_off:
    .asciz "Off"
.balign 2
nam_hicut_tab:                      @ exact SHARC HICUT log curve: round(10 * 2.0 * 10^(step/99)) for step 0..99
    .hword 20, 20, 21, 21, 22, 22, 23, 24, 24, 25
    .hword 25, 26, 26, 27, 28, 28, 29, 30, 30, 31
    .hword 32, 33, 33, 34, 35, 36, 37, 37, 38, 39
    .hword 40, 41, 42, 43, 44, 45, 46, 47, 48, 50
    .hword 51, 52, 53, 54, 56, 57, 58, 60, 61, 63
    .hword 64, 65, 67, 69, 70, 72, 74, 75, 77, 79
    .hword 81, 83, 85, 87, 89, 91, 93, 95, 97, 100
    .hword 102, 104, 107, 109, 112, 114, 117, 120, 123, 126
    .hword 129, 132, 135, 138, 141, 144, 148, 151, 155, 158
    .hword 162, 166, 170, 174, 178, 182, 187, 191, 195, 200
.balign 4
