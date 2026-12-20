"""xl_menu.py - Global Settings sections for HX Stomp XL 3.80.0:
  - Displays > Tap LED Color (ID 0xd4, container 106 bits 12..15): Red..White, Rainbow, Random
  - BPM Display (container 106): Font Size (0xce), Color (0xcf), Dot Position (0xd0)
  - DSP Usage Display (container 107): DSP Total (0xe4), DSP Edit Blocks (0xe3), DSP Model Browser (0xe5)
  - Footswitches+ (container 108): MODE Switch (0xd1), Virtual FS (0xd2), Hold Time (0xd3)
"""
import os
import struct
import tempfile
from dataclasses import dataclass

import image_store
import m4asm
import patch_amp as pa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M4_MENU = os.path.join(ROOT, 'src', 'm4', 'menu')

XL_BASE = 0x28d92230
E7_MAX = (0x19c08 - 0x19408) * 512      # Entry 7's partition, less sub-header sector (1 MiB)
E8_MAX = (0x11f753 - 0x19c09) * 512     # Entry 8's partition, less sub-header sector

TEXT_FN, TEXT_FN_STOCK, TEXT_FN_CONT = 0x28d9a44c, bytes.fromhex('30b5 85b0'), 0x28d9a450
STRCPY, VALUE_LEN = 0x28e2af78, 20
VIRTUAL_IDS = range(0xcc, 0xfa)
VIRTUAL_LABEL_LEN = 36
EMPTY_SLOT = 0x17e

VIRTUAL_HOOKS = {
    'get': (0x28e25c70, bytes.fromhex('b0f5bf7f')),
    'limits': (0x28e266ac, bytes.fromhex('cb2808b5')),
    'class': (0x28e2667c, bytes.fromhex('cb2805d9')),
    'label': (0x28d9a324, bytes.fromhex('f0b5bd28')),
}

NAV_CMP, NAV_CMP_STOCK = 0x28dd4c12, bytes.fromhex('052b')
NAV_WRAP, NAV_WRAP_STOCK = 0x28dd4c58, bytes.fromhex('0521')
ARRAYS = {
    'pages': (0x28e41c2c, (0x28dd444c, 0x28dd4eb8)),
    'vals': (0x28e41c5c, (0x28dd4458, 0x28dd453c)),
    'names': (0x28e41c74, (0x28dd4454, 0x28dd4534)),
}
STRIP_DIM, STRIP_LIT, STRIP_X = 0x28e41c9c, 0x28e41ccc, 0x28e41cb4
STRIP_LOOPS = {
    0x28dd4f9e: (bytes.fromhex('7379a3420cbf58f8241057f824102846013455f016ff062c05f12405f0d1'), 0x28dd4fbc),
    0x28dd5004: (bytes.fromhex('00e07179a1420cbf58f8241057f824102846013455f0e2fe062c05f12405f0d1'), 0x28dd5024),
    0x28dd50d8: (bytes.fromhex('7379a3420cbf58f8241057f824102846013455f079fe062c05f12405f0d1'), 0x28dd50f6),
    0x28dd512e: (bytes.fromhex('7379a3420cbf58f8241057f824102846013455f04efe062c05f12405f0d1'), 0x28dd50f6),
}
STRIP_DIMMED = 0.39
STRIP_SCALE = 1.6

SITES = {
    'lookup': (0x28dd4102, 3, 3, 2, 0x28dd4106, 0x28dd4170, 0x28dd4114),
    'touch': (0x28dd45f4, 4, 3, 2, 0x28dd45f8, 0x28dd4624, 0x28dd4680),
    'touch0': (0x28dd46da, 4, 2, 3, 0x28dd46de, 0x28dd4790, 0x28dd46f4),
    'click': (0x28dd4918, 3, 3, 2, 0x28dd491c, 0x28dd496c, 0x28dd492a),
    'turn': (0x28dd4a08, 4, 3, 2, 0x28dd4a0c, 0x28dd4a3e, 0x28dd4a46),
}


@dataclass(frozen=True)
class Setting:
    key: str
    vid: int
    container: int
    bit: int
    bits: int
    label: bytes
    values: tuple
    default: int = 0

    @property
    def max(self):
        return len(self.values) - 1


@dataclass(frozen=True)
class Section:
    title: bytes
    icon_name: bytes
    settings: tuple


