"""Unit and Cortex-M4 emulation tests for HX Stomp XL features:
  - tools/real_names_xl.py (name length / ASCII invariants)
  - src/m4/nam_ui_xl.s (signal flow red Amp icon, knob accent, Page 3 header, Model 1..128/Empty, High Cut kHz/Off, slider)
  - src/m4/dsp_meter_xl.s (settings, Edit view paint, browser paint, preset name fit, digits)
  - src/m4/vs_guard_xl.s (USB Global Settings protection, tick restore, Global Settings Reset)
"""
import os
import struct
import tempfile
from pathlib import Path

import pytest

import m4asm
import real_names_xl
import snap_ui_assets

ROOT = Path(__file__).resolve().parent.parent
M4_DIR = ROOT / "src" / "m4"


def _has_clang_or_cache():
    return os.path.exists(m4asm.find_clang()) or bool(os.environ.get(m4asm.CACHE))


def _f2u(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _u2f(x):
    return struct.unpack("<f", struct.pack("<I", x))[0]


def test_real_names_valid():
    assert len(real_names_xl.BY_TITLE) > 200
    assert len(real_names_xl.BY_MODEL) >= 4
    for src, dst in (*real_names_xl.BY_TITLE.items(), *real_names_xl.BY_MODEL.items()):
        assert src and dst
        raw = dst.encode("ascii")
        assert len(raw) <= real_names_xl.SHORT, f"{dst!r} exceeds {real_names_xl.SHORT} bytes"


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_xl_m4_modules_assemble():
    expected = {
        "nam_ui_xl.s": ("nam_slot", "nam_slot_rebuild", "nam_bcat_rec", "nam_ir_hdr", "nam_format", "nam_slider_pos"),
        "dsp_meter_xl.s": ("dm_edit_paint", "dm_browser_paint", "dm_name_fit", "dm_read_settings", "dm_digits"),
        "bpm_xl.s": ("bpm_ctor_wrap", "bpm_paint_wrap", "bpm_store_wrap", "bpm_tapled_wrap",
                     "bpm_tap_led_beat", "bpm_tap_led_again", "bpm_tap_wrap", "bpm_ledsend", "bpm_tick"),
        "fs_plus_xl.s": ("fs_event_entry", "fs_hold_cmp", "fs_itoa", "fs_ctrl_first",
                         "fs_label_redraw", "fs_label_refresh", "fs_ui_ctor", "fs_ui_before", "fs_ui_after"),
        "vs_guard_xl.s": ("vg_tick", "vg_usb", "vg_menu_reset"),
    }
    for name, syms_need in expected.items():
        code, syms = m4asm.assemble_module(str(M4_DIR / name))
        assert len(code) > 0
        for s in syms_need:
            assert s in syms, f"{name} missing symbol {s}"


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_nam_ui_emulation():
    unicorn = pytest.importorskip("unicorn")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R5,
        UC_ARM_REG_SP, UC_ARM_REG_LR,
    )

    at = 0x28e46244
    code, sym = m4asm.assemble_module(str(M4_DIR / "nam_ui_xl.s"))
    stack, ret, data = 0x2001f000, 0x30000000, 0x20010000
    bcat_fn, cat_fn, fmt_fn, sl_fn = 0x28da0fc4, 0x28da0f98, 0x28e04a60, 0x28e04340

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x28d00000, 0x200000), (0x20000000, 0x20000), (ret, 0x1000), (0xe000e000, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(0xe000ed88, struct.pack("<I", 0x00f00000))  # enable VFP CP10/CP11
    u.mem_write(at, code)
    for stub in (bcat_fn, cat_fn, fmt_fn, sl_fn):
        u.mem_write(stub, b"\x70\x47")
    u.mem_write(ret, b"\x00\xbf")

    seen = {}

    def hook(uc, addr, size, _):
        if addr == bcat_fn:
            seen["bcat"] = uc.reg_read(UC_ARM_REG_R0)
        elif addr == cat_fn:
            seen["cat"] = uc.reg_read(UC_ARM_REG_R0)
        elif addr == fmt_fn:
            seen["fmt_stock"] = tuple(uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
            uc.reg_write(UC_ARM_REG_R0, 0x77)
        elif addr == sl_fn:
            seen["sl_stock"] = tuple(uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            uc.reg_write(UC_ARM_REG_R0, 0x3f000000)

    for a in (bcat_fn, cat_fn, fmt_fn, sl_fn):
        u.hook_add(UC_HOOK_CODE, hook, begin=a, end=a)

    def call(fn, regs=(), stk=b""):
        seen.clear()
        for r, v in regs:
            u.reg_write(r, v)
        u.mem_write(stack, stk.ljust(0x60, b"\0"))
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, ret | 1)
        u.emu_start((at + sym[fn]) | 1, ret, count=20000)

    # 1. Signal flow slot icon hooks
    s = bytearray(0x60)
    struct.pack_into("<I", s, 5, 555)
    s[0x10] = 2
    call("nam_slot", stk=bytes(s))
    assert u.reg_read(UC_ARM_REG_R2) == 0x0c
    struct.pack_into("<I", s, 5, 50)
    call("nam_slot", stk=bytes(s))
    assert u.reg_read(UC_ARM_REG_R2) == 2

    s = bytearray(0x60)
    struct.pack_into("<I", s, 0x35, 555)
    s[0x40] = 2
    call("nam_slot_rebuild", stk=bytes(s))
    assert u.reg_read(UC_ARM_REG_R3) == 0x0c

    # 2. Knob colour & Page 3 IR header icon
    blk, out = data, data + 0x40
    u.mem_write(blk, b"\x00" + struct.pack("<I", 555) + bytes(16))
    call("nam_bcat_rec", regs=((UC_ARM_REG_R0, 2), (UC_ARM_REG_R1, out), (UC_ARM_REG_R3, blk)))
    assert seen["bcat"] == 0x0c
    call("nam_ir_hdr", regs=((UC_ARM_REG_R0, 0x13), (UC_ARM_REG_R1, out), (UC_ARM_REG_R5, blk)))
    assert seen["cat"] == 0x10

    u.mem_write(blk, b"\x00" + struct.pack("<I", 42) + bytes(16))
    call("nam_bcat_rec", regs=((UC_ARM_REG_R0, 2), (UC_ARM_REG_R1, out), (UC_ARM_REG_R3, blk)))
    assert seen["bcat"] == 2
    call("nam_ir_hdr", regs=((UC_ARM_REG_R0, 0x13), (UC_ARM_REG_R1, out), (UC_ARM_REG_R5, blk)))
    assert seen["cat"] == 0x13

    # 3. Formatter (Model & High Cut)
    p_model, p_hicut, p_other = data + 0x100, data + 0x140, data + 0x180
    val, buf = data + 0x200, data + 0x240
    u.mem_write(p_model, struct.pack("<8I", 3, 0, 0x3b1, 3, 7, _f2u(0.0), _f2u(1000.0), _f2u(1.0)))
    u.mem_write(p_hicut, struct.pack("<8I", 3, 0, 0x5b5, 3, 10, _f2u(0.0), _f2u(1.0), _f2u(1.0)))
    u.mem_write(p_other, struct.pack("<8I", 3, 0, 0x5b5, 3, 5, _f2u(0.0), _f2u(1.0), _f2u(0.5)))

    def fmt(pva, v, buf_len=9, is_e3=1):
        u.mem_write(val, struct.pack("<II", 3, _f2u(v)))
        u.mem_write(buf, b"X" * 16)
        call("nam_format",
             regs=((UC_ARM_REG_R0, 0x1234), (UC_ARM_REG_R1, pva), (UC_ARM_REG_R2, val), (UC_ARM_REG_R3, buf)),
             stk=struct.pack("<II", buf_len, is_e3))
        return u.reg_read(UC_ARM_REG_R0), bytes(u.mem_read(buf, 16)).split(b"\0", 1)[0].decode("ascii")

    for v, want in ((-1.0, "Empty"), (0.0, "Empty"), (0.99, "Empty"), (1.0, "1"), (1.9, "1"),
                    (10.0, "10"), (105.7, "105"), (128.0, "128"), (129.0, "Empty"), (1000.0, "Empty")):
        assert fmt(p_model, v) == (0, want)
    assert fmt(p_model, 0.0, buf_len=4) == (0, "Emp")

    for step in range(101):
        want = "Off" if step >= 100 else (lambda khz10: f"{khz10 // 10}.{khz10 % 10}kHz")(round(10 * 2.0 * (10.0 ** (step / 99))))
        assert fmt(p_hicut, step / 100.0) == (0, want)
    assert fmt(p_hicut, -0.2) == (0, "2.0kHz")
    assert fmt(p_hicut, 1.5) == (0, "Off")
    assert fmt(p_other, 0.5)[0] == 0x77 and seen["fmt_stock"] == (0x1234, p_other, val, buf)
    assert fmt(p_model, 4.0, is_e3=0)[0] == 0x77

    # 4. Slider normalization
    def slider(pva, v, flag=1):
        u.mem_write(val, struct.pack("<II", 3, _f2u(v)))
        call("nam_slider_pos", regs=((UC_ARM_REG_R0, pva), (UC_ARM_REG_R1, val), (UC_ARM_REG_R2, flag)))
        return _u2f(u.reg_read(UC_ARM_REG_R0))

    assert round(slider(p_model, 0.0), 4) == 0.0
    assert round(slider(p_model, 1.0), 4) == 0.0
    assert round(slider(p_model, 64.5), 4) == round(63 / 127, 4)
    assert round(slider(p_model, 128.0), 4) == 1.0
    assert round(slider(p_model, 129.0), 4) == 0.0
    assert round(slider(p_other, 0.5), 4) == 0.5 and seen["sl_stock"] == (p_other, val, 1)


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_dsp_meter_emulation():
    pytest.importorskip("unicorn")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
        UC_ARM_REG_SP, UC_ARM_REG_LR,
    )

    at = 0x28e46244
    code, sym = m4asm.assemble_module(str(M4_DIR / "dsp_meter_xl.s"))
    stack, ret = 0x2001f000, 0x30000000
    dsp_ptr, dsp, table, objs = 0x2844c5e8, 0x20010000, 0x20016000, 0x20017000
    view, fb = 0x20018000, 0x20019000
    stubs = {
        0x28dc5938: "EDIT_STOCK", 0x28dc7f10: "BROWSER_STOCK", 0x28e0db88: "DSP_LOCK", 0x28e0dba0: "DSP_UNLOCK",
        0x28e2ad40: "WLOCK", 0x28e2adf0: "WUNLOCK", 0x100017e8: "FILL", 0x28e2b008: "T_INIT", 0x28e2af00: "T_POS",
        0x28e2ade8: "T_ANCHOR", 0x28e2ae40: "T_FONT", 0x28e2ae78: "T_COLOUR", 0x28e2adc8: "T_SETTEXT",
        0x28e2ae88: "T_VIS", 0x28e2aef0: "T_ERASE", 0x28e2ae38: "T_DRAW", 0x28df62bc: "LEVEL", 0x28e151f4: "LIST_LEN",
        0x28e07324: "ITEM", 0x28e07e70: "COST", 0x28e25c70: "GET_VALUE", 0x28d99534: "NAME_FIT",
    }
    settings = {}
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x28d00000, 0x200000), (0x28100000, 0x100000), (0x28400000, 0x100000), (0x20000000, 0x20000),
                       (0x10000000, 0x10000), (ret, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(at, code)
    for a in stubs:
        u.mem_write(a, b"\x70\x47")
    u.mem_write(ret, b"\x00\xbf")
    calls = []

    def hook(uc, addr, size, _):
        name = stubs.get(addr)
        if name:
            calls.append((name, *[uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]))
            if name in ("EDIT_STOCK", "BROWSER_STOCK"):
                uc.reg_write(UC_ARM_REG_R0, 0x77)
            if name == "GET_VALUE":
                sid, out = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
                if sid in settings:
                    uc.mem_write(out + 4, struct.pack("<I", settings[sid]))
                uc.reg_write(UC_ARM_REG_R0, 0 if sid in settings else 0xfffffffd)

    u.hook_add(UC_HOOK_CODE, hook, begin=0x10000000, end=0x28efffff)

    def call(fn, *args):
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, ret | 1)
        calls.clear()
        u.emu_start((at + sym[fn]) | 1, ret, count=2000000)
        return u.reg_read(UC_ARM_REG_R0)

    def read_s(vals):
        settings.clear()
        settings.update(vals)
        call("dm_read_settings")
        settings.clear()
        return u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)

    assert read_s({}) == (0, 0)
    assert read_s({0xe4: 1, 0xe3: 1}) == (1, 2)
    assert read_s({0xe4: 0, 0xe5: 1}) == (2, 0)
    assert read_s({0xe4: 7, 0xe3: 3, 0xe5: 1}) == (2, 0)

    # Preset name fit shrinks by 53 px when Total On, untouched when Off
    call("dm_name_fit", 0x1111, 0x2222, 3, 250 - 12)
    assert [c[1:5] for c in calls if c[0] == "NAME_FIT"] == [(0x1111, 0x2222, 3, 250 - 12 - 53)]
    settings[0xe4] = 1
    call("dm_name_fit", 0x1111, 0x2222, 3, 250 - 12)
    settings.clear()
    assert [c[1:5] for c in calls if c[0] == "NAME_FIT"] == [(0x1111, 0x2222, 3, 250 - 12)]

    # DSP block sum & Edit paint
    u.mem_write(dsp_ptr, struct.pack("<I", dsp))
    u.mem_write(dsp + 0x4400, struct.pack("<I", table))
    for i in range(16):
        u.mem_write(dsp + 0x54 * i + 0x14, struct.pack("<I", 0xff))
    for i, (h, cost) in enumerate(((3, 1234), (5, 750), (9, 2049))):
        obj = objs + 0x100 * i
        u.mem_write(dsp + 0x54 * i + 0x14, struct.pack("<I", h))
        u.mem_write(table + 4 * h + 0x24, struct.pack("<I", obj))
        u.mem_write(obj + 5, b"\x01")
        u.mem_write(obj + 0x44, struct.pack("<I", cost))
    assert call("dm_blocks_total") == 40
    assert [c[0] for c in calls] == ["DSP_LOCK", "DSP_UNLOCK"]

    for k in range(8):
        u.mem_write(view + 0x4a4 + 0x24 * k, struct.pack("<I", 0x67) + b"\0" * 0x20)
    u.mem_write(view + 0x4a4, struct.pack("<I", 0x100))
    u.mem_write(view + 0x4a4 + 0xc, struct.pack("<5I", 41, 0xa5, 24, 24, 0))
    u.mem_write(view + 0x4a4 + 0x1d, b"\x01")
    assert call("dm_edit_paint", fb, view) == 0x77
    assert calls[0][:3] == ("EDIT_STOCK", fb, view)
    fills = [c for c in calls if c[0] == "FILL"]
    assert len(fills) > 10 and {c[1] for c in fills} == {fb}

    # Digits
    buf = 0x2001e000
    end = call("dm_digits", 75, buf)
    assert bytes(u.mem_read(buf, end - buf)) == b"75"
    end = call("dm_digits", 1234, buf)
    assert bytes(u.mem_read(buf, end - buf)) == b"999"


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_vs_guard_emulation():
    pytest.importorskip("unicorn")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR

    at = 0x28e48000
    code, sym = m4asm.assemble_module(str(M4_DIR / "vs_guard_xl.s"))
    stack, ret = 0x2001f000, 0x30000000
    rec106 = 0x28461654 + 106 * 40
    rec107 = 0x28461654 + 107 * 40
    rec108 = 0x28461654 + 108 * 40
    dirty = 0x2846164d
    usb_fn, reset_fn, mlock, munlock = 0x28df00dc, 0x28e26754, 0x28e2ae80, 0x28e2aef8

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x28d00000, 0x200000), (0x28400000, 0x100000), (0x20000000, 0x20000), (ret, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(at, code)
    for stub in (usb_fn, reset_fn, mlock, munlock):
        u.mem_write(stub, b"\x70\x47")
    u.mem_write(ret, b"\x00\xbf")

    def hook(uc, addr, size, _):
        if addr == usb_fn:
            # Simulate HX Edit clobbering containers 106, 107 & 108 back to float 1.0f
            for rec in (rec106, rec107, rec108):
                uc.mem_write(rec + 8, struct.pack("<II", 3, 0x3f800000))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif addr == reset_fn:
            for rec in (rec106, rec107, rec108):
                uc.mem_write(rec + 8, struct.pack("<II", 3, 0x3f800000))

    u.hook_add(UC_HOOK_CODE, hook, begin=0x28d00000, end=0x28efffff)

    def call(fn, r0=0):
        u.reg_write(UC_ARM_REG_R0, r0)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, ret | 1)
        u.emu_start((at + sym[fn]) | 1, ret, count=20000)
        return u.reg_read(UC_ARM_REG_R0)

    # Set all three containers (106 = BPM/TapColor, 107 = DSP, 108 = Footswitches+) to ints
    u.mem_write(rec106 + 8, struct.pack("<II", 2, 0x6231))
    u.mem_write(rec107 + 8, struct.pack("<II", 2, 0x110))
    u.mem_write(rec108 + 8, struct.pack("<II", 2, 0x201))
    u.mem_write(dirty, b"\x00")
    assert call("vg_usb") == 0
    assert struct.unpack("<II", u.mem_read(rec106 + 8, 8)) == (2, 0x6231)
    assert struct.unpack("<II", u.mem_read(rec107 + 8, 8)) == (2, 0x110)
    assert struct.unpack("<II", u.mem_read(rec108 + 8, 8)) == (2, 0x201)
    assert u.mem_read(dirty, 1) == b"\x01"

    # Tick notes values; external clobber of all three is restored on next tick
    u.mem_write(dirty, b"\x00")
    call("vg_tick")
    for rec in (rec106, rec107, rec108):
        u.mem_write(rec + 8, struct.pack("<II", 3, 0x3f800000))
    call("vg_tick")
    assert struct.unpack("<II", u.mem_read(rec106 + 8, 8)) == (2, 0x6231)
    assert struct.unpack("<II", u.mem_read(rec107 + 8, 8)) == (2, 0x110)
    assert struct.unpack("<II", u.mem_read(rec108 + 8, 8)) == (2, 0x201)
    assert u.mem_read(dirty, 1) == b"\x01"

    # Menu reset clears all three containers and does NOT restore them on subsequent ticks
    call("vg_menu_reset")
    call("vg_tick")
    for rec in (rec106, rec107, rec108):
        assert struct.unpack("<II", u.mem_read(rec + 8, 8)) == (3, 0x3f800000)


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_bpm_emulation():
    pytest.importorskip("unicorn")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_SP, UC_ARM_REG_LR,
    )

    at = 0x28e49000
    code, sym = m4asm.assemble_module(str(M4_DIR / "bpm_xl.s"))
    stack, ret = 0x2001f000, 0x30000000
    fs_funcs = 0x28128d6c
    stubs = {
        0x28dccb98: "HOME_CTOR", 0x28dcc98c: "HOME_PAINT", 0x28e25504: "STORE_WRITE",
        0x28e25c70: "GET_VALUE", 0x28dbb630: "REPAINT", 0x28da93ac: "CLOCK",
        0x28d994cc: "EXTRNL", 0x28d9bc68: "LEDSEND_CONT", 0x28dbb308: "TAP_LED_SET",
        0x28e2ad40: "WLOCK", 0x28e2adf0: "WUNLOCK",
        0x28e2b008: "T_INIT", 0x28e2af00: "T_POS", 0x28e2ade8: "T_ANCHOR",
        0x28e2ae40: "T_FONT", 0x28e2ae78: "T_COLOUR", 0x28e2adc8: "T_SETTEXT",
        0x28e2ae88: "T_VIS", 0x28e2aef0: "T_ERASE", 0x28e2ae38: "T_DRAW",
        0x28e2aea0: "R_INIT", 0x28e2afd0: "R_ANCHOR", 0x28e2aeb8: "R_POS",
        0x28e2aed0: "R_SIZE", 0x28e2ad90: "R_COLOUR", 0x28e2afc0: "R_VIS",
        0x28e2ad98: "R_ERASE", 0x28e2ae10: "R_DRAW",
    }
    st = {"sel": 1, "g": 0.0, "p": 120.0, "ext": 0, "tap_led": 0, "virt": {}, "calls": [], "ledsend": None}

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x28d00000, 0x200000), (0x28100000, 0x100000), (0x20000000, 0x20000),
                       (ret, 0x1000), (0xe000e000, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(0xe000ed88, struct.pack("<I", 0x00f00000))  # enable VFP CP10/CP11
    u.mem_write(at, code)
    for a in stubs:
        u.mem_write(a, b"\x70\x47")
    # LEDSEND_CONT pops the lr that bpm_ledsend pushed (`pop {pc}`)
    u.mem_write(0x28d9bc68, b"\x00\xbd")
    u.mem_write(ret, b"\x00\xbf")

    def hook(uc, addr, size, _):
        name = stubs.get(addr)
        if not name:
            return
        r0, r1, r2, r3 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        st["calls"].append((name, r0, r1, r2, r3))
        if name == "GET_VALUE":
            if r0 == 14:
                uc.mem_write(r1 + 4, struct.pack("<I", st["sel"]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            elif r0 == 15:
                uc.mem_write(r1 + 4, struct.pack("<f", st["g"]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            elif r0 == 16:
                uc.mem_write(r1 + 4, struct.pack("<f", st["p"]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            elif r0 == 26:
                uc.mem_write(r1 + 4, struct.pack("<I", st["tap_led"]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            elif r0 in st["virt"]:
                uc.mem_write(r1 + 4, struct.pack("<I", st["virt"][r0]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0xfffffffd)
        elif name == "EXTRNL":
            uc.reg_write(UC_ARM_REG_R0, st["ext"])
        elif name == "HOME_PAINT":
            uc.reg_write(UC_ARM_REG_R0, 0x55)
        elif name == "LEDSEND_CONT":
            st["ledsend"] = (r0, r1, r3)

    u.hook_add(UC_HOOK_CODE, hook, begin=0x28d00000, end=0x28efffff)

    def call(fn, *args):
        st["calls"].clear()
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, ret | 1)
        u.emu_start((at + sym[fn]) | 1, ret, count=500000)
        return u.reg_read(UC_ARM_REG_R0)

    def fmt(font=5):
        call("bpm_format", font)
        return bytes(u.mem_read(at + sym["bpm_text"], 16)).split(b"\0", 1)[0].decode("ascii")

    # 1. Tempo formatting & beat period calculation
    assert fmt(5) == "120"
    assert struct.unpack("<I", u.mem_read(at + sym["bpm_data"] + 16, 4))[0] == 500
    st["p"] = 99.5
    assert fmt(5) == "100"
    st["p"] = 60.4
    assert fmt(5) == "60"
    st["sel"], st["g"] = 2, 141.6
    assert fmt(5) == "142"
    st["ext"] = 1
    assert fmt(5) == "142 X"
    assert fmt(4) == "142"  # font 4 (35 Bold) is digit-only
    st["ext"], st["g"] = 0, 0.0
    assert fmt(5) == "--"
    assert fmt(4) == ""

    # 2. Construct & paint (hidden before SHOW_MS, drawn after SHOW_MS)
    st["sel"], st["p"] = 1, 120.0
    call("bpm_ctor_wrap", 0x20011000)
    assert any(c[0] == "T_INIT" for c in st["calls"])
    assert sum(1 for c in st["calls"] if c[0] == "R_INIT") == 8

    assert call("bpm_paint_wrap", 0x20012000, 0x20011000) == 0x55
    assert not any(c[0] == "T_ERASE" for c in st["calls"])  # before SHOW_MS

    u.mem_write(at + sym["bpm_data"] + 8, struct.pack("<I", 1000))  # reach SHOW_MS
    assert call("bpm_paint_wrap", 0x20012000, 0x20011000) == 0x55
    assert any(c[0] == "T_ERASE" for c in st["calls"])
    assert any(c[0] == "T_DRAW" for c in st["calls"])
    assert any(c[0] == "R_DRAW" for c in st["calls"])

    # 3. Settings write triggers XL list-B repaint (1, 0) for IDs 14..16 only
    call("bpm_store_wrap", 16, 0x20013000, 1)
    assert [(c[0], c[1], c[2]) for c in st["calls"] if c[0] in ("STORE_WRITE", "REPAINT")] == [
        ("STORE_WRITE", 16, 0x20013000), ("REPAINT", 1, 0),
    ]
    call("bpm_store_wrap", 20, 0x20013000, 1)
    assert [c[0] for c in st["calls"] if c[0] == "REPAINT"] == []

    # 4. Tap Tempo LED read override + LED 7 ring tracking & darkening when Tap LED setting is Off
    out_buf = 0x20014000
    st["tap_led"] = 0
    call("bpm_tapled_wrap", 26, out_buf)
    assert struct.unpack("<I", u.mem_read(out_buf + 4, 4))[0] == 1
    assert u.mem_read(at + sym["bpm_data"] + 6, 1) == b"\x00"

    u.mem_write(fs_funcs + 7 * 2, b"\x01")  # XL slot 7 = TAP
    call("bpm_ledsend", 7, 0x00ff0000)
    assert u.mem_read(at + sym["bpm_rings"] + 7, 1) == b"\x01"
    assert st["ledsend"] == (7, 0, 0x281ca1cc)  # physical ring darkened while Tap LED is Off

    # 5. Displays > Tap LED Color (vid 0xd4): fixed colours, Rainbow, Random, and BPM Color = Tempo
    st["tap_led"] = 1
    st["virt"][0xd4] = 6  # Blue
    call("bpm_tap_led_beat", 7, 0xc00300ff)
    tap_set = [c for c in st["calls"] if c[0] == "TAP_LED_SET"]
    assert len(tap_set) == 1 and tap_set[0][1] == 7
    assert (tap_set[0][2] >> 24) == 0xc0 and (tap_set[0][2] & 0xffffff) == 0xff3200  # Blue in 0xBBGGRR

    # BPM Color = Tempo (9) picks up the active Tap LED Color screen RGB (Blue = 0x0097e4)
    st["virt"][0xcf] = 9  # Tempo
    st["ext"] = 0
    call("bpm_paint_wrap", 0x20012000, 0x20011000)
    tcols = [c[2] for c in st["calls"] if c[0] == "T_COLOUR"]
    assert tcols and tcols[-1] == 0x0097e4

    # Rainbow (10): bpm_tap_led_beat advances step by step; bpm_tap_led_again repeats current step
    st["virt"][0xd4] = 10
    call("bpm_tap_led_beat", 7, 0xc00300ff)
    c1 = [c[2] for c in st["calls"] if c[0] == "TAP_LED_SET"][0]
    call("bpm_tap_led_again", 7, 0xc00300ff)
    c1_again = [c[2] for c in st["calls"] if c[0] == "TAP_LED_SET"][0]
    call("bpm_tap_led_beat", 7, 0xc00300ff)
    c2 = [c[2] for c in st["calls"] if c[0] == "TAP_LED_SET"][0]
    assert c1 == c1_again and c2 != c1 and (c2 >> 24) == 0xc0

    # Random (11): consecutive beats never repeat the same colour
    st["virt"][0xd4] = 11
    prev = None
    for _ in range(10):
        call("bpm_tap_led_beat", 7, 0xc00300ff)
        cur = [c[2] for c in st["calls"] if c[0] == "TAP_LED_SET"][0]
        assert (cur >> 24) == 0xc0 and cur != prev
        prev = cur


def test_snap_ui_assets():
    # 1. Whiten Play_Gray pixels (0xb4 -> pure white, black stays black)
    grey = snap_ui_assets.pack_rgb565(180, 182, 180)
    black = snap_ui_assets.pack_rgb565(0, 0, 0)
    mid = snap_ui_assets.pack_rgb565(90, 90, 90)
    out = struct.unpack("<3H", snap_ui_assets.whiten_pixels(struct.pack("<3H", grey, black, mid)))
    assert snap_ui_assets.unpack_rgb565(out[0]) == (255, 255, 255)
    assert snap_ui_assets.unpack_rgb565(out[1]) == (0, 0, 0)
    assert all(120 <= c <= 135 for c in snap_ui_assets.unpack_rgb565(out[2]))

    # 2. Tint red camera: red stroke -> target colour, white digit & black bg preserved
    red = snap_ui_assets.pack_rgb565(255, 0, 0)
    white = snap_ui_assets.pack_rgb565(255, 255, 255)
    tinted = struct.unpack("<3H", snap_ui_assets.tint_red_camera(struct.pack("<3H", red, white, black), 0x2995de))
    assert snap_ui_assets.unpack_rgb565(tinted[0]) == snap_ui_assets.unpack_rgb565(snap_ui_assets.pack_rgb565(0x29, 0x95, 0xde))
    assert tinted[1] == white
    assert tinted[2] == black

    # 3. 18x18 folded corner geometry (columns bottom-up)
    sz = snap_ui_assets.EAR_SIZE
    raw = snap_ui_assets.render_folded_corner(0xffff00, size=sz)
    assert len(raw) == sz * sz * 2
    px = struct.unpack(f"<{sz * sz}H", raw)
    at = lambda x, y: snap_ui_assets.unpack_rgb565(px[x * sz + (sz - 1 - y)])
    assert at(sz - 1, 0) == (0, 0, 0)      # top-right cut is black
    assert at(0, 10) == (0, 0, 0)          # left 1px crease is black
    assert at(5, sz - 1) == (0, 0, 0)      # bottom 1px crease is black
    assert at(9, 9) == (0, 0, 0)           # diagonal crease is black
    assert at(4, 13) == (255, 255, 0)      # flap interior is vivid yellow


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_snap_ui_emulation():
    pytest.importorskip("unicorn")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_SP, UC_ARM_REG_LR,
    )

    at = 0x28e4a000
    cam_base, ear_base = 581, 621
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "snap_ui.inc").write_text(f".equ SNAP_CAM_BASE, {cam_base}\n.equ SNAP_EAR_BASE, {ear_base}\n")
        code, sym = m4asm.assemble_module(str(M4_DIR / "snap_ui_xl.s"), include=(d,))

    stack, ret = 0x2001f000, 0x30000000
    mgr, cc, fs_ctrl = 0x20010000, 0x20012000, 0x20013000
    view, fb = 0x2812b5e8, 0x20014000
    stubs = {
        0x28d98c34: "SNAP_MANAGER", 0x28de958c: "SNAP_CURRENT", 0x28de8dbc: "SNAP_COLOUR_OF",
        0x28d98c24: "CC_GET", 0x28dec71c: "CC_VALUE", 0x28d98cb4: "FS_CTRL", 0x28e25c70: "GET_VALUE",
        0x28e2ad40: "WLOCK", 0x28e2adf0: "WUNLOCK",
        0x28e2af58: "IMG_INIT", 0x28e2ae50: "IMG_POS", 0x28e2ae18: "IMG_ANCHOR",
        0x28e2afa8: "IMG_VIS", 0x28e2ade0: "IMG_SET", 0x28e2ad70: "IMG_ERASE", 0x28e2b000: "IMG_DRAW",
    }
    st = {"cur": 0, "colours": [5, 8, 0, 1], "stomp_mode": 1, "snap_edits": 0, "calls": []}

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x28d00000, 0x200000), (0x28100000, 0x100000), (0x20000000, 0x20000), (ret, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(at, code)
    for a in stubs:
        u.mem_write(a, b"\x70\x47")
    u.mem_write(ret, b"\x00\xbf")

    def hook(uc, addr, size, _):
        name = stubs.get(addr)
        if not name:
            return
        r0, r1, r2, r3 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        st["calls"].append((name, r0, r1, r2, r3))
        if name == "SNAP_MANAGER":
            uc.reg_write(UC_ARM_REG_R0, mgr)
        elif name == "SNAP_CURRENT":
            uc.reg_write(UC_ARM_REG_R0, st["cur"])
        elif name == "SNAP_COLOUR_OF":
            uc.reg_write(UC_ARM_REG_R0, st["colours"][r1] if r1 < 4 else 0)
        elif name == "CC_GET":
            uc.reg_write(UC_ARM_REG_R0, cc)
        elif name == "CC_VALUE":
            val = uc.mem_read(r0 + 0x84 + 7 * r1 + r2, 1)[0]
            uc.reg_write(UC_ARM_REG_R0, val)
        elif name == "FS_CTRL":
            uc.reg_write(UC_ARM_REG_R0, fs_ctrl)
        elif name == "GET_VALUE":
            if r0 == 0x13:
                uc.mem_write(r1 + 4, struct.pack("<I", st["stomp_mode"]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            elif r0 == 0x49:
                uc.mem_write(r1 + 4, struct.pack("<I", st["snap_edits"]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0xfffffffd)
        elif name == "IMG_INIT":
            uc.mem_write(r0 + 0x20, struct.pack("<I", r1))
        elif name == "IMG_POS":
            uc.mem_write(r0 + 0x0c, struct.pack("<II", r1, r2))
            node = struct.unpack("<I", uc.mem_read(r0 + 0x20, 4))[0]
            if node:
                uc.mem_write(node + 0x24, b"\x01")
        elif name == "IMG_VIS":
            uc.mem_write(r0 + 0x1d, bytes([r1]))
            node = struct.unpack("<I", uc.mem_read(r0 + 0x20, 4))[0]
            if node:
                uc.mem_write(node + 0x24, b"\x01")
        elif name == "IMG_SET":
            uc.mem_write(r0, struct.pack("<I", r1))
            node = struct.unpack("<I", uc.mem_read(r0 + 0x20, 4))[0]
            if node:
                uc.mem_write(node + 0x24, b"\x01")
        elif name == "IMG_DRAW":
            node = struct.unpack("<I", uc.mem_read(r2 + 0x20, 4))[0]
            if node:
                uc.mem_write(node + 0x24, b"\x00")

    u.hook_add(UC_HOOK_CODE, hook, begin=0x28d00000, end=0x28efffff)

    def call(fn, *args):
        st["calls"].clear()
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, ret | 1)
        u.emu_start((at + sym[fn]) | 1, ret, count=500000)
        return u.reg_read(UC_ARM_REG_R0)

    # Configure 3 Command Center Snapshot switches across 4 snapshots in manager:
    #   FS1 (slot 6): fixed Snap 1 (3 in all snapshots)
    #   FS2 (slot 7): 2-snap cycle {Snap 1, Snap 2} (Snap 1->4, Snap 2->3, Snap 3->3, Snap 4->3)
    #   FS3 (slot 8): 3-snap cycle {Snap 1, Snap 2, Snap 3} (Snap 1->4, Snap 2->5, Snap 3->3, Snap 4->3)
    u.mem_write(mgr + 0xa02, bytes([3]))
    fs_table = {
        0: [(6, 3), (7, 4), (8, 4)],
        1: [(6, 3), (7, 3), (8, 5)],
        2: [(6, 3), (7, 3), (8, 3)],
        3: [(6, 3), (7, 3), (8, 3)],
    }
    for s, entries in fs_table.items():
        for idx, (slot, press) in enumerate(entries):
            base = mgr + 0x0c + 0x278 * s + 0x1e8 + 9 * idx
            u.mem_write(base, bytes([slot, 0, 0, press, 0, 0, 0, 0, 0]))

    def set_live_snap(s):
        st["cur"] = s
        for slot in (6, 7, 8):
            u.mem_write(cc + 0x74 + slot, bytes([15]))  # CC_SNAPSHOT
        for slot, press in fs_table[s]:
            u.mem_write(cc + 0x84 + 7 * slot + 2, bytes([press]))

    # 1. snap_press_hook: fixed stays stock; 2-snap and 3-snap cycles return active snapshot (cur + 3)
    set_live_snap(0)
    assert call("snap_press_hook", cc, 6, 2) == 3  # fixed Snap 1, active Snap 1
    assert call("snap_press_hook", cc, 7, 2) == 3  # 2-snap cycle (live Press=4 -> returns 3 LIT!)
    assert call("snap_press_hook", cc, 8, 2) == 3  # 3-snap cycle (live Press=4 -> returns 3 LIT!)

    set_live_snap(1)
    assert call("snap_press_hook", cc, 6, 2) == 3  # fixed Snap 1 stays dim on Snap 2
    assert call("snap_press_hook", cc, 7, 2) == 4  # 2-snap cycle (live Press=3 -> returns 4 LIT!)
    assert call("snap_press_hook", cc, 8, 2) == 4  # 3-snap cycle (live Press=5 -> returns 4 LIT!)

    set_live_snap(2)
    assert call("snap_press_hook", cc, 7, 2) == 3  # outside {1,2} cycle -> dim on next (Snap 1)
    assert call("snap_press_hook", cc, 8, 2) == 5  # inside {1,2,3} cycle -> returns 5 LIT!

    # 2. Constructor initializes 6 hidden folded-corner widgets
    call("snap_ui_ctor")
    assert sum(1 for c in st["calls"] if c[0] == "IMG_INIT") == 6
    assert sum(1 for c in st["calls"] if c[0] == "IMG_ANCHOR" and c[2] == 6) == 6
    assert sum(1 for c in st["calls"] if c[0] == "IMG_VIS" and c[2] == 0) == 6

    # Set up stock box widgets (visible, stock 6-switch positions) and Stomp mode (0)
    u.mem_write(fs_ctrl + 0x4d, b"\x00")
    xs = (3, 109, 215, 3, 109, 215)
    ys = (150, 150, 150, 74, 74, 74)
    for k in range(6):
        b = view + 0x60 + 0x24 * k
        u.mem_write(b + 0x0c, struct.pack("<II", xs[k], ys[k]))
        u.mem_write(b + 0x1d, b"\x01")
    u.mem_write(view + 0x14, struct.pack("<I", 416))  # stock Icon_Snapshot1

    # 3. Pre-paint + post-paint on Snap 1 (Yellow=5): camera tinted, FS2 & FS3 corners in Snap 2 colour (Blue=8)
    set_live_snap(0)
    call("snap_ui_before", fb, view)
    icon_sets = [(c[0], c[1], c[2]) for c in st["calls"] if c[0] == "IMG_SET" and c[1] == view + 0x14]
    assert icon_sets == [("IMG_SET", view + 0x14, cam_base + (5 - 1) * 4 + 0)]
    ears_base = at + sym["snap_ears"]
    ear1, ear2 = ears_base + 1 * 0x4c, ears_base + 2 * 0x4c
    assert struct.unpack("<II", u.mem_read(ear1 + 0x0c, 8)) == (109 + 102 - 18, 150)
    assert struct.unpack("<II", u.mem_read(ear2 + 0x0c, 8)) == (215 + 102 - 18, 150)
    assert struct.unpack("<I", u.mem_read(ear1, 4))[0] == ear_base + (8 - 1)
    assert struct.unpack("<I", u.mem_read(ear2, 4))[0] == ear_base + (8 - 1)
    assert u.mem_read(ears_base + 0x1d, 1) == b"\x00"  # FS1 fixed: hidden
    assert u.mem_read(ear1 + 0x1d, 1) == b"\x01"       # FS2 cycle: visible
    assert u.mem_read(ear2 + 0x1d, 1) == b"\x01"       # FS3 cycle: visible
    call("snap_ui_after", fb, view)
    drawn = [c[3] for c in st["calls"] if c[0] == "IMG_DRAW"]
    assert drawn == [ear1, ear2]

    # Idle frame: zero camera IMG_SET and zero ear redraws
    call("snap_ui_before", fb, view)
    assert not any(c[0] in ("IMG_SET", "IMG_ERASE") for c in st["calls"])
    call("snap_ui_after", fb, view)
    assert not any(c[0] == "IMG_DRAW" for c in st["calls"])

    # Dirty propagation: stock redrawing box 1 marks ear 1 dirty and redraws it
    u.mem_write(view + 0x138 + 1 * 0x28 + 0x24, b"\x01")
    call("snap_ui_before", fb, view)
    u.mem_write(view + 0x138 + 1 * 0x28 + 0x24, b"\x00")
    call("snap_ui_after", fb, view)
    assert [c[3] for c in st["calls"] if c[0] == "IMG_DRAW"] == [ear1]

    # Switch to Snap 3 (Auto colour 0) with Snapshot Edits = Discard (1): restores stock Icon_Snapshot3Red (79),
    # FS3's next snapshot is Snap 1 (Yellow=5), FS2's box shows Snap 1 so its next is Snap 2 (Blue=8)
    st["snap_edits"] = 1
    set_live_snap(2)
    call("snap_ui_before", fb, view)
    assert struct.unpack("<I", u.mem_read(view + 0x14, 4))[0] == 79
    assert struct.unpack("<I", u.mem_read(ear2, 4))[0] == ear_base + (5 - 1)
    assert struct.unpack("<I", u.mem_read(ear1, 4))[0] == ear_base + (8 - 1)

    # Switch to Snapshot mode (mode=2): hides all corners and marks box nodes dirty
    u.mem_write(fs_ctrl + 0x4d, b"\x02")
    call("snap_ui_before", fb, view)
    assert u.mem_read(ear1 + 0x1d, 1) == b"\x00"
    assert u.mem_read(ear2 + 0x1d, 1) == b"\x00"
    assert u.mem_read(view + 0x138 + 1 * 0x28 + 0x24, 1) == b"\x01"
    assert u.mem_read(view + 0x138 + 2 * 0x28 + 0x24, 1) == b"\x01"

    # 4-Switch Stomp mode (GET_VALUE(0x13) == 0): uses 121 px box width
    u.mem_write(fs_ctrl + 0x4d, b"\x00")
    st["stomp_mode"] = 0
    call("snap_ui_before", fb, view)
    assert struct.unpack("<II", u.mem_read(ear1 + 0x0c, 8)) == (109 + 121 - 18, 150)


@pytest.mark.skipif(not _has_clang_or_cache(), reason="clang and HX_M4_CACHE unavailable")
def test_fs_plus_emulation():
    pytest.importorskip("unicorn")
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_S0,
    )

    at = 0x28e4b000
    code, sym = m4asm.assemble_module(str(M4_DIR / "fs_plus_xl.s"))
    stack, ret = 0x2001f000, 0x30000000
    view, fb = 0x2812b5e8, 0x20014000
    fs_obj, getter_obj, assign_obj, ctrl_obj, mgr_obj, tone_obj = (
        0x20010000, 0x20010400, 0x20010800, 0x20011000, 0x20012800, 0x20012c00,
    )
    ev_buf, str_buf = 0x20013000, 0x20013100

    stubs = {
        0x28dd9c0c: "STOCK_HANDLER",
        0x28d98c0c: "GETTER", 0x28d98c14: "ASSIGN", 0x28d98c1c: "CONTROLLERS",
        0x28d98c34: "SNAP_MANAGER", 0x28d98cb4: "FS_CTRL", 0x28d95248: "TONE",
        0x28df6284: "PRESET_GET", 0x28df6338: "PRESET_SET",
        0x28de958c: "SNAP_CURRENT", 0x28de8dcc: "SNAP_SELECT",
        0x28de40d0: "CC_SET", 0x28e0a824: "BYPASS_OF", 0x28e0aa8c: "PARAM_GET",
        0x28e15514: "BLOCK_CAT", 0x28e162bc: "BLOCK_INFO",
        0x28ded7c0: "IS_LOOPER", 0x28ded7d0: "IS_SHUF_LOOPER", 0x28de05ac: "MOMENTARY",
        0x28e25c70: "GET_VALUE", 0x28dbb630: "REPAINT",
        0x28dadf08: "LP_ITOA", 0x28dc9510: "LP_KNOB_LABEL",
        0x28e2ae80: "CTRL_LOCK", 0x28e2aef8: "CTRL_UNLOCK", 0x28e2afb8: "MEMSET",
        0x28e2ad40: "WLOCK", 0x28e2adf0: "WUNLOCK",
        0x28e2aea0: "R_INIT", 0x28e2afd0: "R_ANCHOR", 0x28e2aeb8: "R_POS",
        0x28e2aed0: "R_SIZE", 0x28e2ad90: "R_COLOUR", 0x28e2afc0: "R_VIS",
        0x28e2ad98: "R_ERASE", 0x28e2ae10: "R_DRAW",
    }
    st = {
        "settings": {0xd1: 0, 0xd2: 0, 0xd3: 2, 0x13: 1},  # MODE=Stock, VFS=On, Hold=0.6s, 6-Switch
        "preset": 10, "snap": 1, "bypass": {3: 1}, "cat": {3: 8},  # block 3 = Delay (green), bypassed
        "momentary": {}, "looper": set(), "calls": [], "stock_events": [], "cc_sets": [],
        "rects": {}, "label_arg": None,
    }

    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x28d00000, 0x200000), (0x28100000, 0x100000), (0x20000000, 0x20000),
                       (ret, 0x1000), (0xe000e000, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(0xe000ed88, struct.pack("<I", 0x00f00000))  # enable VFP CP10/CP11
    u.mem_write(at, code)
    for a in stubs:
        u.mem_write(a, b"\x70\x47")
    # STOCK_HANDLER is jumped to past `push.w {r4-r9, lr}` so pop those registers to return cleanly
    u.mem_write(0x28dd9c0c, bytes.fromhex("bde8f083"))  # pop.w {r4-r9, pc}
    u.mem_write(ret, b"\x00\xbf")

    def hook(uc, addr, size, _):
        name = stubs.get(addr)
        if not name:
            return
        r0, r1, r2, r3 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        st["calls"].append((name, r0, r1, r2, r3))
        if name == "STOCK_HANDLER":
            ev_kind = uc.mem_read(r0, 1)[0]
            ev_key = uc.mem_read(r0 + 1, 1)[0]
            ev_type = struct.unpack("<I", uc.mem_read(r0 + 4, 4))[0]
            st["stock_events"].append((ev_kind, ev_key, ev_type))
        elif name == "GETTER":
            uc.reg_write(UC_ARM_REG_R0, getter_obj)
        elif name == "ASSIGN":
            uc.reg_write(UC_ARM_REG_R0, assign_obj)
        elif name == "CONTROLLERS":
            uc.reg_write(UC_ARM_REG_R0, ctrl_obj)
        elif name == "SNAP_MANAGER":
            uc.reg_write(UC_ARM_REG_R0, mgr_obj)
        elif name == "FS_CTRL":
            uc.reg_write(UC_ARM_REG_R0, fs_obj)
        elif name == "TONE":
            uc.reg_write(UC_ARM_REG_R0, tone_obj)
        elif name == "PRESET_GET":
            uc.mem_write(r1, struct.pack("<I", st["preset"]))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "PRESET_SET":
            st["preset"] = r1
        elif name == "SNAP_CURRENT":
            uc.reg_write(UC_ARM_REG_R0, st["snap"])
        elif name == "SNAP_SELECT":
            st["snap"] = r1
        elif name == "CC_SET":
            fval = _u2f(r3)
            st["cc_sets"].append((r1, r2, fval))
            # Toggle bypassed block on CC 20 if present
            if r2 == 20:
                st["bypass"][3] = 0 if fval > 0.5 else 1
        elif name == "BYPASS_OF":
            uc.mem_write(r2, bytes([st["bypass"].get(r1, 0)]))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "BLOCK_CAT":
            uc.mem_write(r3, bytes([st["cat"].get(r1, 4)]))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "BLOCK_INFO":
            uc.mem_write(r2 + 1, struct.pack("<H", 1 if r1 in st["looper"] else 0))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "IS_LOOPER":
            uc.reg_write(UC_ARM_REG_R0, 1 if r0 == 1 else 0)
        elif name == "IS_SHUF_LOOPER":
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "MOMENTARY":
            uc.reg_write(UC_ARM_REG_R0, 1 if st["momentary"].get(r1) else 0)
        elif name == "GET_VALUE":
            if r0 in st["settings"]:
                uc.mem_write(r1 + 4, struct.pack("<I", st["settings"][r0]))
                uc.reg_write(UC_ARM_REG_R0, 0)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0xfffffffd)
        elif name == "MEMSET":
            uc.mem_write(r0, bytes([r1 & 0xff]) * r2)
        elif name == "LP_ITOA":
            s = f"{r0}".encode("ascii") + b"\0"
            uc.mem_write(r1, s)
        elif name == "LP_KNOB_LABEL":
            st["label_arg"] = bytes(uc.mem_read(r1, 16)).split(b"\0", 1)[0].decode("ascii")
        elif name == "R_INIT":
            uc.mem_write(r0 + 0x18, struct.pack("<I", r1))
            st["rects"][r0] = {"node": r1, "vis": 0, "col": 0, "x": 0, "y": 0, "w": 0, "h": 0}
        elif name == "R_POS":
            st["rects"][r0]["x"], st["rects"][r0]["y"] = r1, r2
            uc.mem_write(st["rects"][r0]["node"] + 0x24, b"\x01")
        elif name == "R_SIZE":
            st["rects"][r0]["w"], st["rects"][r0]["h"] = r1, r2
            uc.mem_write(st["rects"][r0]["node"] + 0x24, b"\x01")
        elif name == "R_COLOUR":
            st["rects"][r0]["col"] = r1
            uc.mem_write(st["rects"][r0]["node"] + 0x24, b"\x01")
        elif name == "R_VIS":
            st["rects"][r0]["vis"] = r1
            uc.mem_write(st["rects"][r0]["node"] + 0x24, b"\x01")
        elif name == "R_DRAW":
            node = st["rects"][r2]["node"]
            uc.mem_write(node + 0x24, b"\x00")

    u.hook_add(UC_HOOK_CODE, hook, begin=0x28d00000, end=0x28efffff)

    # Initialize empty assignment linked lists for slots 0..5, all Stomp function (2), and empty 64 controller nodes
    for k in range(6):
        head = assign_obj + 0x20 + 0x20 * k
        u.mem_write(head, struct.pack("<I", head))
        u.mem_write(getter_obj + 4 + 2 * k, bytes([2, 0]))
    for i in range(64):
        u.mem_write(ctrl_obj + 0xdc + i * 0x48 + 0x44, b"\x40")  # unused sentinel

    def set_cc_node(idx, kind, cc, block_idx):
        n = ctrl_obj + 0xdc + idx * 0x48
        u.mem_write(n, b"\0" * 0x48)
        u.mem_write(n + 0x10, bytes([0xb]))            # MIDI_CC_KIND
        u.mem_write(n + 0x14, struct.pack("<I", cc))
        u.mem_write(n + 0x28, bytes([kind]))           # 2 = bypass, 0 = param
        u.mem_write(n + 0x2c, struct.pack("<I", block_idx))
        u.mem_write(n + 0x44, b"\x00")                 # active

    def call(fn, *args, extra_regs=None):
        st["calls"].clear()
        st["stock_events"].clear()
        st["cc_sets"].clear()
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        if extra_regs:
            for r, v in extra_regs.items():
                u.reg_write(r, v)
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, ret | 1)
        u.emu_start((at + sym[fn]) | 1, ret, count=500000)
        return u.reg_read(UC_ARM_REG_R0)

    def send_ev(key, ev_type, kind=1):
        u.mem_write(ev_buf, struct.pack("<BBHI", kind, key, 0, ev_type))
        call("fs_event_entry", ev_buf, fs_obj)

    # 1. MODE Switch = Stock (0) passes slot 6 (0x17) straight to stock; TAP (0x18) always passes to stock
    u.mem_write(fs_obj + 0x4d, b"\x00")  # Stomp mode
    send_ev(0x17, 1)
    assert st["stock_events"] == [(1, 0x17, 1)]
    send_ev(0x18, 1)
    assert st["stock_events"] == [(1, 0x18, 1)]

    # 2. MODE Switch = Preset +/- (1): real hardware order PRESS -> RELEASE -> CLICK (wrap 127->0)
    #    and PRESS -> HOLD -> RELEASE (wrap 0->127); stock never sees any of these events
    st["settings"][0xd1] = 1
    st["preset"] = 127
    send_ev(0x17, 1)
    assert st["stock_events"] == []
    send_ev(0x17, 2)  # Release before Click: swallowed, pending kept!
    assert st["stock_events"] == []
    send_ev(0x17, 3)  # Click -> Preset Up (127 -> 0)
    assert st["preset"] == 0 and st["stock_events"] == []
    send_ev(0x17, 1)
    send_ev(0x17, 5)  # Hold -> Preset Down (0 -> 127)
    assert st["preset"] == 127 and st["stock_events"] == []
    send_ev(0x17, 2)  # Trailing Release after Hold: swallowed and cleared!
    assert st["stock_events"] == []

    # 3. MODE Switch = Snap +/- (2): Click = Snap Up (wrap 3->0), Hold = Snap Down (wrap 0->3)
    st["settings"][0xd1] = 2
    st["snap"] = 3
    send_ev(0x17, 1)
    send_ev(0x17, 2)
    send_ev(0x17, 3)
    assert st["snap"] == 0
    send_ev(0x17, 1)
    send_ev(0x17, 5)
    send_ev(0x17, 2)
    assert st["snap"] == 3
    # Non-Stomp mode leaves MODE switch stock
    u.mem_write(fs_obj + 0x4d, b"\x02")
    send_ev(0x17, 1)
    assert st["stock_events"] == [(1, 0x17, 1)]
    u.mem_write(fs_obj + 0x4d, b"\x00")

    # 4. Virtual FS9..FS14 on FS1..FS6 Hold:
    #    - FS2 (key 0x12, CC 21) has NO assignment -> Press goes straight to stock (zero latency!)
    send_ev(0x12, 1)
    assert st["stock_events"] == [(1, 0x12, 1)]

    #    - Assign Delay block 3 bypass to FS9 (CC 20 -> FS1 = key 0x11)
    set_cc_node(0, 2, 20, 3)
    send_ev(0x11, 1)
    assert st["stock_events"] == []  # deferred while waiting for Click vs Hold
    send_ev(0x11, 2)                 # Release before Click swallowed
    assert st["stock_events"] == []
    send_ev(0x11, 3)                 # Click -> replays Press + Release to stock
    assert st["stock_events"] == [(1, 0x11, 1), (1, 0x11, 2)]

    #    - Hold on FS1 toggles CC 20 ON (1.0f), then next Hold toggles OFF (0.0f) + repaints
    u.mem_write(fs_obj + 0x82 + 0, b"\x01")
    send_ev(0x11, 1)
    send_ev(0x11, 5)
    assert st["cc_sets"] == [(0xb, 20, 1.0)]
    assert any(c[:3] == ("REPAINT", 1, 0) for c in st["calls"])
    assert u.mem_read(fs_obj + 0x82 + 0, 1) == b"\x00"  # touch-hold assign popup suppressed
    send_ev(0x11, 2)
    assert st["stock_events"] == []
    send_ev(0x11, 1)
    send_ev(0x11, 5)
    assert st["cc_sets"] == [(0xb, 20, 0.0)]
    send_ev(0x11, 2)
    assert st["stock_events"] == []

    #    - Virtual FS = Off (1) passes FS1 Press straight to stock
    st["settings"][0xd2] = 1
    send_ev(0x11, 1)
    assert st["stock_events"] == [(1, 0x11, 1)]
    st["settings"][0xd2] = 0

    # 5. Hold Time comparison (fs_hold_cmp): 0.4s (setting 0) for keys 0x11..0x18 (r4), stock r8 for other keys
    st["settings"][0xd3] = 0  # 0.4s -> 399999 us
    send_ev(0x12, 1)          # refreshes fs_hold_us to 399999
    r0_after = call("fs_hold_cmp", 390000, 0, 0, 0, extra_regs={
        UC_ARM_REG_R4: 0x11, UC_ARM_REG_R7: 10000, UC_ARM_REG_R8: 1000000,
    })
    assert r0_after == 400000
    assert struct.unpack("<I", u.mem_read(at + sym["fs_hold_us"], 4))[0] == 399999

    # 6. FS9..FS14 naming (fs_itoa), Controller Assign first step (fs_ctrl_first), FootswIn label
    for cc, want in ((20, "FS9"), (25, "FS14"), (19, "19"), (26, "26")):
        u.mem_write(str_buf, b"CC" + b"\0" * 14)
        call("fs_itoa", cc, str_buf + 2)
        got = bytes(u.mem_read(str_buf, 16)).split(b"\0", 1)[0].decode("ascii")
        assert got == (want if cc in range(20, 26) else f"CC{want}")

    call("fs_ctrl_first", 0, 0xb, 0, 0)
    assert u.reg_read(UC_ARM_REG_R2) == 20
    call("fs_ctrl_first", 0, 0x2, 0, 0)
    assert u.reg_read(UC_ARM_REG_R2) == 0

    # fs_label_redraw reads [r5 + 0x14], fs_label_refresh reads [r4 + 0x14]
    node_va = 0x20013200
    u.mem_write(str_buf, b"MIDI In\0")
    u.mem_write(node_va + 0x14, struct.pack("<I", 20))
    st["label_arg"] = None
    call("fs_label_redraw", 0x1000, str_buf, 0, 0, extra_regs={UC_ARM_REG_R5: node_va})
    assert st["label_arg"] == "FootswIn"
    u.mem_write(node_va + 0x14, struct.pack("<I", 19))
    call("fs_label_refresh", 0x1000, str_buf, 0, 0, extra_regs={UC_ARM_REG_R4: node_va})
    assert st["label_arg"] == "MIDI In"

    # 7. Home View virtual FS ON/OFF indicator bars (fs_ui_ctor / fs_ui_before / fs_ui_after)
    call("fs_ui_ctor")
    assert sum(1 for c in st["calls"] if c[0] == "R_INIT") == 18  # 6 boxes * 3 layers
    xs = (3, 109, 215, 3, 109, 215)
    ys = (150, 150, 150, 74, 74, 74)
    for k in range(6):
        b = view + 0x60 + 0x24 * k
        u.mem_write(b + 0x0c, struct.pack("<II", xs[k], ys[k]))
        u.mem_write(b + 0x1d, b"\x01")

    # FS1 has CC 20 -> Delay (0x00ff00), currently bypassed (OFF -> inner fill 0x181818)
    st["bypass"][3] = 1
    call("fs_ui_before", fb, view)
    bars_base = at + sym["fs_bars"]
    b0_l0, b0_l1, b0_l2 = bars_base, bars_base + 0x44, bars_base + 0x88
    assert st["rects"][b0_l0]["vis"] == 1 and st["rects"][b0_l0]["col"] == 0
    assert st["rects"][b0_l1]["vis"] == 1 and st["rects"][b0_l1]["col"] == 0x00ff00
    assert st["rects"][b0_l2]["vis"] == 1 and st["rects"][b0_l2]["col"] == 0x181818
    assert st["rects"][bars_base + 3 * 0x44]["vis"] == 0  # FS2 has no virtual FS -> hidden
    call("fs_ui_after", fb, view)
    assert [c[3] for c in st["calls"] if c[0] == "R_DRAW"] == [b0_l0, b0_l1, b0_l2]

    # Engage Delay (bypass=0 -> ON): inner fill switches to bright green 0x00ff00
    st["bypass"][3] = 0
    call("fs_ui_before", fb, view)
    assert st["rects"][b0_l2]["col"] == 0x00ff00
    call("fs_ui_after", fb, view)
    assert [c[3] for c in st["calls"] if c[0] == "R_DRAW"] == [b0_l0, b0_l1, b0_l2]

    # Idle frame: zero redraws
    call("fs_ui_before", fb, view)
    call("fs_ui_after", fb, view)
    assert not any(c[0] == "R_DRAW" for c in st["calls"])

    # Virtual FS = Off hides bar and marks FS1 box nodes dirty
    st["settings"][0xd2] = 1
    call("fs_ui_before", fb, view)
    assert st["rects"][b0_l1]["vis"] == 0
    assert u.mem_read(view + 0x138 + 0x24, 1) == b"\x01"



