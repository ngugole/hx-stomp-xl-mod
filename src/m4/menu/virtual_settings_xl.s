@ virtual_settings_xl.s - HXtra's src/m4/virtual_settings.s (wisemandenny, GPL-3.0) with the HX Stomp XL 3.80.0 addresses (from stomp-dxl).
@ Serves virtual Global Settings IDs (0xcc..0xf9) stored as bit fields inside dead float containers (105..116).
.syntax unified
.thumb
.include "virtual.inc"
.equ RECORDS, 0x28461654            @ main-store records of 40 bytes: type +8, value +0xc
.equ RECORD, 40
.equ STORE_LOCK, 0x28461640         @ the settings store's mutex
.equ DIRTY, 0x2846164d              @ the main store's unsaved flag
.equ MUTEX_LOCK, 0x28e2ae81
.equ MUTEX_UNLOCK, 0x28e2aef9
.equ MEMCPY, 0x28e2af79             @ (dst, src, n)
.equ SETTINGS_CTX, 0x28e0690d       @ () -> what the stock step takes first
.equ STEP_MATH, 0x28e047c9          @ (ctx, limits, cur, delta, out, class, how)
.equ CHANGED, 0x28dd45e1            @ (view, ID): repaints the slot showing that ID
.equ CLASS_ABOVE, 0x28e26681        @ the class function past its `cmp r0,#0xcb; bls`, for IDs above 0xcb
.equ CLASS_BELOW, 0x28e2668d        @ its bls target
.equ TURN_STUB, 0x28dd4a47          @ the stock turn's generic case
.equ TURN_EXIT, 0x28dd4a3f
.equ CLICK_STUB, 0x28dd492b         @ the stock click's generic case
.equ CLICK_DONE, 0x28dd495b         @ after its reset to default: repaints the page
.equ INT, 2
.equ ENTRY, 8                       @ a table entry: ID (2 bytes), container, first bit, bits, max, default, label index

.thumb_func
virt_get:                           @ GET_VALUE(r0 ID, r1 out): {type, value} at out
    cmp r0, #VIRT_FIRST
    blo 1f
    cmp r0, #VIRT_LAST
    bls 2f
1:  ldr r12, =GET_STOCK
    bx r12