TAP_COLOR_SETTING = Setting(
    'tap_color', 0xd4, 106, 12, 4, b'Color\nTap LED',
    (b'Red', b'DkOrange', b'LtOrange', b'Yellow', b'Green', b'Teal',
     b'Blue', b'Violet', b'Pink', b'White', b'Rainbow', b'Random'),
)

BPM_SECTION = Section(
    title=b'BPM Display',
    icon_name=b'Icon_Tempo',
    settings=(
        Setting('bpm_font', 0xce, 106, 0, 4, b'Size\nFont', (b'XL', b'L', b'M', b'S', b'Off'), default=1),
        Setting('bpm_color', 0xcf, 106, 4, 4, b'Color',
                (b'White', b'Gray', b'Red', b'Orange', b'Yellow', b'Green', b'Cyan', b'Blue', b'Purple', b'Tempo')),
        Setting('bpm_dot', 0xd0, 106, 8, 4, b'Position\nDot', (b'Left', b'Right', b'Both', b'Off')),
    ),
)

DSP_SECTION = Section(
    title=b'DSP Usage Display',
    icon_name=b'Icon_Displays',
    settings=(
        Setting('dsp_total', 0xe4, 107, 8, 4, b'Total\nDSP', (b'On', b'Off')),
        Setting('dsp_blocks', 0xe3, 107, 4, 4, b'Blocks\nDSP Edit', (b'On', b'Off')),
        Setting('dsp_browser', 0xe5, 107, 12, 4, b'Browser\nDSP Model', (b'On', b'Off')),
    ),
)

FS_SECTION = Section(
    title=b'Footswitches+',
    icon_name=b'Icon_Footswitches',
    settings=(
        Setting('mode_sw', 0xd1, 108, 0, 4, b'Switch\nMODE', (b'Stock', b'Preset +/-', b'Snap +/-'), default=0),
        Setting('vfs_on', 0xd2, 108, 4, 4, b'FS9-FS14\nVirtual FS', (b'On', b'Off'), default=0),
        Setting('hold_time', 0xd3, 108, 8, 4, b'Time\nHold', (b'0.4 s', b'0.5 s', b'0.6 s', b'0.8 s', b'1.0 s'), default=2),
    ),
)

DISPLAYS_TABLE = 0x28e41bdc                 # stock Displays page: [0x19 LED Brightness, 0x1a Tap Tempo LED, 0x17e Empty]
DISPLAYS_STOCK = struct.pack('<3H', 0x19, 0x1a, EMPTY_SLOT)


class Asm:
    """Thumb halfwords with labels, 16-bit branches and 32-bit B.W/BL."""

    def __init__(self, base):
        self.base, self.items, self.labels = base, [], {}

    def pos(self):
        return sum(len(x) if isinstance(x, bytes) else x[1] for x in self.items)

    def h(self, *hws):
        self.items.append(b''.join(struct.pack('<H', x) for x in hws))

    def raw(self, data):
        self.items.append(bytes(data))

    def label(self, name):
        self.labels[name] = self.base + self.pos()

    def b16(self, kind, target):
        self.items.append((kind, 2, target))

    def bw(self, target):
        self.items.append(('bw', 4, target))

    def bl(self, target):
        self.items.append(('bl', 4, target))

    def movw_movt(self, rd, value):
        self.raw(pa._encode_thumb_movw(rd, value & 0xffff))
        hw1, hw2 = struct.unpack('<2H', pa._encode_thumb_movw(rd, value >> 16))
        self.raw(struct.pack('<2H', hw1 | 0x80, hw2))

    def bytes(self):
        out, at = b'', self.base
        for x in self.items:
            if isinstance(x, bytes):
                out += x
                at += len(x)
                continue
            kind, n, target = x
            dst = self.labels[target] if isinstance(target, str) else target
            if kind in ('bw', 'bl'):
                hw1, hw2 = struct.unpack('<2H', pa.thumb_bw(at, dst))
                out += struct.pack('<2H', hw1, hw2 | (0x4000 if kind == 'bl' else 0))
            else:
                off = (dst - (at + 4)) // 2
                if kind == 'b':
                    assert -1024 <= off < 1024, 'branch out of range'
                    out += struct.pack('<H', 0xe000 | (off & 0x7ff))
                else:
                    assert -128 <= off < 128, 'conditional branch out of range'
                    out += struct.pack('<H', 0xd000 | ({'eq': 0, 'ne': 1, 'lo': 3, 'hi': 8, 'ls': 9}[kind] << 8) | (off & 0xff))
            at += n
        return out


def _cmp_imm(r, i):
    return 0x2800 | (r << 8) | i


