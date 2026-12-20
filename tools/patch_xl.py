#!/usr/bin/env python3
"""patch_xl.py - apply HX Stomp XL 3.80.0 enhancements to an L6IA image or .hxf:
  - NAM A2 Lite UI polish (red Amp style, clean Model 1..128/Empty & slider, High Cut kHz/Off)
  - DSP Usage Display (Edit view blocks %, used/75 total, model browser costs + Global Settings section)
  - BPM Display & Displays > Tap LED Color (top-left tempo text + synced beat dot + coloured TAP ring)
  - Snapshot UI (cycling LED/box fix, 18x18 folded corners, coloured top-right camera, crisp white boxes)
  - Footswitches+ (MODE Switch Stock / Preset +/- / Snap +/-, Virtual FS9..FS14 on FS1..FS6 Hold, Hold Time)
  - Real Block Names (real-world gear names in Table 2 & browser lists, 100% preset-compatible)

usage: python3 tools/patch_xl.py <in.l6ia|.hxf> <out.l6ia|.hxf> [--donor stock.hxf]
                                 [--no-nam-ui] [--no-dsp-meter] [--no-bpm] [--no-snap-ui]
                                 [--no-fs-plus] [--no-real-names]
"""
import argparse
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
M4_DIR = os.path.join(ROOT, 'src', 'm4')
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import l6ia
import m4asm
import patch_amp as pa
import real_names_xl
import snap_ui_assets
import xl_menu

XL_BASE = 0x28d92230

# --- NAM A2 Lite UI polish (src/m4/nam_ui_xl.s) ---
NAM_SLOT = (0x28ddba8a, bytes.fromhex('9df81020'))          # ldrb.w r2, [sp, #0x10]
NAM_SLOT_REBUILD = (0x28ddb646, bytes.fromhex('9df84030'))  # ldrb.w r3, [sp, #0x40]
NAM_BCAT_CALLS = (0x28dc2862, 0x28dcdc26)                   # bl 0x28da0fc4 -> nam_bcat_rec
NAM_IR_HDR_CALL = (0x28dc28da, 0x28da0f98)                  # bl 0x28da0f98 -> nam_ir_hdr
NAM_FORMAT_CALLS = (0x28d9cbf2, 0x28e14f7c, 0x28e17840)     # bl 0x28e04a60 -> nam_format
NAM_SLIDER_CALLS = (0x28d9cbd8, 0x28dc1b08, 0x28dcdec2, 0x28dd41f8, 0x28dd4238, 0x28e14ee0, 0x28e14f36)

# --- DSP Usage Display (src/m4/dsp_meter_xl.s) ---
DM_EDIT_PAINT_LIT = (0x28d99a38, 0x28dc5939)
DM_BROWSER_PAINT_LIT = (0x28d99ab4, 0x28dc7f11)
DM_NAMES_X = (0x28d93722, bytes([0x2c, 0x23]), bytes([0x3c, 0x23]))  # movs r3, #0x2c -> #0x3c
DM_EDIT_NAME_FIT = (0x28dc50d6, 0x28d99534)

# --- Shared Main View hooks (BPM Display and/or Snapshot UI) ---
HOME_CTOR_CALL = (0x28d99834, 0x28dccb98)                   # bl main_view_ctor
HOME_PAINT_LIT = (0x28d99a44, 0x28dcc98d)                   # main view paint literal

