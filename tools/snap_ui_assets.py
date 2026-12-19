"""snap_ui_assets.py - Pure-Python Entry 7/8 image helpers for HX Stomp XL Snapshot UI.

Zero external dependencies (works identically in desktop Python and Pyodide in the browser):
  1. Whiten stock Play_Gray & Play_GrayLong boxes in place so White snapshots are crisp white
     (Play_GrayOff & Play_GrayLongOff stay dark grey for strong active/inactive contrast).
  2. Generate 40 tinted top-right snapshot camera icons (10 snapshot colours x digits 1..4, 52x35)
     from the user's stock Icon_Snapshot1Red..4Red, keeping the white lens digit crisp on black.
  3. Generate 11 folded-corner (18x18) opaque RGB565 images (10 snapshot colours + grey for Auto)
     with an anti-aliased diagonal cut and crisp black fold outline.
"""
import struct

import image_store as ist

# Vivid lit-box RGB palette for snapshot colour indices 1..10 (White .. Pink), matching stock Entry 8 boxes.
SNAP_COLOURS = (
    0xffffff,  # 1 White
    0xff0000,  # 2 Red
    0xee5920,  # 3 Dark Orange
    0xffae39,  # 4 Light Orange
    0xffff00,  # 5 Yellow
    0x00ff00,  # 6 Green
    0x10ffff,  # 7 Turquoise
    0x2995de,  # 8 Blue
    0xac48de,  # 9 Violet
    0xee3094,  # 10 Pink
)
EAR_AUTO_COLOUR = 0xc8c8c8   # light grey fold for Auto (colour 0)
EAR_SIZE = 18                # fixed 18x18 px top-right folded corner
WHITE_FROM = 0xb4            # stock Play_Gray / Play_GrayLong grey fill level (180)
WHITE_BOX_NAMES = (b'Play_Gray', b'Play_GrayLong')
CAM_RED_NAMES = ('Icon_Snapshot1Red', 'Icon_Snapshot2Red', 'Icon_Snapshot3Red', 'Icon_Snapshot4Red')