def _dispatch_cave(at, site, tables, stub=None):
    _, reg, page, tab, tbb, exit_, generic = site
    stub = stub or generic
    a = Asm(at)
    for cat in tables:
        a.h(_cmp_imm(reg, cat))
        a.b16('eq', f'mine{cat}')
    a.h(_cmp_imm(reg, 5))
    a.b16('hi', 'exit')
    a.bw(tbb)
    a.label('exit')
    a.bw(exit_)
    for cat, table in tables.items():
        a.label(f'mine{cat}')
        a.h(0x7ac0 | page)                  # ldrb page,[r0,#0xb]
        a.movw_movt(tab, table)
        a.bw(stub)
    return a.bytes()


def _text_cave(at, tables):
    a = Asm(at)
    a.raw(TEXT_FN_STOCK)                    # push {r4,r5,lr}; sub sp,#0x14
    for pid, (table, max_, default) in tables.items():
        a.h(_cmp_imm(0, pid))
        a.b16('ne', f'not{pid}')
        a.h(0x684c, _cmp_imm(4, max_))      # ldr r4,[r1,#4]; cmp r4,#max
        a.b16('ls', f'in{pid}')
        a.h(0x2400 | default)               # movs r4,#default
        a.label(f'in{pid}')
        a.movw_movt(1, table)
        a.bw('common')
        a.label(f'not{pid}')
    a.bw(TEXT_FN_CONT)
    a.label('common')
    a.h(0x4610, 0x461a)                     # mov r0,r2; mov r2,r3
    a.h(0xeb04, 0x0484, 0xeb01, 0x0184)     # r4 *= 5; r1 += r4 * 4 (20-byte stride)
    a.bl(STRCPY)
    a.h(0x2000, 0xb005, 0xbd30)             # movs r0,#0; add sp,#0x14; pop {r4,r5,pc}
    return a.bytes()


def _virtual_inc(settings, stocks):
    lines = [
        '@ virtual.inc - generated by tools/xl_menu.py',
        f'.equ VIRT_FIRST, {VIRTUAL_IDS.start:#x}',
        f'.equ VIRT_LAST, {VIRTUAL_IDS.stop - 1:#x}',
        f'.equ VIRT_COUNT, {len(settings)}',
        f'.equ LABEL_LEN, {VIRTUAL_LABEL_LEN}',
    ]
    lines += [f'.equ {name.upper()}_STOCK, {va | 1:#x}' for name, va in stocks.items()]
    lines.append('.macro VIRT_TABLE')
    for i, s in enumerate(settings):
        lines += [f'    .hword {s.vid:#x}', f'    .byte {s.container}, {s.bit}, {s.bits}, {s.max}, {s.default}, {i}']
    lines += ['.endm', '.macro VIRT_LABELS']
    lines += ['    .byte ' + ', '.join(str(b) for b in s.label.ljust(VIRTUAL_LABEL_LEN, b'\0')) for s in settings]
    lines.append('.endm')
    return '\n'.join(lines) + '\n'


def _strip_inc(cats, centres):
    return '\n'.join([
        '@ strip.inc - generated by tools/xl_menu.py',
        f'.equ STRIP_COUNT, {len(cats)}',
        '.macro STRIP_CATS',
        *(f'    .hword {dim:#x}, {lit:#x}, {w}, 0' for dim, lit, w in cats),
        '.endm',
        '.macro STRIP_CENTRES',
        '    .hword ' + ', '.join(str(c) for c in centres),
        '.endm',
    ]) + '\n'


def _assemble_menu_module(filename, inc):
    src = os.path.join(M4_MENU, filename)
    with tempfile.TemporaryDirectory() as d:
        for name, text in inc.items():
            with open(os.path.join(d, name), 'w', newline='\n') as f:
                f.write(text)
        return m4asm.assemble_module(src, include=(d,))