# --- BPM Display & Displays > Tap LED Color (src/m4/bpm_xl.s) ---
BPM_STORE_CALLS = (0x28e258be, 0x28e25d62, 0x28e25ffa)      # bl 0x28e25504 (settings store write)
BPM_TAP_LED_READS = (0x28d9f044, 0x28dd7cca)                # bl 0x28e25c70 after movs r0, #26
BPM_TAP_CORE = (0x28d9eed4, bytes.fromhex('10b586b0'))      # push {r4, lr}; sub sp, #0x18
BPM_LED_SEND = (0x28d9bc64, bytes.fromhex('00b5234b'))      # push {lr}; ldr r3, [pc, #0x8c]
BPM_LED_SEND_LIT = (0x28d9bcf4, 0x281ca1cc)
BPM_TAP_RED_LIT = 0x28e2e4f8                                # stock internal-clock red TAP LED word (0xc00300ff)
BPM_TAP_RED_CALLS = (
    (0x28d9eddc, 0x28d9ee14, 'bpm_tap_led_beat'),           # beat turn (advances Rainbow / Random)
    (0x28d9ee84, 0x28d9eeb0, 'bpm_tap_led_again'),          # tap / refresh
    (0x28d9f0f8, 0x28d9f138, 'bpm_tap_led_again'),          # beat enable
)
BPM_TAP_LED_SET = 0x28dbb308

# --- Snapshot UI (src/m4/snap_ui_xl.s) ---
SNAP_PRESS_READS = (0x28dd81c6, 0x28dcc324)                 # bl 0x28dec71c (CC_VALUE Press: LED & box label)
SNAP_CC_VALUE = 0x28dec71c

# --- Footswitches+ (src/m4/fs_plus_xl.s) ---
FS_EVENT_HANDLER = (0x28dd9c08, bytes.fromhex('2de9f043'))  # push.w {r4-r9, lr}
FS_HOLD_CMP = (0x28dbbd8e, bytes.fromhex('38444045'))       # add r0, r7; cmp r0, r8
FS_MIDI_IN_FIRST = (0x28dbf358, bytes.fromhex('0422'), bytes.fromhex('1422'))  # movs r2, #4 -> #20 (FS9)
FS_CTRL_FIRST_CALL = (0x28d92f88, bytes.fromhex('4fea8e02'))  # lsl.w r2, lr, #2
FS_CTRL_FIRST_KNOB = (
    0x28d92f9a,
    bytes.fromhex('b2fa82f2033e52099200'),                  # uxth r2, r2; subs r6, #3; lsrs r2, r2, #5; lsls r2, r2, #2
    struct.pack('<5H', 0x3e03, 0x2a00, 0xbf0c, 0x2214, 0x2200),  # subs r6, #3; cmp r2, #0; ite eq; moveq r2, #20; movne r2, #0
)
FS_ITOA_CALLS = (0x28dbe73e, 0x28dbed7a, 0x28d926fc)        # bl 0x28dadf08 -> bl fs_itoa
FS_ITOA_STOCK = 0x28dadf08
FS_LABEL_CALLS = (
    (0x28dbe74e, 'fs_label_redraw'),                        # bl 0x28dc9510 -> bl fs_label_redraw
    (0x28dbed8a, 'fs_label_refresh'),                       # bl 0x28dc9510 -> bl fs_label_refresh
)
FS_LABEL_STOCK = 0x28dc9510

# --- Virtual settings guard (src/m4/vs_guard_xl.s): protects containers 106, 107 & 108 from HX Edit ---
VG_USB_CALL = (0x28e2238a, 0x28df00dc)
VG_RESET_CALL = (0x28dd4db6, 0x28e26754)
LED_TICK_CALL = (0x28dbb0a6, 0x28e2aee0)                    # shared LED task 1 ms sleep


def bl(src, dst):
    hw1, hw2 = struct.unpack('<2H', pa.thumb_bw(src, dst))
    return struct.pack('<2H', hw1, hw2 | 0x4000)