def unpack_rgb565(p):
    """Unpack Line 6 RGB565 (blue-high: B[15:11] G[10:5] R[4:0]) -> (r, g, b) in 0..255."""
    return ((p & 31) * 255 // 31, ((p >> 5) & 63) * 255 // 63, (p >> 11) * 255 // 31)


def pack_rgb565(r, g, b):
    """Pack (r, g, b) in 0..255 -> Line 6 RGB565 (blue-high), rounded to nearest."""
    return ((b * 31 + 127) // 255) << 11 | ((g * 63 + 127) // 255) << 5 | ((r * 31 + 127) // 255)


def whiten_pixels(pixels):
    """Scale RGB565 pixels so stock Play_Gray fill (0xb4) becomes pure white (0xff), keeping edge AA."""
    vals = struct.unpack(f'<{len(pixels) // 2}H', pixels)
    out = [pack_rgb565(*(min(255, c * 255 // WHITE_FROM) for c in unpack_rgb565(p))) for p in vals]
    return struct.pack(f'<{len(out)}H', *out)


def whiten_white_boxes(e7, e8):
    """Whiten Play_Gray and Play_GrayLong in place in Entry 8 (leaves Play_GrayOff/LongOff untouched)."""
    names = ist.names(e7)
    idx = {n: i for i, n in enumerate(names)}
    e8_out = bytearray(e8)
    for name in WHITE_BOX_NAMES:
        if name not in idx:
            raise SystemExit(f'snap_ui_assets: {name.decode()!r} not found in Entry 7')
        im = ist.image_at(e7, e8, idx[name])
        src = bytes(e8_out[im.offset:im.offset + im.length])
        e8_out[im.offset:im.offset + im.length] = whiten_pixels(src)
    return bytes(e8_out)


def tint_red_camera(pixels, colour_rgb):
    """Recolour red camera strokes in Icon_Snapshot*Red to colour_rgb while preserving the white digit."""
    tr, tg, tb = (colour_rgb >> 16) & 0xff, (colour_rgb >> 8) & 0xff, colour_rgb & 0xff
    vals = struct.unpack(f'<{len(pixels) // 2}H', pixels)
    out = []
    for p in vals:
        r, g, b = unpack_rgb565(p)
        if r > g + 16 and r >= b:
            # Red camera stroke / anti-aliased red fringe: scale target colour by red intensity
            out.append(pack_rgb565(tr * r // 255, tg * r // 255, tb * r // 255))
        else:
            # Black background or neutral white/grey digit inside lens: keep verbatim
            out.append(p)
    return struct.pack(f'<{len(out)}H', *out)


def render_folded_corner(colour_rgb, size=EAR_SIZE):
    """Render an opaque size x size top-right folded corner (4x4 supersampled, columns bottom-up).

    Top-right triangle (x > y) is cut off in black (screen background).
    Lower-left triangle (x <= y) is the folded flap in colour_rgb, with a crisp 1 px black crease
    along the diagonal and inner flap edges (x < 1 or y >= size - 1) so the corner stays legible
    even on a box of the exact same colour.
    """
    cr, cg, cb = (colour_rgb >> 16) & 0xff, (colour_rgb >> 8) & 0xff, colour_rgb & 0xff
    ss = 4
    n_sub = ss * ss
    q = [0] * (size * size)
    for x in range(size):
        for y in range(size):  # y from top (0 .. size-1)
            fg = 0
            for sx in range(ss):
                px = x + (sx + 0.5) / ss
                for sy in range(ss):
                    py = y + (sy + 0.5) / ss
                    # Inside folded flap: strictly below diagonal (1 px crease), and inside left/bottom 1 px edge
                    if py - px >= 1.0 and px >= 1.0 and py <= size - 1.0:
                        fg += 1
            if fg:
                r = cr * fg // n_sub
                g = cg * fg // n_sub
                b = cb * fg // n_sub
                q[x * size + (size - 1 - y)] = pack_rgb565(r, g, b)
    return struct.pack(f'<{size * size}H', *q)


def add_snap_ui_images(e7, e8, ear_size=EAR_SIZE):
    """Whiten white boxes and append 40 tinted camera icons + 11 folded corners to Entries 7 & 8.

    Returns (new_e7, new_e8, cam_base, ear_base).
    """
    e8 = whiten_white_boxes(e7, e8)
    names = [n.decode() for n in ist.names(e7)]
    red_ids = []
    for n in CAM_RED_NAMES:
        if n not in names:
            raise SystemExit(f'snap_ui_assets: {n!r} not found in Entry 7')
        red_ids.append(names.index(n))

    red_ims = [ist.image_at(e7, e8, i) for i in red_ids]
    red_px = [bytes(e8[im.offset:im.offset + im.length]) for im in red_ims]
    cam_w, cam_h = red_ims[0].width, red_ims[0].height
    tmpl_rec = e7[ist.record_at(e7, red_ids[0]):ist.record_at(e7, red_ids[0]) + ist.RECORD]

    cam_base = struct.unpack_from('<I', e7, 0x18)[0]
    n8 = struct.unpack_from('<I', e8, 8)[0]
    items, sizes = [], []

    # 40 tinted camera icons: cam_base + (col - 1) * 4 + snap (col 1..10, snap 0..3)
    for col in SNAP_COLOURS:
        for px in red_px:
            items.append(tint_red_camera(px, col))
            sizes.append((cam_w, cam_h))

    ear_base = cam_base + len(items)
    # 11 folded corners: ear_base + 0..9 (colours 1..10), ear_base + 10 (Auto grey)
    for col in SNAP_COLOURS + (EAR_AUTO_COLOUR,):
        items.append(render_folded_corner(col, size=ear_size))
        sizes.append((ear_size, ear_size))

    recs = []
    for k, (w, h) in enumerate(sizes):
        rec = bytearray(tmpl_rec)
        item = n8 + k
        for word, val in ((2, item), (3, item), (5, h), (6, w), (9, item)):
            struct.pack_into('<I', rec, 4 * word, val)
        recs.append(bytes(rec))

    return ist.append_records(e7, recs), ist.append_items(e8, items), cam_base, ear_base
