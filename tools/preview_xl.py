#!/usr/bin/env python3
"""preview_xl.py - Render pixel-accurate 320x240 HX Stomp XL screen previews on PC.

Executes the ACTUAL compiled ARM Cortex-M4 code from a built .hxf (HOME_CTOR stub,
HOME_PAINT stub with bpm_xl.s + snap_ui_xl.s, snap_press_hook, and stock 0x28dca0d4)
inside Unicorn, wired to a 320x240 framebuffer using the REAL Entry 7 / Entry 8
RGB565 images from the .hxf. Only font glyphs (which live in masked chip ROM) use
an equivalent sans-serif system font.

usage:
  python3 tools/preview_xl.py build/HX_Stomp_XL_v3.80.0_NAM_A2_Lite.hxf \
      [--stock /path/to/stock.hxf] [--out build/preview] [--scale 3]
"""
import argparse
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import image_store as ist
import patch_amp as pa
import snap_ui_assets

W, H = 320, 240
VIEW = 0x2812b5e8
HOME_CTOR_CALL = 0x28d99834
HOME_PAINT_LIT = 0x28d99a44
SNAP_PRESS_SITE = 0x28dcc324

# Line 6 ROM font IDs -> (pixel size, bold, top_pad) calibrated to real XL cap heights:
#   1 = 21 Reg (~15 px cap), 2 = 28 Bold (~20 px), 4 = 35 Bold (~25 px), 5 = 41 Lite (~29 px)
FONT_SPECS = {
    0: (14, False, 1),
    1: (20, False, 2),   # 21 Regular (box labels & BPM S)
    2: (27, True,  2),   # 28 Bold (BPM M)
    3: (26, False, 2),   # 28 Lite
    4: (34, True,  2),   # 35 Bold (preset number & BPM XL)
    5: (38, False, 3),   # 41 Lite (preset name & default BPM L)
}

_FONT_CACHE = {}


def get_font(font_id):
    if font_id in _FONT_CACHE:
        return _FONT_CACHE[font_id]
    size, bold, _ = FONT_SPECS.get(font_id, (18, False, 2))
    candidates = (
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc")
        if bold else
        ("/System/Library/Fonts/Supplemental/Arial Narrow.ttf",
         "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/System/Library/Fonts/Helvetica.ttc")
    )
    font = None
    for path in candidates:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size, index=1 if (bold and path.endswith(".ttc")) else 0)
                break
            except OSError:
                pass
    if font is None:
        font = ImageFont.load_default()
    _FONT_CACHE[font_id] = font
    return font


def decode_bl_target(code_bytes, site_va):
    hw1, hw2 = struct.unpack("<2H", code_bytes)
    s = (hw1 >> 10) & 1
    imm10 = hw1 & 0x3ff
    j1 = (hw2 >> 13) & 1
    j2 = (hw2 >> 11) & 1
    imm11 = hw2 & 0x7ff
    i1 = 1 ^ (j1 ^ s)
    i2 = 1 ^ (j2 ^ s)
    off = (s << 24) | (i1 << 23) | (i2 << 22) | (imm10 << 12) | (imm11 << 1)
    if s:
        off -= 1 << 25
    return (site_va + 4 + off) & 0xffffffff


def entry_image_pil(e7, e8, img_id):
    im = ist.image_at(e7, e8, img_id)
    w, h = im.width, im.height
    raw = e8[im.offset:im.offset + im.length]
    vals = struct.unpack(f"<{w * h}H", raw)
    pil = Image.new("RGB", (w, h))
    px = pil.load()
    for x in range(w):
        col_off = x * h
        for y_top in range(h):
            px[x, y_top] = snap_ui_assets.unpack_rgb565(vals[col_off + (h - 1 - y_top)])
    return pil