def nam_ui_entry3(e3):
    """In-place Entry 3 polish for HD2_DistNAMLite: category distortion -> amp (red Amp icon/bar/LEDs, does not affect
    the 2-amp limit) and Model (slot 7) displayType dynamicList -> knob (uniform slider widget; same 1.0/click step)."""
    e3 = bytearray(e3)
    str_off = struct.unpack_from('<I', e3, 12)[0]
    nstr = struct.unpack_from('<I', e3, str_off)[0]
    base = str_off + 8 + 12 * nstr
    S = {}
    for i in range(nstr):
        roff, _, ln = struct.unpack_from('<3I', e3, str_off + 8 + 12 * i)
        S.setdefault(e3[base + roff: base + roff + ln].decode('latin1'), i)
    info = pa.parse_entry3_full(bytes(e3))
    m = pa.find_model(info, 'HD2_DistNAMLite')
    cat_done = False
    mcnt, moff = m['words'][0], m['words'][1]
    for i in range(mcnt):
        k, t, v = struct.unpack_from('<3I', e3, moff + 12 * i)
        if k == S['category'] and t == 7 and v == S['distortion']:
            struct.pack_into('<I', e3, moff + 12 * i + 8, S['amp'])
            cat_done = True
            break
    if not cat_done:
        raise SystemExit('patch_xl: HD2_DistNAMLite category=distortion not found in Entry 3')
    p7 = next(p for p in m['params'] if p['slot'] == 7)
    pcnt, poff = struct.unpack_from('<2I', e3, p7['off'])
    dt_done = False
    for i in range(pcnt):
        k, t, v = struct.unpack_from('<3I', e3, poff + 12 * i)
        if k == S['displayType'] and t == 7 and v == S['dynamicList']:
            struct.pack_into('<I', e3, poff + 12 * i + 8, S['knob'])
            dt_done = True
            break
    if not dt_done:
        raise SystemExit('patch_xl: HD2_DistNAMLite Model displayType=dynamicList not found in Entry 3')
    return bytes(e3)


def _led_tick_stub(at, handlers):
    """Wrap LED task 1 ms sleep (0x28e2aee0): calls sleep(r0), then each handler in order, preserving r0/r1."""
    a = xl_menu.Asm(at)
    a.h(0xb570)                             # push {r4, r5, r6, lr} (8-byte stack aligned)
    a.bl(LED_TICK_CALL[1])                  # bl 0x28e2aee0 (sleep)
    a.h(0x4604, 0x460d)                     # mov r4, r0; mov r5, r1
    for h in handlers:
        a.bl(h)
    a.h(0x4620, 0x4629, 0xbd70)             # mov r0, r4; mov r1, r5; pop {r4, r5, r6, pc}
    return a.bytes()


def _main_ctor_stub(at, handlers):
    """Wrap main view constructor (0x28dccb98): runs stock ctor, then each handler in order, preserving r0/r1."""
    a = xl_menu.Asm(at)
    a.h(0xb570)                             # push {r4, r5, r6, lr}
    a.bl(HOME_CTOR_CALL[1])                 # bl 0x28dccb98
    a.h(0x4604, 0x460d)                     # mov r4, r0; mov r5, r1
    for h in handlers:
        a.bl(h)
    a.h(0x4620, 0x4629, 0xbd70)             # mov r0, r4; mov r1, r5; pop {r4, r5, r6, pc}
    return a.bytes()


def _main_paint_stub(at, before_handlers, after_handlers):
    """Wrap main view paint (0x28dcc98c): runs before_handlers(fb, view), stock paint, then after_handlers(fb, view)."""
    a = xl_menu.Asm(at)
    a.h(0xb570)                             # push {r4, r5, r6, lr}
    a.h(0x4604, 0x460d)                     # mov r4, r0 (fb); mov r5, r1 (view)
    for h in before_handlers:
        a.h(0x4620, 0x4629)                 # mov r0, r4; mov r1, r5
        a.bl(h)
    a.h(0x4620, 0x4629)                     # mov r0, r4; mov r1, r5
    a.bl(HOME_PAINT_LIT[1] & ~1)            # bl 0x28dcc98c (stock HOME_PAINT)
    a.h(0x4606)                             # mov r6, r0
    for h in after_handlers:
        a.h(0x4620, 0x4629)                 # mov r0, r4; mov r1, r5
        a.bl(h)
    a.h(0x4630, 0xbd70)                     # mov r0, r6; pop {r4, r5, r6, pc}
    return a.bytes()


