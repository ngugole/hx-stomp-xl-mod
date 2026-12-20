# HX Stomp XL Mod — NAM A2 Lite + Quality-of-Life Enhancements

A curated, self-contained firmware mod for the **Line 6 HX Stomp XL (firmware 3.80.0)**, forked from [nocaseguy/hx-stomp-nam-lite](https://github.com/nocaseguy/hx-stomp-nam-lite).

It combines **Neural Amp Modeler (NAM) A2 Lite** running natively on the SHARC DSP with six modular, toggleable **HX Stomp XL** UI and usability enhancements — keeping the stock 4-snapshot workflow, full **HX Edit** compatibility, and an untouched bootloader for safe recovery.

![HX Stomp XL Home View with BPM Display and Snapshot UI](docs/images/home_snapshot_ui.png)

> **Unofficial and experimental.** Not affiliated with, endorsed by, or supported by Line 6 or Yamaha Guitar Group. No Line 6 code, firmware binaries, or assets are included in this repository — you build the patched `.hxf` locally from your own copy of stock firmware 3.80.0. Read [Install](#install) and [Recovery](#recovery) before flashing, or [try it safely from RAM](#try-it-first-from-ram) first.

---

## What's added over upstream `nocaseguy/hx-stomp-nam-lite`

Upstream adds the ten-knob **NAM A2 Lite** DSP model (still supported unchanged for HX Stomp, HX Stomp XL, and HX Effects). On **HX Stomp XL 3.80.0**, this fork adds six independently toggleable enhancements (all enabled by default, toggleable via CLI flags or checkboxes in the browser builder):

| Feature | CLI disable flag | Summary |
|---|---|---|
| **NAM A2 Lite Amp UI** | `--no-nam-ui` | Red Amp styling (chain icon, header, knob accents, LEDs), clean `Model 1..128 / Empty` slider, and `High Cut 2.0..20.0 kHz / Off`. |
| **DSP Usage Display** | `--no-dsp-meter` | Per-block DSP `%` on the Edit view signal chain, `used/75` total budget readout, model browser costs, plus **Global Settings › DSP Usage Display**. |
| **BPM Display & Tap LED Color** | `--no-bpm` | Top-left tempo readout with a compact `14×14 px` beat dot synced to the TAP ring, **Global Settings › BPM Display**, plus **Global Settings › Displays › Tap LED Color** (`Red`–`White`, `Rainbow`, `Random`). |
| **Snapshot UI** | `--no-snap-ui` | Fixes LED + box lit state on snapshot-cycling footswitches, adds `18×18 px` next-snapshot folded corners in Stomp mode, colours the top-right snapshot camera icon, and whitens `White` snapshot boxes. |
| **Footswitches+** | `--no-fs-plus` | **Global Settings › Footswitches+**: `MODE Switch` (`Stock`, `Preset +/-`, `Snap +/-` in Stomp mode; `TAP/TUNER` stays stock), `Virtual FS` (`FS9..FS14` on `FS1..FS6` Hold with bottom ON/OFF bar, zero latency on unassigned switches), and `Hold Time` (`0.4–1.0 s`). |
| **Real Block Names** | `--no-real-names` | Renames 492 stock models (706 browser entries) to the real-world amps, pedals, and cabs they model. 100% preset-compatible. |

All 64 feature combinations are precompiled into `web/m4cache.json` (zero clang required in the browser) and verified byte-for-byte with `l6ia_verify.py`.

---

### 1. NAM A2 Lite Amp UI & DSP Usage Display

![HX Stomp XL Edit View with NAM A2 Lite red Amp UI and DSP Usage Display](docs/images/edit_nam_dsp.png)

*Rendered directly from the built `.hxf` in Unicorn (`dm_edit_paint` + real Entry 8 block icons).*

- **NAM A2 Lite Amp UI (`src/m4/nam_ui_xl.s` + Entry 3):**
  - Displays `NAM A2 Lite` in **red Amp style** everywhere (signal-chain block icon, Page 3 IR header, knob bar accents, and footswitch LEDs) while keeping it counted as an effect internally so the 2-amp limit does not restrict it.
  - Converts the **Model** parameter to a uniform knob/slider normalized to `1..128` (displaying `1`..`128` or `Empty` outside range instead of raw `0..1000` floats).
  - Formats **High Cut** cleanly in frequency (`2.0kHz`..`20.0kHz` / `Off` at 10.0) instead of a generic `0.0..10.0` scale.
- **DSP Usage Display (`src/m4/dsp_meter_xl.s` + `tools/xl_menu.py`):**
  - Shows each block's DSP percentage directly on its signal-flow icon (e.g., `23` for NAM A2 Lite, `6` for an overdrive, `8` for a delay) and the live `used/75` preset budget at the top right (90% preset limit minus 15% fixed system overhead).
  - Displays each model's DSP cost right beside its name in the model browser.
  - Adds a dedicated **Global Settings › DSP Usage Display** section (`DSP Total`, `DSP Edit Blocks`, `DSP Model Browser`) persisted across reboots and protected from HX Edit USB overwrites (`src/m4/vs_guard_xl.s`).

---

### 2. BPM Display & Tap LED Color

- Displays the current **Preset or Global BPM** at the top left of the Home screen (appending `X` when synced to external MIDI clock), with a compact **`14×14 px` beat indicator dot** synced to the TAP footswitch ring (flashing on tap, dimming between beats, and continuing to blink even if stock *Tap Tempo LED* is turned off).
- The dot automatically aligns horizontally and vertically to the center of the BPM digits for every font size (`XL`, `L`, `M`, `S`, `Off`).
- Adds **Global Settings › BPM Display** (`Font Size`, `Color`, `Dot Position: Left / Right / Both / Off`) and **Global Settings › Displays › Tap LED Color** (`Red`, `DkOrange`, `LtOrange`, `Yellow`, `Green`, `Teal`, `Blue`, `Violet`, `Pink`, `White`, `Rainbow`, `Random` — placed right beside stock `Tap Tempo LED`). External MIDI clock keeps the stock blue ring; setting `BPM Display › Color = Tempo` tracks the live Tap LED colour automatically. Both sections are protected from HX Edit USB sync.

---

### 3. Snapshot UI (100% Stock 4-Snapshot & HX Edit Compatible)

![Snapshot UI real Entry 8 assets: 10 coloured cameras, 11 folded corners, Stock vs Mod White box](docs/images/snapshot_assets.png)

*All assets generated at build time in pure Python (`tools/snap_ui_assets.py`) from the user's own stock `.hxf`.*

1. **Fixed LED & box lit state on snapshot-cycling switches:** In stock firmware, a Command Center *Snapshot* footswitch that cycles between 2+ snapshots (e.g., `FS1` toggling `Snap 1 ↔ Snap 2`) always displays the *next* snapshot dim — its LED and box never light up. With `snap_press_hook`, whenever the active snapshot belongs to that switch's cycle, both the physical LED ring and the on-screen box light up in the active snapshot's colour and name.
2. **Next-snapshot `18×18 px` folded corner (Stomp mode only):** Any `FS1..FS6` switch in Stomp mode (6-switch `102 px` or 4-switch `121 px` layout) that cycles 2+ snapshots gets a folded top-right corner in the **next snapshot's colour** (with a 1 px black crease so it stays legible even on matching-colour or white boxes). Single-snapshot switches and non-Stomp modes stay completely untouched.
3. **Coloured top-right snapshot camera icon:** The stock `52×35` camera icon (`VIEW + 0x14`) tints its outline and lens ring to the active snapshot's custom colour (`White..Pink`) while keeping the `1..4` digit crisp white on black. Snapshots set to `Auto` keep the stock white (`Recall`) or red (`Discard`) icon.
4. **True white boxes for `White` snapshots:** Stock `Play_Gray` and `Play_GrayLong` are actually medium grey (`RGB 180`). They are whitened in place to pure `#FFFFFF` with crisp black text, while inactive `Play_GrayOff` / `Play_GrayLongOff` remain dark grey for strong stage contrast.

---

### 4. Footswitches+ (MODE Switch & Virtual FS9–FS14)

Adds **Global Settings › Footswitches+** (container `108`, protected from HX Edit USB sync) with three settings and **zero two-switch combos**:

- **`MODE Switch` (`Stock` / `Preset +/-` / `Snap +/-`, default `Stock`):**
  - `Stock`: leaves the `MODE` switch 100% stock.
  - `Preset +/-`: in Stomp mode, **Click** advances to the next preset (`Preset Up`) and **Hold** steps back (`Preset Down`).
  - `Snap +/-`: in Stomp mode, **Click** advances to the next snapshot (`Snapshot Up`) and **Hold** steps back (`Snapshot Down`).
  - `TAP/TUNER` stays 100% stock at all times.
- **`Virtual FS` (`On` / `Off`, default `On`):**
  - Hold on `FS1..FS6` in Stomp mode toggles virtual footswitches **`FS9..FS14`** (backed by standard `MIDI CC 20..25`, 100% preset- and HX Edit-compatible).
  - **Zero latency on unassigned switches:** hold detection activates *only* on switches that actually have a block bypass or parameter assigned to `FS9..FS14` (and no Looper or Momentary). Every other switch fires instantaneously on press.
  - In *Bypass Assign › MIDI In* and *Controller Assign › MIDI CC*, turning one click up jumps straight to `FS9` (`CC 20`) and displays `FS9..FS14` under the `FootswIn` label.
  - On the Home screen, boxes with a virtual assignment display a clean **7 px ON/OFF indicator bar** at the bottom in the assigned block's category colour (solid when ON, hollow frame when OFF — see the `TS808` and `Deluxe Memory` boxes in the Home preview above).
- **`Hold Time` (`0.4 s` / `0.5 s` / `0.6 s` / `0.8 s` / `1.0 s`, default `0.6 s`):** configurable hold threshold for `FS1..FS6`, `MODE`, and `TAP/TUNER`.

---

### 5. Real Block Names

Renames **492 stock models** (706 model browser items) to the real-world amplifiers, overdrive/fuzz pedals, modulations, delays, reverbs, and cabinets they are based on (e.g. *Minotaur* → `Klon Centaur`, *Scream 808* → `TS808`, *Brit 2204* → `JCM800 2204`, *US Deluxe Nrm* → `Deluxe Rev Nrm`). Presets store numeric model IDs, so all existing presets and HX Edit transfers remain 100% compatible.

---

## Supported Devices

| Device | Stock 3.80.0 firmware & MD5 | Features | RAM run |
|---|---|---|---|
| **HX Stomp XL** | `HX_Stomp_XL_v3.80.0_0x103966115.hxf`<br>`329e3a26d60d3de1988b6785fa833ee1` | **NAM A2 Lite** + all 6 XL enhancements above | Yes |
| **HX Stomp** | `HX_Stomp_v3.80.0_0x103966115.hxf`<br>`a2cd8f4ae56f49415380270ebc484bf1` | **NAM A2 Lite** (upstream build, unchanged) | Yes |
| **HX Effects** | `HX_Effects_v3.80.0_0xd97239907.hxf`<br>`7c2ebdf1bffb6bcc5f89dda97f91e40c` | **NAM A2 Lite** under *Distortion → Mono* (upstream build) | No |

Only firmware **3.80.0** is supported; the builder verifies the stock file's MD5 and refuses any other file.

---

## Building the Firmware

### Option A — Command Line

Requirements: Python 3.10+ with `numpy` (`pip install numpy`), plus `clang` (Xcode Command Line Tools on macOS, or `clang` on Linux) when assembling Cortex-M4 modules from source — or point `HX_M4_CACHE=web/m4cache.json` to build without `clang`.

```sh
# Full HX Stomp XL build (NAM A2 Lite + all 6 XL enhancements):
python3 build.py path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf

# Skip the ~2 min SHARC bit-exact simulator check for fast iteration:
python3 build.py path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf --no-check

# Disable individual XL enhancements as desired:
python3 build.py path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf \
  --no-real-names --no-bpm --no-snap-ui --no-fs-plus --no-dsp-meter --no-nam-ui
```

Output is written to `build/HX_Stomp_XL_v3.80.0_NAM_A2_Lite.hxf` and every archive/container checksum is verified with `tools/l6ia_verify.py`.

Pinned default MD5s (`tests/test_firmware.py`):
- **HX Stomp XL** (all 6 XL features enabled): `3a88022b3c4ded4e7acdc00742f462f1`
- **HX Stomp** (upstream): `a37659d04cf97218bd1c470c6519cdad`
- **HX Effects** (upstream): `2efb98791581b67116ba82c5ecd30ea2`

### Option B — Browser Setup Page (No Install)

Run a local static server from the repo root (or open your GitHub Pages deployment):

```sh
python3 -m http.server
# Open http://localhost:8000/web/
```

Drop your stock `.hxf`, toggle any of the 6 **HX Stomp XL features** checkboxes, and the page runs the repository's own Python tools in-browser via Pyodide using `web/m4cache.json`, checks the output MD5 against the 64 verified builds, and lets you either **Run from RAM** over WebUSB (Chrome/Edge) or download the `.hxf`.

---

## Try It First from RAM

On HX Stomp and HX Stomp XL (running stock 3.80.0), you can test the built firmware entirely from SDRAM without touching flash. Turning the unit off and back on restores your installed firmware immediately.

1. Quit **HX Edit** and **Line 6 Updater**.
2. Power on the XL while holding **Page Right** (update mode, dark screen) — or start from normal mode if `hxf_ram.py` reboots it automatically.
3. Run:

```sh
python3 tools/hxf_ram.py run build/HX_Stomp_XL_v3.80.0_NAM_A2_Lite.hxf \
  --stock path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf
```

> Changes saved during a RAM run (presets/IRs) are discarded at power-off. See [RAM_RUN.md](RAM_RUN.md) for details.

---

## Preview Screens on PC (Unicorn Emulation)

You can render pixel-accurate `320×240` screenshots directly from a built `.hxf` on your computer before even connecting the pedal:

```sh
python3 tools/preview_xl.py build/HX_Stomp_XL_v3.80.0_NAM_A2_Lite.hxf \
  --stock path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf \
  --out build/preview
```

Requires `unicorn`, `capstone`, and `Pillow`. It executes the **actual compiled Cortex-M4 code** from Entry 0 (`HOME_CTOR`, `HOME_PAINT`, `bpm_xl.s`, `snap_ui_xl.s`, `snap_press_hook`, `dm_edit_paint`, and stock `0x28dca0d4`) against the real Entry 7 / Entry 8 RGB565 images.

---

## Install & Recovery

### Install
1. Back up your presets and IRs in **HX Edit**, then close HX Edit.
2. Open **Line 6 Updater**, click **Choose File**, and select `build/HX_Stomp_XL_v3.80.0_NAM_A2_Lite.hxf` (never flash another unit's file).
3. Wait for the update and reboot to finish.

### Recovery
The bootloader is never modified. If the unit ever hangs at startup:
1. Power off, then **hold Page Right while powering on** (fail-safe update mode, dark screen).
2. In **Line 6 Updater**, choose **Choose File** and install your stock `HX_Stomp_XL_v3.80.0_0x103966115.hxf`.

---

## Using NAM A2 Lite

1. Convert 48 kHz 3-channel **A2 Lite** `.nam` captures (including SlimmableContainers) to User IR `.wav` files using the web setup page or:
   ```sh
   python3 tools/nam2ir.py "My Amp.nam" -o "My Amp NAM.wav"
   ```
   Metadata `input_level_dbu` (trimmed against 11.5 dBu) and `loudness` (normalized to −18 dB) are embedded automatically (`--no-level` / `--no-loudness` to disable).
2. Import the `.wav` into any User IR slot (`1..128`) in **HX Edit**.
3. On the XL, add **Amp → NAM → NAM A2 Lite** and turn **Model** (Page 3) to that slot number. Up to **3 NAM A2 Lite blocks** can run simultaneously (~23% DSP each, DSP cost `2275`), with gapless ~5 ms crossfading on capture changes.
4. **Knobs (10 total):**
   - **Page 1:** `Input` (−20..+20 dB, 0 dB at 5.0), `Treble` (2.5 kHz ±12 dB), `Output` (0 dB at 5.0, +12 dB at 10)
   - **Page 2:** `Polarity` (Normal / Inverted), `Bass` (150 Hz shelf ±12 dB), `Mid` (±12 dB)
   - **Page 3:** `Model` (User IR slot `1..128` / `Empty`), `Mid Freq` (150 Hz..3 kHz), `Q` (0.7 / 1.4 / 2.8)
   - **Page 4:** `High Cut` (`2.0kHz`..`20.0kHz` / `Off`)
5. **HX Edit note:** NAM A2 Lite replaces *Xenomorph Fuzz Mono* (preset ID `555`; Stereo stays) so HX Edit preserves NAM blocks and knob values when saving presets (displaying it as *Xenomorph Fuzz* inside HX Edit).

---

## Tests & Rebuilding the Web Cache

```sh
# Fast unit, web parity, and Cortex-M4 Unicorn emulation tests:
pytest -m "not slow and not firmware"

# SHARC kernel bit-exact simulator suite (~20 s):
pytest -m slow

# Full deterministic firmware build & MD5 check (requires your stock .hxf):
HX_STOMP_XL_HXF=path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf pytest -m firmware

# Regenerate web/m4cache.json after editing any src/m4/*.s file:
python3 tools/make_m4cache.py path/to/HX_Stomp_XL_v3.80.0_0x103966115.hxf
```

---

## Repository Layout

```
build.py                        One-step firmware builder for HX Stomp / XL / Effects
src/m4/nam_ui_xl.s              XL NAM A2 Lite red Amp UI, Model & High Cut formatting
src/m4/dsp_meter_xl.s           XL DSP Usage Display (Edit blocks %, used/75, browser costs)
src/m4/bpm_xl.s                 XL BPM Display (tempo text + 14 px beat dot) & Displays > Tap LED Color
src/m4/snap_ui_xl.s             XL Snapshot UI (cycling LED/box fix, 18 px corners, coloured camera)
src/m4/fs_plus_xl.s             XL Footswitches+ (MODE Switch, Virtual FS9..FS14, Hold Time, Home bar)
src/m4/vs_guard_xl.s            Protects virtual Global Settings containers 106, 107 & 108 from HX Edit
src/m4/menu/                    XL Global Settings virtual-settings engine (strip + menu hooks)
tools/patch_xl.py               Applies selected XL features and shared cave stubs to L6IA / .hxf
tools/snap_ui_assets.py         Pure-Python white-box, tinted camera, and folded-corner generators
tools/xl_menu.py                XL Global Settings builder (BPM Display, DSP Usage, Footswitches+, Tap LED Color)
tools/real_names_xl.py          492 real-world model / browser names for XL 3.80.0
tools/m4asm.py                  Cortex-M4 Thumb-2 assembler wrapper with HX_M4_CACHE support
tools/make_m4cache.py           Builds & verifies web/m4cache.json across all 64 XL feature combos
tools/preview_xl.py             Unicorn-driven 320x240 PC screen preview renderer
tools/patch_amp.py, sharc/      Upstream NAM A2 Lite SHARC kernel, assembler, simulator, L6IA patcher
tools/hxf.py, l6ia.py, hxf_ram.py   Container, checksum verification, and SDRAM live runner
web/                            Browser firmware builder (Pyodide), RAM runner (WebUSB), NAM converter
tests/                          Unit, Unicorn M4 emulation, web parity/i18n, and firmware build tests
docs/images/                    README screenshots rendered from the built XL firmware
```

---

## Credits

- **[nocaseguy/hx-stomp-nam-lite](https://github.com/nocaseguy/hx-stomp-nam-lite)** — original NAM A2 Lite SHARC DSP kernel, L6IA/HXF toolchain, WebUSB RAM runner, and browser setup page.
- **[HXtra](https://github.com/wisemandenny/hxtra)** (wisemandenny, GPL-3.0) — original designs for DSP Usage Display, BPM Display, and the Global Settings virtual-settings engine.
- **[stomp-dxl](https://github.com/fredbend/stomp-dxl)** (fredbend, GPL-3.0) — HX Stomp XL 3.80.0 address maps, Real Block Names, USB virtual-settings guard, and Snapshot cycling UI ideas.
- **[Neural Amp Modeler](https://github.com/sdatkinson/neural-amp-modeler)** (Steven Atkinson) — the NAM A2 Lite architecture.
- **Med Hamza** & **Scott** ([scottlynn73/hx-effects-nam-lite](https://github.com/scottlynn73/hx-effects-nam-lite)) — upstream XL and HX Effects contributions.

## Licence

GPL-3.0-or-later; see [LICENSE](LICENSE). Third-party notices and trademarks are listed in [NOTICE](NOTICE).