class XLScreenEmulator:
    """Runs real ARM Cortex-M4 code from a built XL .hxf against a 320x240 PIL framebuffer."""

    def __init__(self, hxf_path):
        raw, _ = pa.load_l6ia_from_any(hxf_path)
        self.e0 = pa.get_entry_swapped(raw, 0)
        self.e7 = pa.get_entry_swapped(raw, 7)
        self.e8 = pa.get_entry_swapped(raw, 8)
        self.segs = pa._parse_e0_segments(self.e0)
        self.names = [n.decode() for n in ist.names(self.e7)]
        self.name_to_id = {n: i for i, n in enumerate(self.names)}
        self._img_cache = {}

        base_va = self.segs[6][3]
        code_len = self.segs[6][2]
        code = self._vread(base_va, code_len)

        self.ctor_va = decode_bl_target(self._vread(HOME_CTOR_CALL, 4), HOME_CTOR_CALL)
        self.paint_va = struct.unpack("<I", self._vread(HOME_PAINT_LIT, 4))[0] & ~1
        self.press_hook_va = decode_bl_target(self._vread(SNAP_PRESS_SITE, 4), SNAP_PRESS_SITE)

        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        map_start = base_va & ~0xfff
        map_size = ((base_va + code_len + 0x2000) & ~0xfff) - map_start
        self.uc.mem_map(map_start, map_size)
        self.uc.mem_write(base_va, code)
        self.uc.mem_map(0x28100000, 0x100000)   # VIEW + globals
        self.uc.mem_map(0x28400000, 0x100000)   # DSP model pointer + settings store
        self.uc.mem_map(0x10000000, 0x10000)    # ROM FILL veneer
        self.uc.mem_map(0x20000000, 0x20000)    # stack + mock structs
        self.uc.mem_map(0x30000000, 0x1000)     # STOP sentinel
        self.uc.mem_map(0xe000e000, 0x1000)     # SCB / CPACR
        self.uc.mem_write(0xe000ed88, struct.pack("<I", 0x00f00000))  # enable FPU

        self.edit_paint_va = struct.unpack("<I", self._vread(0x28d99a38, 4))[0] & ~1

        self.STOP = 0x30000000
        self.STACK = 0x2001f000
        self.MGR = 0x20010000
        self.CC = 0x20012000
        self.FS_CTRL = 0x20013000
        self.FB_PTR = 0x20014000
        self.CONTROLLERS = 0x20018000
        self.TONE = 0x2001a000
        self.uc.mem_write(self.STOP, b"\x00\xbf")
        # Clear 64 controller nodes to unused (0x40 at +0x44)
        for i in range(64):
            self.uc.mem_write(self.CONTROLLERS + 0xdc + i * 0x48 + 0x44, b"\x40")

        self.fb = Image.new("RGB", (W, H), (0, 0, 0))
        self.draw = ImageDraw.Draw(self.fb)
        self.text_widgets = {}
        self.rect_widgets = {}
        self.img_widgets = {}

        # Dynamic state controllable per scene
        self.cur_snap = 0
        self.snap_colours = [5, 8, 1, 2]  # Yellow, Blue, White, Red
        self.stomp_mode = 1               # 1 = 6 Switches (102 px), 0 = 4 Switches (121 px)
        self.fs_mode = 0                  # 0 = Stomp, 2 = Snapshot
        self.snap_edits = 1               # 1 = Discard (red stock icon when Auto)
        self.bpm = 120.0
        self.bpm_font = 1                 # L (41 Lite)
        self.bpm_color = 0                # White
        self.bpm_dot = 0                  # Left
        self.bpm_dot_lit = True
        self.tap_color = 0                # Red
        self.vfs_on = 0                   # 0 = On
        self.hold_time = 2                # 0.6 s
        self.vfs_blocks = {}              # block_idx -> (cat, bypassed)

        self._install_stubs()

    def _vread(self, va, n):
        o = pa._e0_vaddr_to_foff(self.segs, va, n)
        return bytes(self.e0[o:o + n])

    def _get_img(self, img_id):
        if img_id not in self._img_cache:
            self._img_cache[img_id] = entry_image_pil(self.e7, self.e8, img_id)
        return self._img_cache[img_id]

    def _install_stubs(self):
        self.stubs = {
            0x28d98c34: "SNAP_MANAGER",
            0x28de958c: "SNAP_CURRENT",
            0x28de8dbc: "SNAP_COLOUR_OF",
            0x28d98c24: "CC_GET",
            0x28dec71c: "CC_VALUE",
            0x28d98cb4: "FS_CTRL",
            0x28d98c1c: "CONTROLLERS",
            0x28d95248: "TONE",
            0x28e15514: "BLOCK_CAT",
            0x28e0a824: "BYPASS_OF",
            0x28e2ae80: "CTRL_LOCK",
            0x28e2aef8: "CTRL_UNLOCK",
            0x28e25c70: "GET_VALUE",
            0x28d994cc: "EXTRNL",
            0x28df6284: "PRESET_CUR",
            0x28dd5f04: "PRESET_NUM_STR",
            0x28e2ad40: "WLOCK",
            0x28e2adf0: "WUNLOCK",
            # Image widget veneers
            0x28e2af58: "IMG_INIT",
            0x28e2ae50: "IMG_POS",
            0x28e2ae18: "IMG_ANCHOR",
            0x28e2afa8: "IMG_VIS",
            0x28e2ade0: "IMG_SET",
            0x28e2ad70: "IMG_ERASE",
            0x28e2b000: "IMG_DRAW",
            # Text widget veneers
            0x28e2b008: "T_INIT",
            0x28e2b040: "T_BUF",
            0x28e2af00: "T_POS",
            0x28e2ade8: "T_ANCHOR",
            0x28e2ae40: "T_FONT",
            0x28e2ae78: "T_COLOUR",
            0x28e2adc8: "T_SETTEXT",
            0x28e2ae88: "T_VIS",
            0x28e2aef0: "T_ERASE",
            0x28e2ae38: "T_DRAW",
            0x28e2adb0: "T_DRAW_BG",
            # Rect widget veneers
            0x28e2aea0: "R_INIT",
            0x28e2afd0: "R_ANCHOR",
            0x28e2aeb8: "R_POS",
            0x28e2aed0: "R_SIZE",
            0x28e2ad90: "R_COLOUR",
            0x28e2afc0: "R_VIS",
            0x28e2ad98: "R_ERASE",
            0x28e2ae10: "R_DRAW",
            # Misc ROM helpers
            0x28e2afb8: "MEMSET",
            # Edit View / DSP meter hooks
            0x28dc5938: "EDIT_STOCK",
            0x28e0db88: "DSP_LOCK",
            0x28e0dba0: "DSP_UNLOCK",
            0x100017e8: "ROM_FILL",
        }
        for a in self.stubs:
            self.uc.mem_write(a, b"\x70\x47")
        self.uc.hook_add(UC_HOOK_CODE, self._hook, begin=0x10000000, end=0x28e60000)

    def _mark_node(self, node, dirty=1):
        if node:
            self.uc.mem_write(node + 0x24, bytes([dirty]))

    def _is_dirty(self, node):
        return bool(node and self.uc.mem_read(node + 0x24, 1)[0])

    def _hook(self, uc, addr, size, _):
        name = self.stubs.get(addr)
        if not name:
            return
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        r3 = uc.reg_read(UC_ARM_REG_R3)

        if name == "MEMSET":
            uc.mem_write(r0, bytes([r1 & 0xff]) * r2)
        elif name == "ROM_FILL":
            sp = uc.reg_read(UC_ARM_REG_SP)
            fh, col = struct.unpack("<II", uc.mem_read(sp, 8))
            rgb = ((col >> 16) & 0xff, (col >> 8) & 0xff, col & 0xff)
            x0, y0 = r1, H - (r2 + fh)
            self.draw.rectangle([x0, y0, x0 + r3 - 1, y0 + fh - 1], fill=rgb)
        elif name == "EDIT_STOCK":
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name in ("DSP_LOCK", "DSP_UNLOCK"):
            pass
        elif name == "SNAP_MANAGER":
            uc.reg_write(UC_ARM_REG_R0, self.MGR)
        elif name == "SNAP_CURRENT":
            uc.reg_write(UC_ARM_REG_R0, self.cur_snap)
        elif name == "SNAP_COLOUR_OF":
            uc.reg_write(UC_ARM_REG_R0, self.snap_colours[r1] if r1 < 4 else 0)
        elif name == "CC_GET":
            uc.reg_write(UC_ARM_REG_R0, self.CC)
        elif name == "CC_VALUE":
            uc.reg_write(UC_ARM_REG_R0, uc.mem_read(r0 + 0x84 + 7 * r1 + r2, 1)[0])
        elif name == "FS_CTRL":
            uc.mem_write(self.FS_CTRL + 0x4d, bytes([self.fs_mode]))
            uc.reg_write(UC_ARM_REG_R0, self.FS_CTRL)
        elif name == "CONTROLLERS":
            uc.reg_write(UC_ARM_REG_R0, self.CONTROLLERS)
        elif name == "TONE":
            uc.reg_write(UC_ARM_REG_R0, self.TONE)
        elif name == "BLOCK_CAT":
            cat = self.vfs_blocks.get(r1, (4, 0))[0]
            uc.mem_write(r3, bytes([cat]))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "BYPASS_OF":
            byp = self.vfs_blocks.get(r1, (4, 0))[1]
            uc.mem_write(r2, bytes([byp]))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name in ("CTRL_LOCK", "CTRL_UNLOCK"):
            pass
        elif name == "EXTRNL":
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "PRESET_CUR":
            uc.mem_write(r1, struct.pack("<I", 0))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif name == "PRESET_NUM_STR":
            s_va = 0x20015000
            uc.mem_write(s_va, b"01A\0")
            uc.reg_write(UC_ARM_REG_R0, s_va)
        elif name == "GET_VALUE":
            vals = {
                0x13: ("u", self.stomp_mode),
                0x49: ("u", self.snap_edits),
                14: ("u", 1),
                15: ("f", self.bpm),
                16: ("f", self.bpm),
                0xce: ("u", self.bpm_font),
                0xcf: ("u", self.bpm_color),
                0xd0: ("u", self.bpm_dot),
                0xd2: ("u", self.vfs_on),
                0xd3: ("u", self.hold_time),
                0xd4: ("u", self.tap_color),
            }
            if r0 in vals:
                kind, val = vals[r0]
                uc.mem_write(r1 + 4, struct.pack("<f" if kind == "f" else "<I", val))
                uc.reg_write(UC_ARM_REG_R0, 0)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0xfffffffd)
        # --- Image widgets ---
        elif name == "IMG_INIT":
            uc.mem_write(r0 + 0x20, struct.pack("<I", r1))
            self.img_widgets[r0] = {"node": r1, "anchor": 6, "vis": 0, "x": 0, "y": 0, "id": 0, "prev": None}
        elif name == "IMG_POS":
            uc.mem_write(r0 + 0x0c, struct.pack("<II", r1, r2))
            w = self.img_widgets.setdefault(r0, {"node": 0, "anchor": 6, "vis": 0, "id": 0, "prev": None})
            w["x"], w["y"] = r1, r2
            self._mark_node(struct.unpack("<I", uc.mem_read(r0 + 0x20, 4))[0])
        elif name == "IMG_ANCHOR":
            self.img_widgets.setdefault(r0, {"node": 0, "vis": 0, "x": 0, "y": 0, "id": 0, "prev": None})["anchor"] = r1
        elif name == "IMG_VIS":
            uc.mem_write(r0 + 0x1d, bytes([r1]))
            self.img_widgets.setdefault(r0, {"node": 0, "anchor": 6, "x": 0, "y": 0, "id": 0, "prev": None})["vis"] = r1
            self._mark_node(struct.unpack("<I", uc.mem_read(r0 + 0x20, 4))[0])
        elif name == "IMG_SET":
            uc.mem_write(r0, struct.pack("<I", r1))
            self.img_widgets.setdefault(r0, {"node": 0, "anchor": 6, "vis": 0, "x": 0, "y": 0, "prev": None})["id"] = r1
            self._mark_node(struct.unpack("<I", uc.mem_read(r0 + 0x20, 4))[0])
        elif name == "IMG_ERASE":
            w = self.img_widgets.get(r2)
            node = struct.unpack("<I", uc.mem_read(r2 + 0x20, 4))[0]
            if w and self._is_dirty(node) and w.get("prev"):
                x0, y0, x1, y1 = w["prev"]
                self.draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(0, 0, 0))
                w["prev"] = None
        elif name == "IMG_DRAW":
            w = self.img_widgets.get(r2)
            node = struct.unpack("<I", uc.mem_read(r2 + 0x20, 4))[0]
            if w and self._is_dirty(node):
                if uc.mem_read(r2 + 0x1d, 1)[0]:
                    img_id = struct.unpack("<I", uc.mem_read(r2, 4))[0]
                    x, y = struct.unpack("<II", uc.mem_read(r2 + 0x0c, 8))
                    pil = self._get_img(img_id)
                    top = H - y
                    self.fb.paste(pil, (x, top))
                    w["prev"] = (x, top, x + pil.width, top + pil.height)
                self._mark_node(node, 0)
        # --- Rect widgets ---
        elif name == "R_INIT":
            uc.mem_write(r0 + 0x18, struct.pack("<I", r1))
            self.rect_widgets[r0] = {"node": r1, "x": 0, "y": 0, "w": 0, "h": 0, "col": 0, "vis": 0, "prev": None}
        elif name == "R_ANCHOR":
            self.rect_widgets.setdefault(r0, {"node": 0})["anchor"] = r1
        elif name == "R_POS":
            w = self.rect_widgets.setdefault(r0, {"node": 0})
            w["x"], w["y"] = r1, r2
            self._mark_node(w["node"])
        elif name == "R_SIZE":
            w = self.rect_widgets.setdefault(r0, {"node": 0})
            w["w"], w["h"] = r1, r2
            self._mark_node(w["node"])
        elif name == "R_COLOUR":
            w = self.rect_widgets.setdefault(r0, {"node": 0})
            w["col"] = r1 & 0xffffff
            self._mark_node(w["node"])
        elif name == "R_VIS":
            w = self.rect_widgets.setdefault(r0, {"node": 0})
            w["vis"] = r1
            self._mark_node(w["node"])
        elif name == "R_ERASE":
            w = self.rect_widgets.get(r2)
            if w and self._is_dirty(w["node"]) and w.get("prev"):
                x0, y0, x1, y1 = w["prev"]
                self.draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(0, 0, 0))
                w["prev"] = None
        elif name == "R_DRAW":
            w = self.rect_widgets.get(r2)
            if w and self._is_dirty(w["node"]):
                if w.get("vis") and w.get("w") and w.get("h"):
                    x0, y0 = w["x"], H - w["y"]
                    c = w["col"]
                    rgb = ((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff)
                    self.draw.rectangle([x0, y0, x0 + w["w"] - 1, y0 + w["h"] - 1], fill=rgb)
                    w["prev"] = (x0, y0, x0 + w["w"], y0 + w["h"])
                self._mark_node(w["node"], 0)
        # --- Text widgets ---
        elif name == "T_INIT":
            uc.mem_write(r0 + 0x2c, struct.pack("<I", r1))
            self.text_widgets[r0] = {"node": r1, "x": 0, "y": 0, "font": 1, "col": 0xffffff,
                                     "anchor": 6, "vis": 0, "text": "", "prev": None}
        elif name == "T_BUF":
            self.text_widgets.setdefault(r0, {"node": 0})["buf"] = r1
        elif name == "T_POS":
            w = self.text_widgets.setdefault(r0, {"node": 0})
            w["x"], w["y"] = r1, r2
            self._mark_node(w["node"])
        elif name == "T_ANCHOR":
            self.text_widgets.setdefault(r0, {"node": 0})["anchor"] = r1
        elif name == "T_FONT":
            self.text_widgets.setdefault(r0, {"node": 0})["font"] = r1
        elif name == "T_COLOUR":
            w = self.text_widgets.setdefault(r0, {"node": 0})
            w["col"] = r1 & 0xffffff
            self._mark_node(w["node"])
        elif name == "T_SETTEXT":
            raw_s = bytes(uc.mem_read(r1, min(r2, 40))).split(b"\0", 1)[0]
            w = self.text_widgets.setdefault(r0, {"node": 0})
            w["text"] = raw_s.decode("latin1", errors="replace")
            self._mark_node(w["node"])
        elif name == "T_VIS":
            w = self.text_widgets.setdefault(r0, {"node": 0})
            w["vis"] = r1
            self._mark_node(w["node"])
        elif name == "T_ERASE":
            w = self.text_widgets.get(r2)
            if w and self._is_dirty(w["node"]) and w.get("prev"):
                # Don't erase box texts onto black (stock T_DRAW_BG leaves box underneath)
                if not (VIEW + 0x228 <= r2 < VIEW + 0x840):
                    x0, y0, x1, y1 = w["prev"]
                    self.draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(0, 0, 0))
                w["prev"] = None
        elif name in ("T_DRAW", "T_DRAW_BG"):
            w = self.text_widgets.get(r2)
            if w and self._is_dirty(w["node"]):
                if w.get("vis") and w.get("text"):
                    font = get_font(w["font"])
                    top_pad = FONT_SPECS.get(w["font"], (18, False, 2))[2]
                    txt = w["text"]
                    bbox = self.draw.textbbox((0, 0), txt, font=font)
                    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                    x, y_top = w["x"], H - w["y"]
                    if w["anchor"] == 7:      # top-center
                        dx = x - tw // 2 - bbox[0]
                        dy = y_top + top_pad - bbox[1]
                    elif w["anchor"] == 4:    # center
                        dx = x - tw // 2 - bbox[0]
                        dy = y_top - th // 2 - bbox[1]
                    else:                     # top-left (6)
                        dx = x - bbox[0]
                        dy = y_top + top_pad - bbox[1]
                    c = w["col"]
                    rgb = ((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff)
                    self.draw.text((dx, dy), txt, font=font, fill=rgb)
                    w["prev"] = (max(0, dx + bbox[0] - 1), max(0, dy + bbox[1] - 1),
                                 min(W, dx + bbox[2] + 1), min(H, dy + bbox[3] + 1))
                self._mark_node(w["node"], 0)

    def _call(self, va, *args):
        for reg, val in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            self.uc.reg_write(reg, val)
        self.uc.reg_write(UC_ARM_REG_SP, self.STACK)
        self.uc.reg_write(UC_ARM_REG_LR, self.STOP | 1)
        self.uc.emu_start(va | 1, self.STOP, count=2_000_000)
        return self.uc.reg_read(UC_ARM_REG_R0)

    def boot_main_view(self, preset_num="01A", preset_name="NAM Crunch Lead"):
        """Run the actual patched HOME_CTOR stub (initializes stock widgets, bpm_xl, snap_ui_xl)."""
        self._call(self.ctor_va, VIEW)
        # Fast-forward bpm_data.ms past SHOW_MS (1000 ms) so BPM text & dot render immediately
        # Find bpm_data in cave by scanning for bpm_data initial pattern (0x01010000 at +4)
        base_va = self.segs[6][3]
        code_len = self.segs[6][2]
        cave = bytes(self.uc.mem_read(base_va + code_len - 0x4000, 0x4000))
        pat = struct.pack("<II", 0, 0x01010000)
        idx = cave.find(pat)
        if idx >= 0:
            bpm_data_va = base_va + code_len - 0x4000 + idx
            self.uc.mem_write(bpm_data_va + 8, struct.pack("<I", 1500))
            self.uc.mem_write(bpm_data_va + 4, bytes([1 if self.bpm_dot_lit else 0]))
        # Set preset number & name text widgets
        self.text_widgets[VIEW + 0xa70]["text"] = preset_num
        self._mark_node(self.text_widgets[VIEW + 0xa70]["node"])
        self.text_widgets[VIEW + 0xacc]["text"] = preset_name
        self._mark_node(self.text_widgets[VIEW + 0xacc]["node"])

    def configure_switches(self, fs_entries_by_snap, live_snap, boxes):
        """Populate SNAP_MANAGER, Command Center, and stock box widgets (using real snap_press_hook + 0x28dca0d4)."""
        self.cur_snap = live_snap
        # Write SNAP_MANAGER footswitch entries across all 4 snapshots
        n_sw = len(fs_entries_by_snap[0])
        self.uc.mem_write(self.MGR + 0xa02, bytes([n_sw]))
        for s in range(4):
            for idx, (slot, press) in enumerate(fs_entries_by_snap[s]):
                addr = self.MGR + 0x0c + 0x278 * s + 0x1e8 + 9 * idx
                self.uc.mem_write(addr, bytes([slot, 0, 0, press, 0, 0, 0, 0, 0]))
        # Write live Command Center command types & parameters
        self.uc.mem_write(self.CC + 0x74, bytes(16))
        for slot, press in fs_entries_by_snap[live_snap]:
            self.uc.mem_write(self.CC + 0x74 + slot, bytes([15]))  # CC_SNAPSHOT
            self.uc.mem_write(self.CC + 0x84 + 7 * slot + 2, bytes([press]))

        # Configure the 6 box widgets (k=0..5)
        xs = (3, 109, 215, 3, 109, 215) if self.stomp_mode == 1 else (3, 71, 196, 3, 71, 196)
        ys = (150, 150, 150, 74, 74, 74)
        for k, spec in enumerate(boxes):
            box_va = VIEW + 0x60 + 0x24 * k
            t1_va = VIEW + 0x228 + 0x30 * k
            t2_va = VIEW + 0x4a0 + 0x30 * k
            bx, by = xs[k], ys[k]
            bw = 102 if self.stomp_mode == 1 else 121
            self.uc.mem_write(box_va + 0x0c, struct.pack("<II", bx, by))
            self.uc.mem_write(box_va + 0x1d, b"\x01")
            w = self.img_widgets[box_va]
            w["x"], w["y"], w["vis"] = bx, by, 1

            if spec["kind"] == "snap_cc":
                # Run REAL snap_press_hook(CC, slot=6+k, 2) to decide which snapshot is shown!
                shown_val = self._call(self.press_hook_va, self.CC, 6 + k, 2)
                snap_idx = shown_val - 3
                is_lit = 1 if snap_idx == live_snap else 0
                col = self.snap_colours[snap_idx]
                # Run REAL stock SCREEN_PAL (0x28de02f8) and box chooser (0x28dca0d4)!
                rgb = self._call(0x28de02f8, 0x20015200, col, is_lit)
                out_col = 0x20015300
                img_id = self._call(0x28dca0d4, VIEW, rgb, out_col)
                txt_col = struct.unpack("<I", self.uc.mem_read(out_col, 4))[0]
                lines = spec["names"][snap_idx]
            else:
                img_id = self.name_to_id[spec["img"]]
                txt_col = spec.get("txt_col", 0xffffff)
                lines = spec["lines"]

            self.uc.mem_write(box_va, struct.pack("<I", img_id))
            w["id"] = img_id
            self._mark_node(struct.unpack("<I", self.uc.mem_read(box_va + 0x20, 4))[0])

            # Place 1 or 2 centered lines on the box
            cx = bx + bw // 2
            t1, t2 = self.text_widgets[t1_va], self.text_widgets[t2_va]
            t1["col"] = t2["col"] = txt_col
            t1["font"] = t2["font"] = 1
            t1["anchor"] = t2["anchor"] = 7
            if len(lines) == 1:
                t1["x"], t1["y"], t1["text"], t1["vis"] = cx, by - 25, lines[0], 1
                t2["text"], t2["vis"] = "", 0
            else:
                t1["x"], t1["y"], t1["text"], t1["vis"] = cx, by - 14, lines[0], 1
                t2["x"], t2["y"], t2["text"], t2["vis"] = cx, by - 38, lines[1], 1
            self._mark_node(t1["node"])
            self._mark_node(t2["node"])

    def set_virtual_fs(self, assignments):
        """Register Virtual FS9..FS14 bypass assignments: list of (fs_idx 0..5, block_idx, cat, bypassed)."""
        for i in range(64):
            self.uc.mem_write(self.CONTROLLERS + 0xdc + i * 0x48 + 0x44, b"\x40")
        self.vfs_blocks.clear()
        for idx, (k, blk, cat, byp) in enumerate(assignments):
            n = self.CONTROLLERS + 0xdc + idx * 0x48
            self.uc.mem_write(n, b"\0" * 0x48)
            self.uc.mem_write(n + 0x10, bytes([0xb]))            # MIDI_CC_KIND
            self.uc.mem_write(n + 0x14, struct.pack("<I", 20 + k))
            self.uc.mem_write(n + 0x28, bytes([2]))              # bypass
            self.uc.mem_write(n + 0x2c, struct.pack("<I", blk))
            self.uc.mem_write(n + 0x44, b"\x00")
            self.vfs_blocks[blk] = (cat, byp)

    def paint(self):
        """Run the actual patched HOME_PAINT stub (bpm_before -> snap_ui_before -> fs_ui_before -> HOME_PAINT -> afters)."""
        self._call(self.paint_va, self.FB_PTR, VIEW)
        return self.fb.copy()

    def render_edit_view(self):
        """Render the Edit View using real XL binary coordinates (0x28dc5c88 + 0x28dc91a4) + Unicorn dm_edit_paint."""
        self.fb = Image.new("RGB", (W, H), (0, 0, 0))
        self.draw = ImageDraw.Draw(self.fb)

        # Top header (0x28dc5c88): Preset number (7, 234) font 2, Preset name (69, 234) font 3
        self.draw.text((7, 5), "01A", font=get_font(2), fill=(255, 255, 255))
        self.draw.text((69, 6), "NAM Crunch", font=get_font(3), fill=(255, 255, 255))

        # Signal flow Path A (0x28dc5c88): line x=19..301 at y=181 (y_top=59), h=2, #666666
        cy = H - 181  # 59
        self.draw.rectangle([19, cy - 1, 19 + 282 - 1, cy], fill=(0x66, 0x66, 0x66))

        # Input/Output dots (0x28dc5c88): centered at (10, 181) and (310, 181)
        io_icon = self._get_img(self.name_to_id["Block_InputOutput"])
        self.fb.paste(io_icon, (10 - io_icon.width // 2, cy - io_icon.height // 2))
        self.fb.paste(io_icon, (310 - io_icon.width // 2, cy - io_icon.height // 2))

        slots = [
            ("Block_Distortion",      620),    # TS808 (6%)
            ("Block_AmpPreampCabSel", 2275),   # NAM A2 Lite (23%, selected red Amp!)
            ("Block_IR",              510),    # User IR Cab (5%)
            ("Block_Mod",             440),    # CE-1 Chorus (4%)
            ("Block_Delay",           810),    # Deluxe Memory Man (8%)
            ("Block_Reverb",          890),    # Plate Reverb (9%)
            ("Block_None",            None),
            ("Block_None",            None),
        ]
        edit_view = 0x20016000
        dsp_ptr, dsp, table, objs = 0x2844c5e8, 0x20017000, 0x2001c000, 0x2001d000
        self.uc.mem_write(dsp_ptr, struct.pack("<I", dsp))
        self.uc.mem_write(dsp + 0x4400, struct.pack("<I", table))
        self.uc.mem_write(0x2812d3cc + 0x3f, bytes(8))  # single row
        for i in range(16):
            self.uc.mem_write(dsp + 0x54 * i + 0x14, struct.pack("<I", 0xff))

        # 8 block slots centered at x = 41 + 34*k, y = 181 (anchor 4 = center, matching 0x28dc5c88)
        for k, (icon_name, cost) in enumerate(slots):
            iid = self.name_to_id[icon_name]
            pil = self._get_img(iid)
            cx = 41 + 34 * k
            self.fb.paste(pil, (cx - pil.width // 2, cy - pil.height // 2))
            w_va = edit_view + 0x4a4 + 0x24 * k
            self.uc.mem_write(w_va, struct.pack("<I", 0x67 if cost is None else iid))
            self.uc.mem_write(w_va + 0x0c, struct.pack("<IIII", cx, 181, pil.width, pil.height))
            self.uc.mem_write(w_va + 0x1c, bytes([4, 1]))  # anchor=4 (center), visible=1
            if cost is not None:
                h_idx = k + 1
                obj = objs + 0x80 * k
                self.uc.mem_write(dsp + 0x54 * k + 0x14, struct.pack("<I", h_idx))
                self.uc.mem_write(table + 4 * h_idx + 0x24, struct.pack("<I", obj))
                self.uc.mem_write(obj + 5, b"\x01")
                self.uc.mem_write(obj + 0x44, struct.pack("<I", cost))

        # Run REAL compiled dm_edit_paint from the built .hxf! Draws per-block % + used/75 total!
        self._call(self.edit_paint_va, self.FB_PTR, edit_view)

        # Lower parameter panel (0x28dc91a4): pure black bg, #979797 divider at y=120 (y_top=120)
        self.draw.rectangle([0, 120, W - 1, 120], fill=(0x97, 0x97, 0x97))

        # Red Amp category header icon (Icon_Amp 28x21 centered at x=21, y_top=126) + IR block title at (44, 126)
        amp_icon = self._get_img(self.name_to_id["Icon_Amp"])
        self.fb.paste(amp_icon, (21 - amp_icon.width // 2, 126))
        self.draw.text((44, 124), "JCM800_Clean", font=get_font(3), fill=(255, 255, 255))

        # Page indicator bar (Page 3 of 4) on right of header row
        for p in range(4):
            px0 = 266 + p * 12
            self.draw.rectangle([px0, 134, px0 + 8, 138], fill=(255, 255, 255) if p == 2 else (72, 72, 76))

        # 3 parameter columns centered at x = 53, 160, 267 (exact 0x28dc91a4 coordinates, pure black bg)
        knobs = [
            (53,  "Model",    "5",      (5 - 1) / 127.0),
            (160, "Mid Freq", "650 Hz", 0.42),
            (267, "Q",        "1.4",    0.50),
        ]
        f_lbl = get_font(1)
        f_val = get_font(3)
        for cx, label, val, frac in knobs:
            # Parameter name (centered)
            bb = self.draw.textbbox((0, 0), label, font=f_lbl)
            self.draw.text((cx - (bb[2] - bb[0]) // 2 - bb[0], 160 - bb[1]), label, font=f_lbl, fill=(185, 185, 190))
            # Line 6 horizontal slider (red Amp fill on dark grey track, white thumb marker)
            sw = 88
            sx0, sx1 = cx - sw // 2, cx + sw // 2
            sy0, sy1 = 184, 194
            self.draw.rectangle([sx0, sy0, sx1, sy1], fill=(54, 54, 58))
            fill_x = sx0 + max(2, int(sw * frac))
            self.draw.rectangle([sx0, sy0, fill_x, sy1], fill=(224, 24, 24))
            self.draw.rectangle([max(sx0, fill_x - 1), sy0 - 1, min(sx1, fill_x + 1), sy1 + 1], fill=(255, 255, 255))
            # Parameter value (centered at y=35 -> y_top=205, font 3 white, exact 0x28dc91a4)
            vb = self.draw.textbbox((0, 0), val, font=f_val)
            self.draw.text((cx - (vb[2] - vb[0]) // 2 - vb[0], 205 - vb[1]), val, font=f_val, fill=(255, 255, 255))

        return self.fb.copy()


def build_asset_sheet(hxf_path, stock_path=None):
    """Render a crisp sheet of all 10 tinted cameras, 11 folded corners, and Stock vs Whitened Play_Gray."""
    raw, _ = pa.load_l6ia_from_any(hxf_path)
    e7, e8 = pa.get_entry_swapped(raw, 7), pa.get_entry_swapped(raw, 8)
    names = [n.decode() for n in ist.names(e7)]
    total_recs = struct.unpack_from("<I", e7, 0x18)[0]
    cam_base = total_recs - 51      # 40 tinted cameras + 11 folded corners
    ear_base = cam_base + 40

    sheet = Image.new("RGB", (680, 420), (18, 18, 22))
    dr = ImageDraw.Draw(sheet)
    f_hdr = get_font(1)
    f_sm = get_font(0)
    col_names = ("White", "Red", "DkOrg", "LtOrg", "Yellow", "Green", "Turq", "Blue", "Violet", "Pink")

    # Section 1: 10 tinted cameras (digits 1..4) + stock White & Red
    dr.text((12, 8), "Top-Right Snapshot Camera Icons (real Entry 8 RGB565, 1:1)", font=f_hdr, fill=(235, 235, 240))
    for ci, cname in enumerate(col_names):
        x = 12 + (ci % 5) * 132
        y = 36 + (ci // 5) * 66
        dr.text((x, y), f"{ci + 1}. {cname}", font=f_sm, fill=(180, 180, 190))
        cam1 = entry_image_pil(e7, e8, cam_base + ci * 4 + (ci % 4))
        cam_next = entry_image_pil(e7, e8, cam_base + ci * 4 + ((ci + 1) % 4))
        sheet.paste(cam1, (x, y + 18))
        sheet.paste(cam_next, (x + 56, y + 18))

    # Section 2: 11 folded corners (zoomed 2x = 36x36)
    y2 = 178
    dr.text((12, y2), "18x18 Folded Corners (2x zoom, 10 snapshot colours + Auto grey)", font=f_hdr, fill=(235, 235, 240))
    for i, cname in enumerate(col_names + ("Auto",)):
        x = 12 + i * 60
        ear = entry_image_pil(e7, e8, ear_base + i).resize((36, 36), Image.NEAREST)
        sheet.paste(ear, (x, y2 + 28))
        dr.text((x, y2 + 68), cname[:5], font=f_sm, fill=(180, 180, 190))

    # Section 3: Stock Play_Gray vs Modded Whitened Play_Gray (with black text + folded corner)
    y3 = 278
    dr.text((12, y3), "White Snapshot Box Comparison (Play_Gray 102x70 + Play_GrayOff)", font=f_hdr, fill=(235, 235, 240))
    mod_white = entry_image_pil(e7, e8, names.index("Play_Gray"))
    mod_off = entry_image_pil(e7, e8, names.index("Play_GrayOff"))

    bx = 12
    if stock_path and os.path.exists(stock_path):
        sraw, _ = pa.load_l6ia_from_any(stock_path)
        se7, se8 = pa.get_entry_swapped(sraw, 7), pa.get_entry_swapped(sraw, 8)
        snames = [n.decode() for n in ist.names(se7)]
        stk_gray = entry_image_pil(se7, se8, snames.index("Play_Gray"))
        sheet.paste(stk_gray, (bx, y3 + 30))
        dr.text((bx + 28, y3 + 56), "CLEAN", font=f_hdr, fill=(0, 0, 0))
        dr.text((bx, y3 + 106), "Stock (grey)", font=f_sm, fill=(180, 180, 190))
        bx += 130

    sheet.paste(mod_white, (bx, y3 + 30))
    dr.text((bx + 28, y3 + 56), "CLEAN", font=f_hdr, fill=(0, 0, 0))
    dr.text((bx, y3 + 106), "Mod (white)", font=f_sm, fill=(180, 180, 190))
    bx += 130

    # White box with white folded corner (worst-case same-colour crease test!)
    sheet.paste(mod_white, (bx, y3 + 30))
    sheet.paste(entry_image_pil(e7, e8, ear_base + 0), (bx + 102 - 18, y3 + 30))
    dr.text((bx + 24, y3 + 56), "WHITE", font=f_hdr, fill=(0, 0, 0))
    dr.text((bx, y3 + 106), "White + White ear", font=f_sm, fill=(180, 180, 190))
    bx += 130

    # Dim Play_GrayOff untouched
    sheet.paste(mod_off, (bx, y3 + 30))
    dr.text((bx + 28, y3 + 56), "CLEAN", font=f_hdr, fill=(0x97, 0x97, 0x97))
    dr.text((bx, y3 + 106), "Dim (unchanged)", font=f_sm, fill=(180, 180, 190))

    return sheet


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("hxf", help="built HX Stomp XL .hxf")
    ap.add_argument("--stock", help="optional stock XL .hxf (for Stock vs Whitened Play_Gray comparison)")
    ap.add_argument("--out", default="build/preview", help="output directory for PNG previews")
    ap.add_argument("--scale", type=int, default=3, help="nearest-neighbor upscale factor for 320x240 screens (default 3)")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    emu = XLScreenEmulator(a.hxf)
    emu.boot_main_view(preset_num="01A", preset_name="NAM Crunch")

    # Configure realistic 6-switch Stomp preset:
    #   FS1 (slot 6): cycles Snap 1 (Yellow) <-> Snap 2 (Blue)
    #   FS2 (slot 7): cycles Snap 3 (White)  <-> Snap 4 (Red)
    #   FS3 (slot 8): fixed Snap 4 (Red)
    #   FS4..FS6: Stomp blocks (NAM A2 Lite red Amp, TS808 yellow Drive, Deluxe Mem green Delay)
    fs_entries = {
        0: [(6, 4), (7, 5), (8, 6)],   # on Snap 1: FS1->Snap2, FS2->Snap3, FS3->Snap4
        1: [(6, 3), (7, 5), (8, 6)],   # on Snap 2: FS1->Snap1, FS2->Snap3, FS3->Snap4
        2: [(6, 3), (7, 6), (8, 6)],   # on Snap 3: FS1->Snap1, FS2->Snap4, FS3->Snap4
        3: [(6, 3), (7, 5), (8, 6)],   # on Snap 4: FS1->Snap1, FS2->Snap3, FS3->Snap4
    }
    snap_names = {
        0: ("RHYTHM",),
        1: ("CRUNCH",),
        2: ("CLEAN",),
        3: ("SOLO", "LEAD"),
    }
    boxes = [
        {"kind": "snap_cc", "names": snap_names},
        {"kind": "snap_cc", "names": snap_names},
        {"kind": "snap_cc", "names": snap_names},
        {"kind": "block", "img": "Play_Red", "txt_col": 0xffffff, "lines": ("NAM A2", "JCM800")},
        {"kind": "block", "img": "Play_Yellow", "txt_col": 0x000000, "lines": ("TS808",)},
        {"kind": "block", "img": "Play_GreenOff", "txt_col": 0x979797, "lines": ("Deluxe", "Memory")},
    ]
    # Virtual FS assignments on Hold:
    #   FS5 Hold -> FS13 (CC 24): Modulation block (cat 7, blue) ON
    #   FS6 Hold -> FS14 (CC 25): Reverb block (cat 9, orange) OFF
    emu.set_virtual_fs([
        (4, 10, 7, 0),
        (5, 11, 9, 1),
    ])

    scenes = [
        ("01_home_snap1_yellow.png", 0, "Snap 1 (Yellow) active: FS1 lit Yellow + Blue corner, Yellow camera"),
        ("02_home_snap3_white.png", 2, "Snap 3 (White) active: FS2 lit PURE WHITE + Red corner, White camera"),
        ("03_home_snap4_red.png", 3, "Snap 4 (Red) active: FS2 lit Red + White corner, FS3 lit Red (no corner), Red camera"),
    ]
    panels = []
    for fname, snap_idx, desc in scenes:
        emu.configure_switches(fs_entries, snap_idx, boxes)
        im = emu.paint()
        big = im.resize((W * a.scale, H * a.scale), Image.NEAREST)
        out_path = os.path.join(a.out, fname)
        big.save(out_path)
        panels.append((im, desc))
        print(f"[+] Wrote {out_path} ({desc})")

    # Combined 3-up overview (2x scale each, side-by-side)
    gap, pad, top_h = 16, 16, 26
    s2 = 2
    pw, ph = W * s2, H * s2
    overview = Image.new("RGB", (pad * 2 + pw * 3 + gap * 2, pad * 2 + ph + top_h), (18, 18, 22))
    dr = ImageDraw.Draw(overview)
    titles = ("Snap 1 (Yellow) + FS1 cycle", "Snap 3 (White) + FS2 cycle", "Snap 4 (Red) + FS2/FS3")
    for idx, ((im, _), title) in enumerate(zip(panels, titles)):
        x = pad + idx * (pw + gap)
        dr.text((x, pad), title, font=get_font(1), fill=(235, 235, 240))
        overview.paste(im.resize((pw, ph), Image.NEAREST), (x, pad + top_h))
    ov_path = os.path.join(a.out, "00_overview_homes.png")
    overview.save(ov_path)
    print(f"[+] Wrote {ov_path}")

    sheet = build_asset_sheet(a.hxf, stock_path=a.stock)
    sheet_path = os.path.join(a.out, "04_snapshot_assets.png")
    sheet.save(sheet_path)
    print(f"[+] Wrote {sheet_path}")

    edit_im = emu.render_edit_view()
    edit_path = os.path.join(a.out, "05_edit_nam_dsp.png")
    edit_im.resize((W * a.scale, H * a.scale), Image.NEAREST).save(edit_path)
    print(f"[+] Wrote {edit_path}")


if __name__ == "__main__":
    main()
