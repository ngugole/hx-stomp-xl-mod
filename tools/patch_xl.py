#!/usr/bin/env python3
"""patch_xl.py - apply HX Stomp XL 3.80.0 enhancements to an L6IA image or .hxf:
  - NAM A2 Lite UI polish (red Amp style, clean Model 1..128/Empty & slider, High Cut kHz/Off)
  - DSP Usage Display (Edit view blocks %, used/75 total, model browser costs + Global Settings section + USB guard)
  - Real Block Names (real-world gear names in Table 2 & browser lists, 100% preset-compatible)

usage: python3 tools/patch_xl.py <in.l6ia|.hxf> <out.l6ia|.hxf> [--donor stock.hxf]
                                 [--no-nam-ui] [--no-dsp-meter] [--no-real-names]
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
M4_DIR = os.path.join(ROOT, 'src', 'm4')
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import l6ia
import m4asm
import patch_amp as pa
import real_names_xl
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

# --- Virtual settings guard (src/m4/vs_guard_xl.s): protects container 107 from HX Edit ---
VG_USB_CALL = (0x28e2238a, 0x28df00dc)
VG_RESET_CALL = (0x28dd4db6, 0x28e26754)
VG_LED_TICK_CALL = (0x28dbb0a6, 0x28e2aee0)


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


def patch_xl(l6ia_bytes, nam_ui=True, dsp_meter=True, real_names=True, log=print):
    """Apply selected HX Stomp XL features to l6ia_bytes and return updated L6IA bytes."""
    if not (nam_ui or dsp_meter or real_names):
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

    def put(va, data, stock_bytes, what):
        got = vread(va, len(stock_bytes))
        if got != stock_bytes:
            raise SystemExit(f'patch_xl: {what} at {va:#x} is {got.hex()}, not stock {stock_bytes.hex()}')
        o = pa._e0_vaddr_to_foff(segs, va, len(data))
        e0[o:o + len(data)] = data

    def add_module(filename):
        code, syms = m4asm.assemble_module(os.path.join(M4_DIR, filename))
        pad = (-len(cave_buf)) & 3
        cave_buf.extend(b'\0' * pad)
        base = cave_va + len(cave_buf)
        cave_buf.extend(code)
        return base, {k: base + v for k, v in syms.items()}

    entries = {}
    e3_raw = pa.get_entry_swapped(l6ia_bytes, 3)

    # 1. DSP Usage Display + Global Settings section + USB guard (first in cave so virtual.inc trampolines stay invariant)
    if dsp_meter:
        e7 = pa.get_entry_swapped(l6ia_bytes, 7)
        e8 = pa.get_entry_swapped(l6ia_bytes, 8)
        e7, e8 = xl_menu.add_dsp_menu(e0, segs, cave_va, cave_buf, e7, e8, log=log)
        entries[7] = e7
        entries[8] = e8

        _, dm_addr = add_module('dsp_meter_xl.s')
        put(DM_EDIT_PAINT_LIT[0], struct.pack('<I', dm_addr['dm_edit_paint'] | 1),
            struct.pack('<I', DM_EDIT_PAINT_LIT[1]), 'Edit view paint pointer')
        put(DM_BROWSER_PAINT_LIT[0], struct.pack('<I', dm_addr['dm_browser_paint'] | 1),
            struct.pack('<I', DM_BROWSER_PAINT_LIT[1]), 'Model browser paint pointer')
        put(DM_NAMES_X[0], DM_NAMES_X[2], DM_NAMES_X[1], 'Model browser name X offset')
        put(DM_EDIT_NAME_FIT[0], bl(DM_EDIT_NAME_FIT[0], dm_addr['dm_name_fit']),
            bl(DM_EDIT_NAME_FIT[0], DM_EDIT_NAME_FIT[1]), 'Edit view preset name fit')

        _, vg_addr = add_module('vs_guard_xl.s')
        put(VG_USB_CALL[0], bl(VG_USB_CALL[0], vg_addr['vg_usb']),
            bl(VG_USB_CALL[0], VG_USB_CALL[1]), 'USB Global Settings write')
        put(VG_RESET_CALL[0], bl(VG_RESET_CALL[0], vg_addr['vg_menu_reset']),
            bl(VG_RESET_CALL[0], VG_RESET_CALL[1]), 'Global Settings menu reset')
        put(VG_LED_TICK_CALL[0], bl(VG_LED_TICK_CALL[0], vg_addr['vg_led_tick']),
            bl(VG_LED_TICK_CALL[0], VG_LED_TICK_CALL[1]), 'LED task tick sleep')
        log('[+] XL DSP Usage Display: Edit view blocks & used/75 total, browser costs, Global Settings guard')

    # 2. NAM A2 Lite UI polish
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

    # 3. Real Block Names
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
    ap.add_argument('--no-real-names', action='store_true', help='skip Real Block Names')
    a = ap.parse_args()
    data, is_hxf = pa.load_l6ia_from_any(a.input)
    out = patch_xl(data, nam_ui=not a.no_nam_ui, dsp_meter=not a.no_dsp_meter, real_names=not a.no_real_names)
    pa.save_l6ia_to_any(out, a.output, donor_hxf=a.input if is_hxf else a.donor)
    print(f'[+] Wrote {a.output}')


if __name__ == '__main__':
    main()