def add_menu(e0, segs, cave_va, cave_buf, e7, e8, bpm=True, dsp_meter=True, fs_plus=True, log=print):
    """Add enabled Global Settings sections (BPM Display, DSP Usage Display, Footswitches+, and Displays > Tap LED Color)
    to Entry 0 and Entries 7/8. Mutates e0 and cave_buf in place; returns updated (e7, e8)."""
    sections = []
    if bpm:
        sections.append(BPM_SECTION)
    if dsp_meter:
        sections.append(DSP_SECTION)
    if fs_plus:
        sections.append(FS_SECTION)
    if not sections:
        return e7, e8

    if segs[6][3] != XL_BASE:
        raise SystemExit(f'xl_menu: Entry 0 base {segs[6][3]:#x} is not HX Stomp XL 3.80.0 ({XL_BASE:#x})')

    def read(va, n):
        o = pa._e0_vaddr_to_foff(segs, va, n)
        return bytes(e0[o:o + n])

    def u32(va):
        return struct.unpack('<I', read(va, 4))[0]

    def expect(va, stock, what):
        got = read(va, len(stock))
        if got != stock:
            raise SystemExit(f'xl_menu: {what} at {va:#x} is {got.hex()}, not stock {stock.hex()}')

    def put(va, data, stock, what):
        expect(va, stock, what)
        o = pa._e0_vaddr_to_foff(segs, va, len(data))
        e0[o:o + len(data)] = data

    def cave_next(align=4):
        return cave_va + len(cave_buf) + (-len(cave_buf)) % align

    def cave_add(data, align=4):
        at = cave_next(align)
        cave_buf.extend(b'\0' * (at - cave_va - len(cave_buf)) + data)
        return at

    all_settings = [s for sec in sections for s in sec.settings]
    if bpm:
        expect(DISPLAYS_TABLE, DISPLAYS_STOCK, 'stock Displays settings table')
        all_settings.append(TAP_COLOR_SETTING)

    # 1. Virtual settings engine (virtual_settings_xl.s)
    tramps = {}
    for name, (fn, prologue) in VIRTUAL_HOOKS.items():
        expect(fn, prologue, f'virtual settings hook {name}')
        if name != 'class':
            tramp_at = cave_next()
            tramp = prologue + pa.thumb_bw(tramp_at + len(prologue), fn + len(prologue))
            tramps[name] = cave_add(tramp)

    v_code, v_sym = _assemble_menu_module('virtual_settings_xl.s', {'virtual.inc': _virtual_inc(all_settings, tramps)})
    v_at = cave_add(v_code)
    for name, (fn, prologue) in VIRTUAL_HOOKS.items():
        target = v_at + v_sym[f'virt_{name}']
        patch = pa.thumb_bw(fn, target) + b'\x00\xbf' * ((len(prologue) - 4) // 2)
        put(fn, patch, prologue, f'virtual settings hook {name}')

    # 2. Category strip icons in Entry 7 / Entry 8 (lit + dimmed copies per section)
    image_store.check(e7, e8)
    e7_names = image_store.names(e7)
    n7 = struct.unpack_from('<I', e7, 0x18)[0]
    n8 = struct.unpack_from('<I', e8, 8)[0]
    new_items, new_recs = [], []
    sec_icons = []
    sec_strip = []
    for sec in sections:
        if sec.icon_name not in e7_names:
            raise SystemExit(f'xl_menu: {sec.icon_name!r} not found in Entry 7')
        icon_idx = e7_names.index(sec.icon_name)
        sec_icons.append(icon_idx)
        im = image_store.image_at(e7, e8, icon_idx)
        if im.bpp != 16:
            raise SystemExit(f'xl_menu: image {icon_idx:#x} is {im.bpp} bpp, not 16')
        pixels = bytes(e8[im.offset:im.offset + im.length])
        pk = image_store.peak(pixels)
        pixels, w, h = image_store.trimmed(pixels, im.width, im.height)
        nw, nh = round(w * STRIP_SCALE), round(h * STRIP_SCALE)
        lit_px = image_store.resized(image_store.scaled(pixels, 1 / pk), w, h, nw, nh)
        dim_px = image_store.scaled(lit_px, STRIP_DIMMED)
        rec_base = bytes(e7[image_store.record_at(e7, icon_idx):image_store.record_at(e7, icon_idx) + image_store.RECORD])
        lit_idx = n7 + len(new_recs)
        dim_idx = lit_idx + 1
        for px in (lit_px, dim_px):
            item = n8 + len(new_items)
            new_items.append(px)
            rec = bytearray(rec_base)
            for word, val in ((2, item), (3, item), (5, nh), (6, nw), (9, item)):
                struct.pack_into('<I', rec, 4 * word, val)
            new_recs.append(bytes(rec))
        sec_strip.append((dim_idx, lit_idx, nw))

    e8 = image_store.append_items(e8, new_items)
    e7 = image_store.append_records(e7, new_recs)
    if len(e7) > E7_MAX or len(e8) > E8_MAX:
        raise SystemExit('xl_menu: Entry 7 or Entry 8 exceeds partition size')

    # 3. Category arrays (pages, vals, names) extended from 6 -> 6 + len(sections)
    expect(TEXT_FN, TEXT_FN_STOCK, 'value-text function')
    expect(NAV_CMP, NAV_CMP_STOCK, 'category navigation cmp')
    expect(NAV_WRAP, NAV_WRAP_STOCK, 'category navigation wrap')
    for site in SITES.values():
        expect(site[0], bytes([5, 0x2b if site[1] == 3 else 0x2c]), 'category dispatch')

    padded_secs = []
    for sec in sections:
        mine = [(s.vid, s) for s in sec.settings]
        mine += [(EMPTY_SLOT, None)] * (-len(mine) % 3)
        padded_secs.append((sec, mine))

    added = {
        'names': [cave_add(sec.title + b'\0') for sec, _ in padded_secs],
        'vals': sec_icons,
        'pages': [len(mine) // 3 for _, mine in padded_secs],
    }
    for key, (stock, lits) in ARRAYS.items():
        for lit in lits:
            expect(lit, struct.pack('<I', stock), f'category array literal {key}')
        entries = [u32(stock + 4 * i) for i in range(6)]
        arr_va = cave_add(b''.join(struct.pack('<I', x) for x in entries + added[key]))
        for lit in lits:
            put(lit, struct.pack('<I', arr_va), struct.pack('<I', stock), f'category array {key}')

    page_tables = {
        6 + i: cave_add(b''.join(struct.pack('<H', pid) for pid, _ in mine))
        for i, (_, mine) in enumerate(padded_secs)
    }
    if bpm:
        # Category 5 (Displays): keep LED Brightness (0x19) & Tap Tempo LED (0x1a), add Tap LED Color (0xd4) in slot 3
        page_tables[5] = cave_add(struct.pack('<3H', 0x19, 0x1a, TAP_COLOR_SETTING.vid))
    values = {
        s.vid: (cave_add(b''.join(v.ljust(VALUE_LEN, b'\0') for v in s.values)), s.max, s.default)
        for s in all_settings
    }

    # 4. Navigation and carousel icon strip (strip_xl.s)
    last_cat = 5 + len(sections)
    put(NAV_CMP, bytes([last_cat, 0x2b]), NAV_CMP_STOCK, 'category navigation cmp')
    put(NAV_WRAP, bytes([last_cat, 0x21]), NAV_WRAP_STOCK, 'category navigation wrap')

    for at, (stock_bytes, _) in STRIP_LOOPS.items():
        expect(at, stock_bytes, 'icon strip loop')
    stock_strip = [(u32(STRIP_DIM + 4 * i), u32(STRIP_LIT + 4 * i)) for i in range(6)]
    widths = [image_store.image_at(e7, e8, dim).width for dim, _ in stock_strip]
    centres = [2 * u32(STRIP_X + 4 * i) + w_ for i, w_ in enumerate(widths)]
    cats = [(dim, lit, w_) for (dim, lit), w_ in zip(stock_strip, widths)] + sec_strip
    s_code, s_sym = _assemble_menu_module('strip_xl.s', {'strip.inc': _strip_inc(cats, centres)})
    s_at = cave_add(s_code)
    strip_fn = s_at + s_sym['strip_update']
    for at, (stock_bytes, after) in STRIP_LOOPS.items():
        a = Asm(at)
        a.h(0x4630)                         # mov r0, r6
        a.bl(strip_fn)
        a.b16('b', after)
        code_bytes = a.bytes()
        put(at, code_bytes, stock_bytes[:len(code_bytes)], 'icon strip loop')

    # 5. Category dispatch caves and value-text cave
    for name, site in SITES.items():
        stub = (v_at + v_sym[f'virt_{name}']) if name in ('turn', 'click') else None
        cave = _dispatch_cave(cave_next(), site, page_tables, stub)
        target = cave_add(cave)
        put(site[0], pa.thumb_bw(site[0], target), read(site[0], 4), f'category dispatch {name}')

    tc_at = cave_next()
    tc = _text_cave(tc_at, values)
    cave_add(tc)
    put(TEXT_FN, pa.thumb_bw(TEXT_FN, tc_at), TEXT_FN_STOCK, 'value-text function')

    sec_desc = ', '.join(f'"{s.title.decode()}"' for s in sections)
    log(f'[+] XL Global Settings: {sec_desc} ({len(all_settings)} settings)')
    return e7, e8
