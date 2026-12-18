@ dsp_meter_xl.s - HX Stomp XL 3.80.0: HXtra's DSP Usage Display (wisemandenny, GPL-3.0; XL port from stomp-dxl).
@ Assembled standalone by tools/m4asm.py; tools/patch_xl.py points the Edit top half and browser paint literals at
@ dm_edit_paint / dm_browser_paint, moves the browser names to x 60, and hooks dm_name_fit at 0x28dc50d6.
.syntax unified
.thumb

.equ DM_EDIT_PAINT, 0x28dc5939
.equ DM_BROWSER_PAINT, 0x28dc7f11

.balign 4
.thumb_func
.global dm_edit_paint
dm_edit_paint:                      @ (framebuffer, view): the stock paint, then the meter
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    ldr r3, =DM_EDIT_PAINT
    blx r3
    mov r6, r0
    mov r0, r4
    mov r1, r5
    bl dm_dsp_paint
    mov r0, r6
    pop {r4, r5, r6, pc}

.thumb_func
.global dm_browser_paint
dm_browser_paint:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    ldr r3, =DM_BROWSER_PAINT
    blx r3
    mov r6, r0
    mov r0, r4
    mov r1, r5
    bl dm_dsp_browser
    mov r0, r6
    pop {r4, r5, r6, pc}
.ltorg