2:  push {r4, lr}
    mov r4, r1
    bl find
    cbz r0, none
    bl value
    movs r1, #INT
    strb r1, [r4]
    str r0, [r4, #4]
    movs r0, #0
    pop {r4, pc}

.thumb_func
virt_limits:                        @ (r0 ID, r1 a 40-byte record): its value, limits and default
    cmp r0, #VIRT_FIRST
    blo 1f
    cmp r0, #VIRT_LAST
    bls 2f
1:  ldr r12, =LIMITS_STOCK
    bx r12
2:  push {r4, lr}
    mov r4, r1
    bl find
    cbz r0, none
    mov r1, r4
    bl fill
    movs r0, #0
    pop {r4, pc}

none:
    mvn r0, #2
    pop {r4, pc}

.thumb_func
virt_class:                         @ (r0 ID, r1 out byte): 0, the main store's class
    cmp r0, #VIRT_FIRST
    blo 1f
    cmp r0, #VIRT_LAST
    bls 2f
1:  cmp r0, #0xcb
    ite ls
    ldrls r12, =CLASS_BELOW
    ldrhi r12, =CLASS_ABOVE
    bx r12
2:  push {r4, lr}
    mov r4, r1
    bl find
    cmp r0, #0
    beq none
    movs r0, #0
    strb r0, [r4]
    pop {r4, pc}

.thumb_func
virt_label:                         @ (r0 ID, r1 dst, r2 length): the long label
    cmp r0, #VIRT_FIRST
    blo 1f
    cmp r0, #VIRT_LAST
    bls 2f
1:  ldr r12, =LABEL_STOCK
    bx r12
2:  push {r4, r5, r6, lr}
    mov r5, r1
    mov r6, r2
    bl find
    cbz r0, 3f
    ldrb r1, [r0, #7]
    movs r2, #LABEL_LEN
    adr.w r3, labels
    mla r1, r1, r2, r3
    cmp r6, #LABEL_LEN
    it hi
    movhi r6, #LABEL_LEN
    mov r0, r5
    mov r2, r6
    ldr r3, =MEMCPY
    blx r3
    movs r0, #0
    pop {r4, r5, r6, pc}
3:  mvn r0, #2
    pop {r4, r5, r6, pc}

.thumb_func
virt_turn:
    push {r0-r3}
    push {r4, r6, r7, lr}
    sub sp, #64
    add.w r4, r3, r3, lsl #1
    add r4, r1
    ldrh.w r4, [r2, r4, lsl #1]
    mov r0, r4
    bl find
    movs r6, r0
    beq turn_stock
    mov r1, sp
    bl fill
    movs r0, #INT
    strb r0, [sp, #40]
    ldr r7, [sp, #12]
    str r7, [sp, #44]
    ldr r3, =SETTINGS_CTX
    blx r3
    sub sp, #16
    add r1, sp, #64
    str r1, [sp]
    movs r1, #0
    str r1, [sp, #4]
    movs r1, #1
    str r1, [sp, #8]
    add r1, sp, #16
    add r2, sp, #56
    mov r3, r5
    ldr r12, =STEP_MATH
    blx r12
    add sp, #16
    cmp r0, #0
    blt turn_done
    ldrb r0, [sp, #48]
    cmp r0, #INT
    bne turn_done
    ldr r1, [sp, #52]
    ldrb r0, [r6, #5]
    cmp r1, r0
    it hi
    movhi r1, r0
    cmp r1, r7
    beq turn_done
    mov r0, r6
    bl store
    ldr r0, [sp, #80]
    mov r1, r4
    ldr r3, =CHANGED
    blx r3
turn_done:
    add sp, #64
    pop {r4, r6, r7, lr}
    add sp, #16
    ldr r12, =TURN_EXIT
    bx r12
turn_stock:
    add sp, #64
    pop {r4, r6, r7, lr}
    pop {r0-r3}
    ldr r12, =TURN_STUB
    bx r12

.thumb_func
virt_click:
    push {r0-r3}
    push {r5, r6, r7, lr}
    add.w r5, r3, r3, lsl #1
    add r5, r1
    ldrh.w r0, [r2, r5, lsl #1]
    bl find
    cbz r0, 1f
    ldrb r1, [r0, #6]
    bl store
    pop {r5, r6, r7, lr}
    add sp, #16
    ldr r12, =CLICK_DONE
    bx r12
1:  pop {r5, r6, r7, lr}
    pop {r0-r3}
    ldr r12, =CLICK_STUB
    bx r12

.thumb_func
virt_set:
    push {r4, lr}
    mov r4, r1
    bl find
    cbz r0, 1f
    ldrb r1, [r0, #5]
    cmp r4, r1
    it ls
    movls r1, r4
    bl store
    movs r0, #0
    pop {r4, pc}
1:  mvn r0, #2
    pop {r4, pc}

find:
    adr.w r1, table
    movs r2, #VIRT_COUNT
1:  ldrh r3, [r1]
    cmp r3, r0
    beq 2f
    adds r1, #ENTRY
    subs r2, #1
    bne 1b
    movs r0, #0
    bx lr
2:  mov r0, r1
    bx lr

record:
    ldrb r0, [r0, #2]
    movs r1, #RECORD
    ldr r2, =RECORDS
    mla r0, r0, r1, r2
    bx lr

mask:
    ldrb r1, [r0, #4]
    ldrb r2, [r0, #3]
    movs r0, #1
    lsls r0, r1
    subs r0, #1
    lsls r0, r2
    bx lr

value:
    push {r4, r5, r6, lr}
    mov r4, r0
    bl record
    mov r5, r0
    mov r0, r4
    bl mask
    ldrb r1, [r5, #8]
    cmp r1, #INT
    bne 1f
    ldr r1, [r5, #12]
    ands r0, r1
    ldrb r1, [r4, #3]
    lsrs r0, r1
    ldrb r1, [r4, #5]
    cmp r0, r1
    bls 2f
1:  ldrb r0, [r4, #6]
2:  pop {r4, r5, r6, pc}

fill:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    bl value
    movs r1, #0
    movs r2, #INT
    str r1, [r5]
    ldrh r3, [r4]
    str r3, [r5, #4]
    strb r2, [r5, #8]
    str r0, [r5, #12]
    strb r2, [r5, #16]
    str r1, [r5, #20]
    strb r2, [r5, #24]
    ldrb r3, [r4, #5]
    str r3, [r5, #28]
    strb r2, [r5, #32]
    ldrb r3, [r4, #6]
    str r3, [r5, #36]
    pop {r4, r5, r6, pc}

store:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    ldr r0, =STORE_LOCK
    ldr r3, =MUTEX_LOCK
    blx r3
    mov r0, r4
    bl record
    mov r6, r0
    ldrb r1, [r6, #8]
    cmp r1, #INT
    beq 1f
    ldrb r0, [r4, #2]
    bl defaults
    b 2f
1:  ldr r0, [r6, #12]
2:  push {r0}
    mov r0, r4
    bl mask
    pop {r1}
    bic.w r1, r1, r0
    ldrb r2, [r4, #3]
    lsl.w r3, r5, r2
    ands r3, r0
    orrs r1, r3
    str r1, [r6, #12]
    movs r1, #INT
    strb r1, [r6, #8]
    ldr r0, =DIRTY
    movs r1, #1
    strb r1, [r0]
    ldr r0, =STORE_LOCK
    ldr r3, =MUTEX_UNLOCK
    blx r3
    pop {r4, r5, r6, pc}

defaults:
    push {r4, r5}
    adr.w r1, table
    movs r2, #VIRT_COUNT
    movs r3, #0
1:  ldrb r4, [r1, #2]
    cmp r4, r0
    bne 2f
    ldrb r4, [r1, #6]
    ldrb r5, [r1, #3]
    lsls r4, r5
    orrs r3, r4
2:  adds r1, #ENTRY
    subs r2, #1
    bne 1b
    mov r0, r3
    pop {r4, r5}
    bx lr

.ltorg
.p2align 2
table:
    VIRT_TABLE
labels:
    VIRT_LABELS