def patch_xl(l6ia_bytes, nam_ui=True, dsp_meter=True, bpm=True, snap_ui=True, fs_plus=True, real_names=True, log=print):
    """Apply selected HX Stomp XL features to l6ia_bytes and return updated L6IA bytes."""
    if not (nam_ui or dsp_meter or bpm or snap_ui or fs_plus or real_names):
        return l6ia_bytes

    e0 = bytearray(pa.get_entry_swapped(l6ia_bytes, 0))
    segs = pa._parse_e0_segments(e0)
    if segs[6][3] != XL_BASE:
        raise SystemExit(f'patch_xl: Entry 0 code base is {segs[6][3]:#x}, not HX Stomp XL 3.80.0 ({XL_BASE:#x})')
    hdr, poff, slen, dst, nxt = segs[6]
    if len(e0) - nxt > 3 or any(e0[nxt:]):
        raise SystemExit('patch_xl: Entry 0 code segment is not the last one')

    cave_va = (dst + slen + 3) & ~3
    at_pad = cave_va - (dst + slen)
    cave_buf = bytearray()

    def vread(va, n):
        o = pa._e0_vaddr_to_foff(segs, va, n)
        return bytes(e0[o:o + n])

    def expect(va, stock_bytes, what):
        got = vread(va, len(stock_bytes))
        if got != stock_bytes:
            raise SystemExit(f'patch_xl: {what} at {va:#x} is {got.hex()}, not stock {stock_bytes.hex()}')

    def put(va, data, stock_bytes, what):
        expect(va, stock_bytes, what)
        o = pa._e0_vaddr_to_foff(segs, va, len(data))
        e0[o:o + len(data)] = data

    def cave_next(align=4):
        return cave_va + len(cave_buf) + (-len(cave_buf)) % align

    def cave_add(data, align=4):
        at = cave_next(align)
        cave_buf.extend(b'\0' * (at - cave_va - len(cave_buf)) + data)
        return at

    def add_module(filename, include=()):
        code, syms = m4asm.assemble_module(os.path.join(M4_DIR, filename), include=include)
        base = cave_add(code)
        return base, {k: base + v for k, v in syms.items()}

    entries = {}
    e3_raw = pa.get_entry_swapped(l6ia_bytes, 3)
    led_tick_handlers = []
    main_ctor_handlers = []
    main_before_handlers = []
    main_after_handlers = []

    # 1. Global Settings sections + USB guard (first in cave so virtual.inc trampolines depend only on menu flags)
    if dsp_meter or bpm or fs_plus:
        e7 = pa.get_entry_swapped(l6ia_bytes, 7)
        e8 = pa.get_entry_swapped(l6ia_bytes, 8)
        e7, e8 = xl_menu.add_menu(e0, segs, cave_va, cave_buf, e7, e8,
                                  bpm=bpm, dsp_meter=dsp_meter, fs_plus=fs_plus, log=log)
        entries[7] = e7
        entries[8] = e8

        _, vg_addr = add_module('vs_guard_xl.s')
        put(VG_USB_CALL[0], bl(VG_USB_CALL[0], vg_addr['vg_usb']),
            bl(VG_USB_CALL[0], VG_USB_CALL[1]), 'USB Global Settings write')
        put(VG_RESET_CALL[0], bl(VG_RESET_CALL[0], vg_addr['vg_menu_reset']),
            bl(VG_RESET_CALL[0], VG_RESET_CALL[1]), 'Global Settings menu reset')
        led_tick_handlers.append(vg_addr['vg_tick'])

    # 2. DSP Usage Display
    if dsp_meter:
        _, dm_addr = add_module('dsp_meter_xl.s')
        put(DM_EDIT_PAINT_LIT[0], struct.pack('<I', dm_addr['dm_edit_paint'] | 1),
            struct.pack('<I', DM_EDIT_PAINT_LIT[1]), 'Edit view paint pointer')
        put(DM_BROWSER_PAINT_LIT[0], struct.pack('<I', dm_addr['dm_browser_paint'] | 1),
            struct.pack('<I', DM_BROWSER_PAINT_LIT[1]), 'Model browser paint pointer')
        put(DM_NAMES_X[0], DM_NAMES_X[2], DM_NAMES_X[1], 'Model browser name X offset')
        put(DM_EDIT_NAME_FIT[0], bl(DM_EDIT_NAME_FIT[0], dm_addr['dm_name_fit']),
            bl(DM_EDIT_NAME_FIT[0], DM_EDIT_NAME_FIT[1]), 'Edit view preset name fit')
        log('[+] XL DSP Usage Display: Edit view blocks & used/75 total, browser costs')

    # 3. BPM Display & Displays > Tap LED Color
    if bpm:
        _, bpm_addr = add_module('bpm_xl.s')
        main_ctor_handlers.append(bpm_addr['bpm_construct'])
        main_before_handlers.append(bpm_addr['bpm_before'])
        main_after_handlers.append(bpm_addr['bpm_after'])
        for a in BPM_STORE_CALLS:
            put(a, bl(a, bpm_addr['bpm_store_wrap']), bl(a, 0x28e25504), 'Settings store write call')
        for a in BPM_TAP_LED_READS:
            expect(a - 2, bytes([26, 0x20]), 'Tap Tempo LED ID load')
            put(a, bl(a, bpm_addr['bpm_tapled_wrap']), bl(a, 0x28e25c70), 'Tap Tempo LED GET_VALUE call')
        for call_va, lit_va, target_sym in BPM_TAP_RED_CALLS:
            expect(lit_va, struct.pack('<I', BPM_TAP_RED_LIT), 'TAP LED red colour literal')
            put(call_va, bl(call_va, bpm_addr[target_sym]), bl(call_va, BPM_TAP_LED_SET), 'TAP LED set call')
        put(BPM_TAP_CORE[0], pa.thumb_bw(BPM_TAP_CORE[0], bpm_addr['bpm_tap_wrap']),
            BPM_TAP_CORE[1], 'Tap tempo core entry')
        expect(BPM_LED_SEND_LIT[0], struct.pack('<I', BPM_LED_SEND_LIT[1]), 'LED send literal')
        put(BPM_LED_SEND[0], pa.thumb_bw(BPM_LED_SEND[0], bpm_addr['bpm_ledsend']),
            BPM_LED_SEND[1], 'LED send entry')
        led_tick_handlers.append(bpm_addr['bpm_tick'])
        log('[+] XL BPM Display: top-left tempo text, synced beat dot, Displays > Tap LED Color')

    # 4. Snapshot UI (cycling LED/box fix, 18x18 folded corners, coloured top-right camera, crisp white boxes)
    if snap_ui:
        e7 = entries.get(7, pa.get_entry_swapped(l6ia_bytes, 7))
        e8 = entries.get(8, pa.get_entry_swapped(l6ia_bytes, 8))
        e7, e8, cam_base, ear_base = snap_ui_assets.add_snap_ui_images(e7, e8)
        if len(e7) > xl_menu.E7_MAX:
            raise SystemExit(f'patch_xl: Entry 7 would be {len(e7):#x} bytes (max {xl_menu.E7_MAX:#x})')
        if len(e8) > 0x800000 - 0x40000:
            raise SystemExit(f'patch_xl: Entry 8 would be {len(e8):#x} bytes (over 7.75 MiB safe limit)')
        entries[7] = e7
        entries[8] = e8
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'snap_ui.inc'), 'w') as f:
                f.write(f'.equ SNAP_CAM_BASE, {cam_base}\n.equ SNAP_EAR_BASE, {ear_base}\n')
            _, snap_addr = add_module('snap_ui_xl.s', include=(d,))
        for a in SNAP_PRESS_READS:
            put(a, bl(a, snap_addr['snap_press_hook']), bl(a, SNAP_CC_VALUE), 'Snapshot cycling Press read')
        main_ctor_handlers.append(snap_addr['snap_ui_ctor'])
        main_before_handlers.append(snap_addr['snap_ui_before'])
        main_after_handlers.append(snap_addr['snap_ui_after'])
        log(f'[+] XL Snapshot UI: cycling LED/box fix, 18px corners (ID {ear_base}..), coloured camera (ID {cam_base}..), white boxes')

    # 5. Footswitches+ (MODE Switch, Virtual FS9..FS14 on FS1..FS6 Hold, Hold Time, Home bar)
    if fs_plus:
        _, fs_addr = add_module('fs_plus_xl.s')
        put(FS_EVENT_HANDLER[0], pa.thumb_bw(FS_EVENT_HANDLER[0], fs_addr['fs_event_entry']),
            FS_EVENT_HANDLER[1], 'Footswitch event handler entry')
        put(FS_HOLD_CMP[0], bl(FS_HOLD_CMP[0], fs_addr['fs_hold_cmp']),
            FS_HOLD_CMP[1], 'Footswitch hold time comparison')
        put(FS_MIDI_IN_FIRST[0], FS_MIDI_IN_FIRST[2], FS_MIDI_IN_FIRST[1], 'Bypass Assign MIDI In first CC')
        put(FS_CTRL_FIRST_CALL[0], bl(FS_CTRL_FIRST_CALL[0], fs_addr['fs_ctrl_first']),
            FS_CTRL_FIRST_CALL[1], 'Controller Assign MIDI CC first step')
        put(FS_CTRL_FIRST_KNOB[0], FS_CTRL_FIRST_KNOB[2], FS_CTRL_FIRST_KNOB[1], 'Controller Assign MIDI CC knob step')
        for a in FS_ITOA_CALLS:
            put(a, bl(a, fs_addr['fs_itoa']), bl(a, FS_ITOA_STOCK), 'FS9..FS14 CC name formatter')
        for a, sym in FS_LABEL_CALLS:
            put(a, bl(a, fs_addr[sym]), bl(a, FS_LABEL_STOCK), 'FootswIn knob label')
        main_ctor_handlers.append(fs_addr['fs_ui_ctor'])
        main_before_handlers.append(fs_addr['fs_ui_before'])
        main_after_handlers.append(fs_addr['fs_ui_after'])
        log('[+] XL Footswitches+: MODE Switch (Stock/Preset/Snap), Virtual FS9..FS14 on FS1..FS6 Hold, Hold Time')

    # Shared Main View constructor & paint hooks (for bpm and/or snap_ui)
    if main_ctor_handlers:
        stub_at = cave_next()
        cave_add(_main_ctor_stub(stub_at, main_ctor_handlers))
        put(HOME_CTOR_CALL[0], bl(HOME_CTOR_CALL[0], stub_at),
            bl(HOME_CTOR_CALL[0], HOME_CTOR_CALL[1]), 'Main view constructor call')
    if main_before_handlers or main_after_handlers:
        stub_at = cave_next()
        cave_add(_main_paint_stub(stub_at, main_before_handlers, main_after_handlers))
        put(HOME_PAINT_LIT[0], struct.pack('<I', stub_at | 1),
            struct.pack('<I', HOME_PAINT_LIT[1]), 'Main view paint literal')

    # Shared LED task 1 ms sleep hook (for vs_guard and/or bpm_tick)
    if led_tick_handlers:
        stub_at = cave_next()
        stub = _led_tick_stub(stub_at, led_tick_handlers)
        cave_add(stub)
        put(LED_TICK_CALL[0], bl(LED_TICK_CALL[0], stub_at),
            bl(LED_TICK_CALL[0], LED_TICK_CALL[1]), 'LED task tick sleep')

    # 4. NAM A2 Lite UI polish
    if nam_ui:
        if b'HD2_DistNAMLite' not in e3_raw:
            raise SystemExit('patch_xl: HD2_DistNAMLite not found in Entry 3 (add NAM A2 Lite first)')
        entries[3] = nam_ui_entry3(e3_raw)
        _, nam_addr = add_module('nam_ui_xl.s')
        put(NAM_SLOT[0], bl(NAM_SLOT[0], nam_addr['nam_slot']), NAM_SLOT[1], 'signal flow slot category')
        put(NAM_SLOT_REBUILD[0], bl(NAM_SLOT_REBUILD[0], nam_addr['nam_slot_rebuild']),
            NAM_SLOT_REBUILD[1], 'signal flow rebuild category')
        for a in NAM_BCAT_CALLS:
            put(a, bl(a, nam_addr['nam_bcat_rec']), bl(a, 0x28da0fc4), 'NAM knob colour lookup')
        put(NAM_IR_HDR_CALL[0], bl(NAM_IR_HDR_CALL[0], nam_addr['nam_ir_hdr']),
            bl(NAM_IR_HDR_CALL[0], NAM_IR_HDR_CALL[1]), 'NAM Page 3 header icon')
        for a in NAM_FORMAT_CALLS:
            put(a, bl(a, nam_addr['nam_format']), bl(a, 0x28e04a60), 'NAM parameter formatter')
        for a in NAM_SLIDER_CALLS:
            put(a, bl(a, nam_addr['nam_slider_pos']), bl(a, 0x28e04340), 'NAM slider normalizer')
        log('[+] XL NAM UI: red Amp style (chain, header, knobs, LED), Model 1..128/Empty & slider, High Cut kHz/Off')

    # 5. Real Block Names
    if real_names:
        rn_pairs, rn_browser = real_names_xl.apply_real_names(e0, e3_raw)
        log(f'[+] XL Real Block Names: {len(rn_pairs)} models ({rn_browser} browser items) renamed')

    # Finalize Entry 0
    if cave_buf:
        grown = bytes(at_pad) + bytes(cave_buf)
        new_e0 = bytearray(e0[:nxt]) + grown
        new_e0 += b'\x00' * ((-len(new_e0)) & 3)
        struct.pack_into('<3I', new_e0, hdr, slen + len(grown), dst, poff + slen + len(grown))
        struct.pack_into('<I', new_e0, 4, len(new_e0))
        if len(new_e0) > pa.E0_MAX:
            raise SystemExit(f'patch_xl: Entry 0 would be {len(new_e0):#x} bytes (max {pa.E0_MAX:#x})')
    else:
        new_e0 = e0
    entries[0] = l6ia.fix_internal_crcs(bytes(new_e0))

    out_l6ia, _, _ = l6ia.rebuild_archive(l6ia_bytes, entries)
    return out_l6ia


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input', help='input .l6ia or .hxf (HX Stomp XL 3.80.0 with NAM A2 Lite)')
    ap.add_argument('output', help='output .l6ia or .hxf')
    ap.add_argument('--donor', help='stock .hxf when input is .l6ia and output is .hxf')
    ap.add_argument('--no-nam-ui', action='store_true', help='skip NAM A2 Lite red Amp UI & knob formatting')
    ap.add_argument('--no-dsp-meter', action='store_true', help='skip DSP Usage Display & Global Settings section')
    ap.add_argument('--no-bpm', action='store_true', help='skip BPM Display, Tap LED Color & Global Settings section')
    ap.add_argument('--no-snap-ui', action='store_true', help='skip Snapshot UI enhancements')
    ap.add_argument('--no-fs-plus', action='store_true', help='skip Footswitches+ (MODE Switch & Virtual FS9..FS14)')
    ap.add_argument('--no-real-names', action='store_true', help='skip Real Block Names')
    a = ap.parse_args()
    data, is_hxf = pa.load_l6ia_from_any(a.input)
    out = patch_xl(data, nam_ui=not a.no_nam_ui, dsp_meter=not a.no_dsp_meter,
                   bpm=not a.no_bpm, snap_ui=not a.no_snap_ui,
                   fs_plus=not a.no_fs_plus, real_names=not a.no_real_names)
    pa.save_l6ia_to_any(out, a.output, donor_hxf=a.input if is_hxf else a.donor)
    print(f'[+] Wrote {a.output}')


if __name__ == '__main__':
    main()
