#!/usr/bin/env python3
"""make_m4cache.py - build web/m4cache.json for the browser firmware builder (which has no clang).

usage: python3 tools/make_m4cache.py <path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf> [-o web/m4cache.json]

Builds the HX Stomp XL 3.80.0 NAM A2 Lite base once, then runs tools/patch_xl.py for every combination of
the six XL features (bpm, dsp_meter, fs_plus, nam_ui, real_names, snap_ui), recording:
  - every assembled M4 module (keyed by m4asm.key, compatible with HX_M4_CACHE);
  - the verified output .hxf MD5 for each combination.
Finally rebuilds every combination from the cache alone (with clang disabled) and verifies exact L6IA byte parity.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hxf
import m4asm
import patch_xl

XL_STOCK_MD5 = '329e3a26d60d3de1988b6785fa833ee1'


def combo_key(bpm, dsp_meter, fs_plus, nam_ui, real_names, snap_ui):
    parts = [name for name, on in (
        ('bpm', bpm), ('dsp_meter', dsp_meter), ('fs_plus', fs_plus),
        ('nam_ui', nam_ui), ('real_names', real_names), ('snap_ui', snap_ui)
    ) if on]
    return '+'.join(parts)


def run_step(argv):
    r = subprocess.run([sys.executable, *argv], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'make_m4cache: {" ".join(argv)} failed:\n{r.stdout}{r.stderr}')
    return r.stdout


def build_nam_base(stock, work_dir):
    """Build build.py's pre-XL L6IA image (NAM A2 Lite + SHARC kernel) once in work_dir."""
    sys.path.insert(0, ROOT)
    import build as build_mod
    asm = os.path.join(work_dir, 'nam_lite.asm')
    image = os.path.join(work_dir, 'nam_base.l6ia')
    run_step([*build_mod.KERNEL['HX_Stomp_XL'], '-o', asm])
    src = stock
    for k, step in enumerate(build_mod.STEPS['HX_Stomp_XL']):
        dst = os.path.join(work_dir, f'step_{k}.l6ia')
        run_step(['tools/patch_amp.py', step[0], src, dst, *step[1:]])
        src = dst
    run_step(['tools/patch_amp.py', 'patch', src, image, '--asm', asm])
    return open(image, 'rb').read()


def pack_md5(l6ia_bytes, stock, work_dir, name):
    img_path = os.path.join(work_dir, f'{name}.l6ia')
    hxf_path = os.path.join(work_dir, f'{name}.hxf')
    open(img_path, 'wb').write(l6ia_bytes)
    try:
        report = run_step(['tools/l6ia_verify.py', img_path])
        if 'ALL OK' not in report:
            raise SystemExit(f'make_m4cache: l6ia_verify failed for {name}:\n{report}')
        hxf.pack(img_path, hxf_path, stock)
        return hashlib.md5(open(hxf_path, 'rb').read()).hexdigest()
    finally:
        for p in (img_path, hxf_path):
            if os.path.exists(p):
                os.remove(p)


def make(stock):
    if os.environ.get(m4asm.CACHE):
        raise SystemExit(f'make_m4cache: unset {m4asm.CACHE}: this assembles with clang')
    stock = os.path.abspath(stock)
    got_md5 = hashlib.md5(open(stock, 'rb').read()).hexdigest()
    if got_md5 != XL_STOCK_MD5:
        raise SystemExit(f'{stock}: MD5 {got_md5}, expected stock HX Stomp XL 3.80.0 ({XL_STOCK_MD5})')

    with tempfile.TemporaryDirectory() as d:
        print('=== 1. Building NAM A2 Lite XL base', flush=True)
        base_l6ia = build_nam_base(stock, d)

        print('=== 2. Assembling M4 modules and recording all 64 XL feature combinations', flush=True)
        modules = {}
        real_assemble = m4asm.assemble_module

        def record_assemble(src, include=()):
            k = m4asm.key(src, include)
            if k not in modules:
                code, syms = real_assemble(src, include)
                modules[k] = {'code': code.hex(), 'symbols': syms}
            hit = modules[k]
            return bytes.fromhex(hit['code']), hit['symbols']

        combos = list(itertools.product((True, False), repeat=6))
        md5s = {}
        l6ia_digests = {}
        m4asm.assemble_module = record_assemble
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                futs = []
                for bpm, dsp_meter, fs_plus, nam_ui, real_names, snap_ui in combos:
                    key = combo_key(bpm, dsp_meter, fs_plus, nam_ui, real_names, snap_ui)
                    out_l6ia = patch_xl.patch_xl(base_l6ia, nam_ui=nam_ui, dsp_meter=dsp_meter,
                                                 bpm=bpm, snap_ui=snap_ui, fs_plus=fs_plus,
                                                 real_names=real_names, log=lambda *_: None)
                    l6ia_digests[key] = hashlib.sha256(out_l6ia).hexdigest()
                    futs.append((key, pool.submit(pack_md5, out_l6ia, stock, d, key or 'base')))
                for key, fut in futs:
                    digest = fut.result()
                    md5s[key] = digest
                    print(f'  {key or "(none)":50s}  MD5 {digest}', flush=True)
        finally:
            m4asm.assemble_module = real_assemble

        print(f'=== 3. Verifying all 64 combinations from cache alone ({len(modules)} cached M4 modules)', flush=True)
        cache_path = os.path.join(d, 'm4cache.json')
        payload = {'unit': 'HX_Stomp_XL', 'md5': md5s, 'modules': modules}
        open(cache_path, 'w').write(json.dumps(payload, separators=(',', ':'), sort_keys=True))

        os.environ[m4asm.CACHE] = cache_path
        os.environ['HX_CLANG'] = os.path.join(d, 'no-clang')
        try:
            for bpm, dsp_meter, fs_plus, nam_ui, real_names, snap_ui in combos:
                key = combo_key(bpm, dsp_meter, fs_plus, nam_ui, real_names, snap_ui)
                out_l6ia = patch_xl.patch_xl(base_l6ia, nam_ui=nam_ui, dsp_meter=dsp_meter,
                                             bpm=bpm, snap_ui=snap_ui, fs_plus=fs_plus,
                                             real_names=real_names, log=lambda *_: None)
                got_l6ia = hashlib.sha256(out_l6ia).hexdigest()
                if got_l6ia != l6ia_digests[key]:
                    raise SystemExit(f'make_m4cache: L6IA mismatch for {key}: cache {got_l6ia} != clang {l6ia_digests[key]}')
        finally:
            del os.environ[m4asm.CACHE]
            del os.environ['HX_CLANG']

    return payload


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('stock', help='stock HX_Stomp_XL_v3.80.0_0x103966115.hxf')
    ap.add_argument('-o', '--out', default=os.path.join(ROOT, 'web', 'm4cache.json'))
    a = ap.parse_args()
    payload = make(a.stock)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, 'w', newline='\n') as f:
        json.dump(payload, f, separators=(',', ':'), sort_keys=True)
    default_key = combo_key(True, True, True, True, True, True)
    print(f'\n[+] Wrote {a.out}: {len(payload["modules"])} M4 modules, {len(payload["md5"])} verified MD5s')
    print(f'[+] Default XL build MD5 ({default_key}): {payload["md5"][default_key]}')


if __name__ == '__main__':
    main()