@ Per-block DSP usage meter: each block in the Edit view's signal-flow row shows its share of the DSP in per cent,
@ in black, and the top right corner shows their sum against what blocks may use (90% less the firmware's fixed 15%),
@ as used/75. Global Settings > DSP Usage Display controls Total, Edit Blocks and Model Browser (virtual IDs 0xe4/0xe3/0xe5).
.equ dm_METER_NO_BLOCKS, 1             @ read_settings' r0: Edit Blocks Off
.equ dm_METER_NO_BROWSER, 2            @ Model Browser Off
.equ dm_TOTAL_SMALL, 0                 @ DSP > Total
.equ dm_TOTAL_LARGE, 1
.equ dm_TOTAL_OFF, 2
.equ dm_SMALL_SCALE, 2
.equ dm_SMALL_TOP, 232                 @ the 3x5 digits' top
.equ dm_SMALL_GLYPHS, 6                @ the most a total takes: 999/75
.equ dm_SMALL_WIDTH, dm_SMALL_GLYPHS * 4 * dm_SMALL_SCALE - dm_SMALL_SCALE
.equ dm_BUDGET, 75                     @ per cent of the DSP blocks may use: preset limit 9000 less fixed 1500
.equ dm_TOTAL_RIGHT, 316
.equ dm_TOTAL_TOP, 228
.equ dm_TOTAL_FONT, 1                  @ hx21_regularFont
.thumb_func
dm_dsp_paint:                          @ r0 the framebuffer, r1 the Edit view's top half, after its stock paint
    push {r4-r7, lr}
    sub sp, #44                     @ 0 the eight slots' DSP costs (-1 for none), 32 the blocks' sum (-1 for none),
                                    @ 36 which numbers are off, 40 DSP > Total
    mov r4, r0
    mov r5, r1
    movs r6, #0
    mvn r0, #0
dm_none:
    str.w r0, [sp, r6, lsl #2]
    adds r6, #1
    cmp r6, #9
    bne dm_none
    ldr r7, =0x2844c5e8             @ the DSP model: block records of 0x54 bytes
    ldr r7, [r7]
    cmp r7, #0
    beq dm_costed
    movs r0, #0
    ldr r3, =0x28e0db89             @ its lock; never held with the widget lock
    blx r3
    movs r6, #0
dm_cost:
    ldr r1, =0x2812d3cc             @ the slot model: the second row's categories at +0x3f
    adds r1, r1, r6
    ldrb r1, [r1, #0x3f]
    mov r0, r6
    cbz r1, dm_first_row
    adds r0, #8
dm_first_row:
    bl dm_cost_of
    str.w r0, [sp, r6, lsl #2]
    adds r6, #1
    cmp r6, #8
    bne dm_cost
    bl dm_sum_blocks
    str r0, [sp, #32]
    movs r0, #0
    ldr r3, =0x28e0dba1
    blx r3
dm_costed:
    bl dm_read_settings                @ outside both locks
    str r0, [sp, #36]
    str r1, [sp, #40]
    ldr r3, =0x28e2ad41             @ the widget lock
    blx r3
    ldr r0, [sp, #36]
    tst r0, #dm_METER_NO_BLOCKS
    bne dm_slots_done
    addw r5, r5, #0x4a4
    movs r6, #0
dm_slot:
    ldrb r0, [r5, #0x1d]
    cbz r0, dm_next
    ldr r0, [r5]
    cmp r0, #0x67
    beq dm_next                        @ image 0x67 is empty slot cursor
    ldr.w r1, [sp, r6, lsl #2]
    cmp r1, #0
    blt dm_next
    adds r1, #50
    movs r2, #100
    udiv r1, r1, r2
    mov r0, r5
    bl dm_number
dm_next:
    adds r5, #0x24
    adds r6, #1
    cmp r6, #8
    bne dm_slot
dm_slots_done:
    ldr r0, [sp, #32]
    ldr r1, [sp, #40]
    bl dm_total
    ldr r3, =0x28e2adf1
    blx r3
    movs r0, #0
    add sp, #44
    pop {r4-r7, pc}

.equ dm_MODELS, 2
.equ dm_ROWS, 5
.equ dm_PITCH, 40
.equ dm_NAMES_X, 60                    @ browser names moved from stock 44 to 60 for cost labels
.equ dm_LABEL_TOP, 187
.equ dm_LABEL_SCALE, 2
.thumb_func
dm_dsp_browser:                        @ r0 the framebuffer, r1 the model browser, after its stock paint
    push {r4-r8, lr}
    sub sp, #24
    mov r4, r0
    mov r5, r1
    bl dm_blocks_total
    str r0, [sp, #8]
    bl dm_read_settings
    str r1, [sp, #12]
    str r0, [sp, #16]
    ldrb r2, [r5, #0x40]
    cmp r2, #dm_MODELS
    bne dm_not_models
    tst r0, #dm_METER_NO_BROWSER
    beq dm_models
dm_not_models:
    ldr r3, =0x28e2ad41
    blx r3
    adr.w r3, dm_drawn
    ldr r2, [r3]
    cmp r2, #0
    beq dm_browser_total
    movs r2, #0
    str r2, [r3]
    movs r8, #0
dm_wipe_all:
    mov r0, r8
    bl dm_edge
    mov r1, r0
    mov r0, r8
    bl dm_wipe
    add r8, r8, #1
    cmp r8, #dm_ROWS
    bne dm_wipe_all
    b dm_browser_total
dm_models:
    adr.w r3, dm_drawn
    movs r2, #1
    str r2, [r3]
    mov r0, sp
    ldr r3, =0x28df62bd
    blx r3
    ldrb r0, [sp]
    add r6, r5, r0
    ldrb.w r0, [r6, #0x56e]
    ldrb.w r1, [r6, #0x570]
    ldr r3, =0x28e151f5
    blx r3
    mov r7, r0
    ldr r3, =0x28e2ad41
    blx r3
    movs r8, #0
dm_item:
    mov r0, r8
    bl dm_edge
    mov r1, r0
    mov r0, r8
    bl dm_wipe
    movs r0, #0x24
    mla r0, r8, r0, r5
    addw r0, r0, #0x22c
    ldrb r1, [r0, #0x1d]
    cbz r1, dm_next_item
    ldrb.w r2, [r5, #0x569]
    add r2, r8
    cmp r2, r7
    bge dm_next_item
    ldrb.w r0, [r6, #0x56e]
    ldrb.w r1, [r6, #0x570]
    add r3, sp, #4
    ldr r12, =0x28e07325
    blx r12
    cmp r0, #0
    blt dm_next_item
    ldr r0, [sp, #4]
    add r1, sp, #4
    ldr r3, =0x28e07e71
    blx r3
    cmp r0, #0
    blt dm_next_item
    mov r0, r8
    bl dm_edge
    mov r2, r0
    ldr r1, [sp, #4]
    adds r1, #50
    movs r3, #100
    udiv r1, r1, r3
    mov r0, r8
    bl dm_label
dm_next_item:
    add r8, r8, #1
    cmp r8, #dm_ROWS
    bne dm_item
dm_browser_total:
    ldr r0, [sp, #8]
    ldr r1, [sp, #12]
    bl dm_total
    ldr r3, =0x28e2adf1
    blx r3
    movs r0, #0
    add sp, #24
    pop {r4-r8, pc}

dm_edge:
    movs r1, #0x24
    mla r0, r0, r1, r5
    addw r0, r0, #0x22c
    ldrb r1, [r0, #0x1c]
    movs r2, #3
    udiv r3, r1, r2
    mls r1, r3, r2, r1
    ldr r2, [r0, #0x14]
    ldr r0, [r0, #0xc]
    add r0, r2
    mul r1, r1, r2
    sub.w r0, r0, r1, asr #1
    cmp r0, #(dm_NAMES_X - 1)
    it gt
    movgt r0, #(dm_NAMES_X - 1)
    cmp r0, #0
    it lt
    movlt r0, #0
    bx lr

dm_wipe:
    push {lr}
    sub sp, #12
    movs r2, #dm_PITCH
    mul r2, r2, r0
    rsb r2, r2, #(dm_LABEL_TOP - 5 * dm_LABEL_SCALE - 2)
    rsb r3, r1, #dm_NAMES_X
    movs r0, #(5 * dm_LABEL_SCALE + 4)
    str r0, [sp]
    movs r0, #0
    str r0, [sp, #4]
    str r0, [sp, #8]
    mov r0, r4
    ldr.w r12, =0x100017e9
    blx r12
    add sp, #12
    pop {pc}

dm_label:
    push {r5, r6, lr}
    sub sp, #12
    mov r5, r0
    add r6, r2, #dm_NAMES_X
    mov r0, r1
    mov r1, sp
    bl dm_digits
    mov r1, sp
    subs r1, r0, r1
    adr.w r12, dm_style
    movs r2, #dm_LABEL_SCALE
    str r2, [r12]
    mvn r2, #0xff000000
    str r2, [r12, #4]
    lsls r2, r1, #3
    subs r2, #dm_LABEL_SCALE
    subs r2, r6, r2
    asrs r2, r2, #1
    movs r3, #dm_PITCH
    mul r3, r3, r5
    rsb r3, r3, #dm_LABEL_TOP
    mov r0, sp
    bl dm_put
    add sp, #12
    pop {r5, r6, pc}

.equ dm_SET_GET, 0x28e25c71            @ GET_VALUE (ID, out): r0 < 0 for an ID with no value, else value at out + 4
.equ dm_SET_BLOCKS, 0xe3               @ 0 On, 1 Off
.equ dm_SET_TOTAL, 0xe4                @ 0 On (Small), 1 Off
.equ dm_SET_BROWSER, 0xe5              @ 0 On, 1 Off
dm_read_settings:                      @ -> r0 which numbers are off (dm_METER_NO_*), r1 DSP > Total
    push {r3-r5, lr}
    movs r0, #dm_SET_TOTAL
    movs r1, #1
    movs r2, #0
    bl dm_setting_get
    cmp r0, #0
    ite eq
    moveq r4, #dm_TOTAL_SMALL
    movne r4, #dm_TOTAL_OFF
    movs r0, #dm_SET_BLOCKS
    movs r1, #1
    movs r2, #0
    bl dm_setting_get
    mov r5, r0
    movs r0, #dm_SET_BROWSER
    movs r1, #1
    movs r2, #0
    bl dm_setting_get
    orr r0, r5, r0, lsl #1
    mov r1, r4
    pop {r3-r5, pc}

.equ dm_NAME_FIT, 0x28d99535
.equ dm_NAME_ROOM, (69 + 250) - (dm_TOTAL_RIGHT - dm_SMALL_WIDTH - 4)
.thumb_func
.global dm_name_fit
dm_name_fit:                           @ at 0x28dc50d6: leaves room for DSP Total when On
    push {r0-r4, lr}
    movs r0, #dm_SET_TOTAL
    movs r1, #1
    movs r2, #0
    bl dm_setting_get
    mov r12, r0
    pop {r0-r4, lr}
    cmp.w r12, #0
    bne 1f
    subs r3, #dm_NAME_ROOM
1:  ldr r12, =dm_NAME_FIT
    bx r12

dm_setting_get:                        @ r0 ID, r1 max, r2 default -> r0 value (default when unset or above max)
    push {r1, r2, r4, lr}
    sub sp, #16
    mov r1, sp
    ldr r3, =dm_SET_GET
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

dm_total:
    push {r3-r7, lr}
    mov r6, r0
    mov r5, r1
    adr.w r7, dm_total_widget
    adr.w r0, dm_total_made
    ldrb r1, [r0]
    cbnz r1, dm_made
    movs r1, #1
    strb r1, [r0]
    mov r0, r7
    adr.w r1, dm_total_node
    ldr r3, =0x28e2b009
    blx r3
    mov r0, r7
    movw r1, #dm_TOTAL_RIGHT
    movs r2, #dm_TOTAL_TOP
    ldr r3, =0x28e2af01
    blx r3
    mov r0, r7
    movs r1, #8
    ldr r3, =0x28e2ade9
    blx r3
    mov r0, r7
    movs r1, #dm_TOTAL_FONT
    ldr r3, =0x28e2ae41
    blx r3
    mov r0, r7
    mvn r1, #0xff000000
    ldr r3, =0x28e2ae79
    blx r3
dm_made:
    adr.w r0, dm_small_drawn
    ldr r1, [r0]
    cbz r1, dm_small_clean
    movs r1, #0
    str r1, [r0]
    cmp r5, #dm_TOTAL_OFF
    beq dm_small_clean
    bl dm_small_wipe
dm_small_clean:
    adr.w r0, dm_large_shown
    cmp r5, #dm_TOTAL_LARGE
    beq dm_large
    ldr r1, [r0]
    cbz r1, dm_small
    movs r1, #0
    str r1, [r0]
    bl dm_widget_show
    b dm_small
dm_large:
    movs r1, #1
    str r1, [r0]
    movs r1, #0
    cmp r6, #0
    blt dm_large_show
    adr.w r1, dm_total_text
    bl dm_used_of_budget
    movs r2, #0
    strb r2, [r0]
    mov r0, r7
    adr.w r1, dm_total_text
    movs r2, #8
    ldr r3, =0x28e2adc9
    blx r3
    movs r1, #1
dm_large_show:
    bl dm_widget_show
    b dm_total_out
dm_small:
    cmp r5, #dm_TOTAL_SMALL
    bne dm_total_out
    cmp r6, #0
    blt dm_total_out
    adr.w r1, dm_total_text
    bl dm_used_of_budget
    adr.w r1, dm_total_text
    subs r5, r0, r1
    adr.w r12, dm_style
    movs r2, #dm_SMALL_SCALE
    str r2, [r12]
    mvn r2, #0xff000000
    str r2, [r12, #4]
    lsls r2, r5, #3
    subs r2, #dm_SMALL_SCALE
    rsb r2, r2, #dm_TOTAL_RIGHT
    movs r3, #dm_SMALL_TOP
    mov r0, r1
    mov r1, r5
    bl dm_put
    adr.w r0, dm_small_drawn
    movs r1, #1
    str r1, [r0]
dm_total_out:
    pop {r3-r7, pc}

dm_widget_show:
    push {lr}
    mov r0, r7
    ldr r3, =0x28e2ae89
    blx r3
    mov r0, r4
    mov r1, r4
    mov r2, r7
    ldr r3, =0x28e2aef1
    blx r3
    mov r0, r4
    mov r1, r4
    mov r2, r7
    ldr r3, =0x28e2ae39
    blx r3
    pop {pc}

dm_used_of_budget:
    push {lr}
    mov r0, r6
    bl dm_digits
    movs r2, #'/'
    strb r2, [r0], #1
    mov r1, r0
    movs r0, #dm_BUDGET
    bl dm_digits
    pop {pc}

dm_small_wipe:
    push {lr}
    sub sp, #12
    movs r0, #(5 * dm_SMALL_SCALE)
    str r0, [sp]
    movs r0, #0
    str r0, [sp, #4]
    str r0, [sp, #8]
    mov r0, r4
    movw r1, #(dm_TOTAL_RIGHT - dm_SMALL_WIDTH)
    movs r2, #(dm_SMALL_TOP - 5 * dm_SMALL_SCALE)
    movs r3, #dm_SMALL_WIDTH
    ldr.w r12, =0x100017e9
    blx r12
    add sp, #12
    pop {pc}

dm_blocks_total:
    push {r3, r4, r7, lr}
    ldr r7, =0x2844c5e8
    ldr r7, [r7]
    mvn r4, #0
    cbz r7, dm_blocks_none
    movs r0, #0
    ldr r3, =0x28e0db89
    blx r3
    bl dm_sum_blocks
    mov r4, r0
    movs r0, #0
    ldr r3, =0x28e0dba1
    blx r3
dm_blocks_none:
    mov r0, r4
    pop {r3, r4, r7, pc}

dm_sum_blocks:
    push {r4-r6, lr}
    movs r4, #0
    movs r6, #0
dm_sum:
    mov r0, r6
    bl dm_cost_of
    cmp r0, #0
    blt dm_summed
    adds r0, #50
    movs r2, #100
    udiv r0, r0, r2
    add r4, r0
dm_summed:
    adds r6, #1
    cmp r6, #16
    bne dm_sum
    mov r0, r4
    pop {r4-r6, pc}

dm_cost_of:
    movs r2, #0x54
    mla r0, r0, r2, r7
    ldr r0, [r0, #0x14]
    cmp r0, #0x4b
    bhi dm_no_cost
    add.w r1, r7, #0x4400
    ldr r1, [r1]
    add.w r1, r1, r0, lsl #2
    ldr r1, [r1, #0x24]
    cbz r1, dm_no_cost
    ldrb r2, [r1, #5]
    cmp r2, #1
    bne dm_no_cost
    ldr r0, [r1, #0x44]
    bx lr
dm_no_cost:
    mvn r0, #0
    bx lr

dm_number:
    push {r5-r11, lr}
    sub sp, #16
    mov r5, r0
    mov r0, r1
    mov r1, sp
    bl dm_digits
    mov r1, sp
    subs r7, r0, r1
    ldr r9, [r5, #0x14]
    ldr r10, [r5, #0x18]
    cmp r10, r9
    ite hi
    movhi r0, r9
    movls r0, r10
    str r0, [sp, #8]
    movs r11, #2
dm_fit:
    lsls r0, r7, #2
    mul r0, r0, r11
    sub r0, r0, r11
    adds r1, r0, #2
    cmp r1, r9
    bgt dm_smaller
    add r1, r11, r11, lsl #2
    adds r1, #2
    ldr r2, [sp, #8]
    cmp r1, r2
    ble dm_fits
dm_smaller:
    subs r11, #1
    bne dm_fit
    b dm_number_out
dm_fits:
    adr.w r12, dm_style
    str r11, [r12]
    movs r1, #0
    str r1, [r12, #4]
    mov r6, r0
    ldrb r3, [r5, #0x1c]
    movs r2, #3
    udiv r1, r3, r2
    mls r0, r1, r2, r3
    mul r0, r0, r9
    mul r1, r1, r10
    ldr r2, [r5, #0xc]
    sub.w r2, r2, r0, asr #1
    add.w r2, r2, r9, asr #1
    sub.w r9, r2, r6, asr #1
    ldr r2, [r5, #0x10]
    sub.w r2, r2, r1, asr #1
    add r2, r2, r10
    ldr r3, [sp, #8]
    sub.w r2, r2, r3, asr #1
    add r3, r11, r11, lsl #2
    adds r3, #1
    add.w r3, r2, r3, lsr #1
    mov r2, r9
    mov r1, r7
    mov r0, sp
    bl dm_put
dm_number_out:
    add sp, #16
    pop {r5-r11, pc}

dm_digits:
    push {r4, lr}
    movw r2, #999
    cmp r0, r2
    it hi
    movhi r0, r2
    movs r3, #1
    cmp r0, #10
    it hs
    movhs r3, #2
    cmp r0, #100
    it hs
    movhs r3, #3
    adds r1, r1, r3
    mov r4, r1
    movs r2, #10
dm_digit:
    udiv r12, r0, r2
    mls r3, r12, r2, r0
    adds r3, #'0'
    strb r3, [r1, #-1]!
    movs r0, r12
    bne dm_digit
    mov r0, r4
    pop {r4, pc}

dm_put:
    push {r5-r11, lr}
    sub sp, #16
    adr.w r12, dm_style
    ldr r5, [r12]
    str r5, [sp]
    ldr r5, [r12, #4]
    str r5, [sp, #4]
    movs r5, #0
    str r5, [sp, #8]
    str r3, [sp, #12]
    mov r8, r0
    mov r7, r1
    mov r5, r2
    cmp r7, #0
    beq dm_put_out
dm_glyph:
    ldrb r0, [r8], #1
    cmp r0, #'/'
    it eq
    moveq r0, #('0' + 10)
    subs r0, #'0'
    adr.w r1, dm_font
    ldrh.w r9, [r1, r0, lsl #1]
    ldr r6, [sp, #12]
    ldr r3, [sp]
    subs r6, r6, r3
    movs r10, #5
dm_row:
    movs r11, #0
dm_col:
    tst r9, #0x4000
    beq dm_off
    ldr r3, [sp]
    mla r1, r11, r3, r5
    mov r2, r6
    mov r0, r4
    ldr.w r12, =0x100017e9
    blx r12
dm_off:
    lsl.w r9, r9, #1
    adds r11, #1
    cmp r11, #3
    bne dm_col
    ldr r3, [sp]
    subs r6, r6, r3
    subs r10, #1
    bne dm_row
    ldr r3, [sp]
    add.w r5, r5, r3, lsl #2
    subs r7, #1
    bne dm_glyph
dm_put_out:
    add sp, #16
    pop {r5-r11, pc}

.ltorg
.balign 4
dm_style:
    .word 2, 0
dm_drawn:
    .word 0
dm_small_drawn:
    .word 0
dm_large_shown:
    .word 0
dm_font:                               @ 3x5 glyphs, bit 14 top-left pixel, rows of 3 bits: 0..9, then /
    .hword 0b111101101101111, 0b010110010010111, 0b111001111100111, 0b111001111001111, 0b101101111001001
    .hword 0b111100111001111, 0b111100111101111, 0b111001001001001, 0b111101111101111, 0b111101111001111
    .hword 0b001001010100100
.balign 4
dm_total_widget:
    .space 0x30
dm_total_node:
    .space 0x28
dm_total_text:
    .space 8
dm_total_made:
    .byte 0
.balign 4
