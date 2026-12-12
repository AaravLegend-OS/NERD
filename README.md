# NERD – NES ROM Disassembler

[![CI](https://github.com/Hexadecinull/NERD/actions/workflows/ci.yml/badge.svg)](https://github.com/Hexadecinull/NERD/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Hexadecinull/NERD/actions/workflows/codeql.yml/badge.svg)](https://github.com/Hexadecinull/NERD/actions/workflows/codeql.yml)
[![Build Executables](https://github.com/Hexadecinull/NERD/actions/workflows/build.yml/badge.svg)](https://github.com/Hexadecinull/NERD/actions/workflows/build.yml)
[![Licence: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENCE)

NERD automates a CDL-guided, bit-exact disassembly pipeline for NES ROMs: split the ROM → build a `da65` info file from a Mesen 2 Code/Data Log → disassemble with `da65` → reassemble with `ca65`/`ld65` → verify the rebuilt ROM is byte-for-byte identical to the original. It wraps that workflow in a Python library, a CLI, and a desktop GUI.

**Documentation:** this README covers the essentials. For depth, see [docs/USAGE.md](docs/USAGE.md) (full CLI/GUI reference, getting a CDL from Mesen 2, troubleshooting), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (how it works and why), [docs/BUILDING.md](docs/BUILDING.md) (building standalone executables), and [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) (contribution guide).

## ⚠️ Educational & personal-use purpose

NERD is a reverse-engineering and educational tool for homebrew developers, students, and retro-computing enthusiasts who want to study or modify NES software they **legally own or otherwise have the right to use**: ROMs dumped from cartridges you own, homebrew, or public-domain releases.

- NERD does **not** download, host, crack, or distribute copyrighted ROM files. It only ever operates on a ROM already sitting on your own disk.
- You're responsible for using it only with ROMs you're legally entitled to use, under whatever copyright law applies to you.
- This project isn't affiliated with, and doesn't condone, piracy. If you plan on sharing a modification, distribute it as an **IPS/BPS patch** against the original ROM (the standard, copyright-respecting convention in the ROM-hacking community) rather than a full modified ROM. The bundled `.gitignore` deliberately excludes ROMs and ROM-derived build artifacts so you don't accidentally commit/push them.

## Getting Started

### 1. Install the cc65 toolchain

NERD orchestrates `da65`, `ca65`, and `ld65` from the [cc65](https://cc65.github.io/) suite, it doesn't bundle them, so this is a separate install regardless of how you get NERD itself in step 2.

- **Debian / Ubuntu / WSL:**
  ```bash
  sudo apt update
  sudo apt install cc65
  ```
- **macOS**, via [Homebrew](https://brew.sh/):
  ```bash
  brew install cc65
  ```
- **Windows:** there's no package-manager one-liner. Download the latest Windows build from [cc65's GitHub releases](https://github.com/cc65/cc65/releases), extract it somewhere permanent (e.g. `C:\cc65`), then add its `bin` folder to your `PATH`: Settings → search "environment variables" → **Edit the system environment variables** → **Environment Variables** → edit the `Path` variable → add `C:\cc65\bin`. Restart any open terminal windows afterward, since `PATH` changes don't apply to ones already running.
- **Other Linux distributions:** check your package manager first (`dnf search cc65`, `pacman -Ss cc65`, etc.); if it isn't packaged, see the [NESdev wiki's cc65 install guide](https://www.nesdev.org/wiki/Installing_CC65) for building from source.

Confirm it's on `PATH` before moving on:

```bash
da65 --version
```

### 2. Install NERD

Pick one:

**Option A, prebuilt executable** (fastest, no Python needed): download `nerd-windows-x64.exe`, `nerd-macos-arm64`, or `nerd-linux-x64` from the [latest release](https://github.com/Hexadecinull/NERD/releases/latest). On Windows/Linux it's a console-mode executable, so running it from a terminal shows normal output, and double-clicking it (no arguments) launches the GUI with a console window alongside it. See [docs/BUILDING.md](docs/BUILDING.md) for how these are made.

**Option B, from source** (needed if you want to edit NERD itself, or there's no prebuilt for your platform):

1. Install Python 3.10 or later, if you don't already have it: [python.org](https://www.python.org/downloads/) for Windows/macOS, or your distro's package manager for Linux (e.g. `sudo apt install python3`). On Windows, tick **"Add python.exe to PATH"** during setup, or the commands below won't be found by your terminal. Check what you have:
   ```bash
   python3 --version
   ```
2. If you want the GUI, make sure Tkinter is available. It's bundled with the standard python.org/Microsoft Store installers on Windows/macOS; on some Linux distributions it's a separate package: `sudo apt install python3-tk`.
3. Clone and install:
   ```bash
   git clone https://github.com/Hexadecinull/NERD.git
   cd NERD
   pip install -e .
   ```

### 3. Verify everything's working

```bash
nerd check
```

This confirms `da65`/`ca65`/`ld65` are found. If it reports anything missing, revisit step 1. Once it's clean, you're ready. See [Usage](#usage) below, or [docs/USAGE.md](docs/USAGE.md) for the full walkthrough including getting a CDL log from Mesen 2.

## How it works

1. **Split**: reads iNES/NES 2.0 headers and extracts header, trainer, PRG and CHR data.
2. **Generate source**: PRG up to 32 KiB is analysed by `da65`; larger PRG is represented as editable 16 KiB bank `.byte` listings. CHR-ROM is represented as editable 1 KiB banks of 16-byte NES 2bpp tile records.
3. **Reassemble & verify**: the small-PRG path uses `ca65`/`ld65` for header and PRG, then appends CHR reconstructed from its tile source. The banked path reconstructs PRG and CHR from their editable `.byte` listings. Both paths SHA-256-compare the result against the original ROM.

CDL data is technically optional, but treat that as "the pipeline won't refuse to run without it," not as "it works fine without it." Without a CDL file, `da65` falls back to its own default heuristics, which (verified while building this tool, not just assumed) can misidentify data tables as code badly enough that `ca65` fails to reassemble the result at all (typically a relative-branch "Range error"), rather than just being less readable. Real NES games mix code and data too densely for reliable static disassembly without a runtime trace; a CDL log is what actually makes the bit-exact rebuild work in practice, so generate one in Mesen 2 first unless you're disassembling something trivial.

**ROM size support:** up to **512 KiB PRG-ROM** and **256 KiB CHR-ROM**, including iNES and NES 2.0 size fields. PRG images up to 32 KiB use `da65` for 6502 instruction disassembly. Larger PRG images are split into independent 16 KiB banks and emitted as editable, lossless `.byte` source listings; NERD does not pretend those banks occupy one simultaneous 16-bit CPU address window. CHR-ROM is decoded into 1 KiB source files containing 16-byte NES 2bpp tile records (eight low-plane rows followed by eight high-plane rows). CHR is graphics data, not 6502 instructions. For banked PRG projects, `nerd verify` rebuilds from the generated PRG/CHR `.byte` source and checks SHA-256. For ≤32 KiB PRG, the existing `da65` → `ca65`/`ld65` workflow remains in use. A 512-byte trainer, if present, is preserved too. Mapper-specific runtime bank mapping and automatic code/data classification across switched banks remain future work.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full reasoning behind these constraints, the CDLv2 format spec, and other design decisions.

## Usage

### GUI

```bash
nerd
```

(or `python -m nerd`) launches the desktop app with no arguments. Pick your ROM and (optionally) your CDL file, choose an output folder, and click **Run Full Pipeline**. Progress streams into the log pane in real time; the window stays responsive since the pipeline runs on a background thread.

### CLI

```bash
# Full pipeline: split, disassemble, reassemble, and verify
nerd run game.nes --cdl game.cdl -o build/

# Disassembly only (no rebuild/verify)
nerd disasm game.nes --cdl game.cdl -o build/

# Rebuild and verify an existing project directory against the original ROM
nerd verify build/ game.nes

# Check that da65/ca65/ld65 are installed and on PATH
nerd check

# Print the installed NERD version
nerd --version
```

`nerd run` exits `0` on a verified bit-exact match, `1` on a pipeline error, and `2` if the rebuild succeeded but didn't match, useful for CI. See [docs/USAGE.md](docs/USAGE.md) for the full CLI/GUI reference, every flag, the output-file reference, and troubleshooting.

## Project structure

```
.github/
├── workflows/
│   ├── ci.yml                    # ruff + mypy + pytest, on every push/PR
│   ├── codeql.yml                 # CodeQL security scanning (Python)
│   └── build.yml                   # PyInstaller executables for Win/macOS/Linux, on tags
├── ISSUE_TEMPLATE/                # bug report / feature request / mapper support forms
├── PULL_REQUEST_TEMPLATE.md
└── dependabot.yml                 # weekly, grouped updates for pip (dev deps) + github-actions
docs/
├── USAGE.md                       # full CLI/GUI reference, Mesen 2 CDL walkthrough, troubleshooting
├── ARCHITECTURE.md                 # how it works, and why, module by module
├── BUILDING.md                      # building standalone executables
└── CONTRIBUTING.md                   # contribution guide, incl. how to add mapper support
scripts/
└── pyinstaller_entry.py          # absolute-import shim used only for PyInstaller builds
nerd.spec                          # PyInstaller build spec (see docs/BUILDING.md)
nerd/
├── core/
│   ├── rom.py         # iNES/NES 2.0 header parsing + ROM splitting
│   ├── cdl.py          # CDL parsing (incl. CDLv2 + CRC check) → da65 RANGE directives
│   ├── info_gen.py      # game.info generation
│   ├── build.py          # ca65/ld65 invocation + SHA-256 verification
│   ├── pipeline.py        # orchestrates the full workflow
│   └── tools.py            # da65/ca65/ld65 discovery
├── resources/
│   └── labels.py            # standard PPU/APU/vector LABEL definitions
├── gui/
│   └── app.py                # Tkinter desktop interface
└── cli.py                     # command-line interface
tests/                          # pytest, unit tests plus a real-toolchain integration test
.gitattributes                  # LF normalization + binary handling for ROM/CDL formats
```

## Development

```bash
git clone https://github.com/Hexadecinull/NERD.git
cd NERD
pip install -e ".[dev]"   # adds pytest, ruff, mypy

ruff check .               # lint
ruff format .              # format
mypy nerd                  # type-check
pytest tests/ -v           # unit tests + a real-toolchain integration test (needs cc65; auto-skips without it)
```

Four things run automatically:

- **CI** (`ci.yml`): lints with `ruff`, type-checks with `mypy`, and runs the test suite (installing `cc65` first so the integration test actually exercises `da65`/`ca65`/`ld65`, not just skips).
- **CodeQL** (`codeql.yml`): GitHub's static security analysis, on every push/PR plus a weekly scheduled scan.
- **Build Executables** (`build.yml`): builds standalone `nerd` binaries for Windows/macOS/Linux via the committed `nerd.spec` whenever a `v*` tag is pushed (or manually via workflow dispatch), and attaches them to a GitHub release. See [docs/BUILDING.md](docs/BUILDING.md) for the packaging gotcha (`pathex`/editable installs) this works around.
- **Dependabot** (`dependabot.yml`): weekly, grouped update PRs for Python dev dependencies and GitHub Actions versions, with a short cooldown so a freshly-published version has a few days to prove itself first.

## Contributing

Issues and PRs are welcome. Mapper-aware semantic analysis of bank-switched PRG (including MMC1, MMC3, MMC5, UxROM and CNROM) is the biggest remaining gap; the current project preserves up to 512 KiB PRG and 256 KiB CHR as editable source. See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for the full guide: dev setup, coding conventions, the copyrighted-ROM-fixtures rule, and a concrete walkthrough of where mapper support would need to change. Issue templates are set up for [bug reports](.github/ISSUE_TEMPLATE/bug_report.yml), [feature requests](.github/ISSUE_TEMPLATE/feature_request.yml), and [mapper support requests](.github/ISSUE_TEMPLATE/mapper_support.yml) specifically.

## Licence

MIT. See [LICENCE](LICENCE).

## Acknowledgments

Built on top of the [`cc65`](https://cc65.github.io/) toolchain and [Mesen 2](https://www.mesen.ca/)'s Code/Data Logger.

## Mapper-aware NESASM output (MMC1 / MMC3)

NERD can emit additional bank/window-specific 6502 listings for iNES mapper 1
(MMC1) and mapper 4 (MMC3):

- MMC1: physical 16 KiB PRG banks, both `$8000-$BFFF` and `$C000-$FFFF`
  windows, all four PRG modes, and the outer-bank bit used by 512 KiB SUROM-
  style boards.
- MMC3: physical 8 KiB PRG banks, `$8000/$A000/$C000/$E000` CPU slots,
  both PRG mode settings, and fixed last/second-last banks.
- Each listing is a separate mapping view. Labels include physical bank and
  CPU-window identity. References are converted to labels only when their
  destination is in that same view; references whose bank depends on runtime
  mapper state remain numeric addresses.
- Listings use NESASM-style `.org`, `.db`, labels, and official NMOS 6502
  mnemonics. They are written to `PRG_NESASM/`.

For reliable code/data separation, provide a Mesen Code/Data Logger (CDL) file.
Only bytes marked as code are decoded as instructions, and an instruction is
accepted only when all bytes in its encoding are marked. Unmarked or uncertain
bytes remain `.db`, preserving the original data. Without a CDL, mapper listings
remain lossless `.db` listings rather than pretending a linear sweep can
reliably distinguish code from SMB3's tables, level data, sound data, and other
payloads.

The canonical editable PRG byte sources remain in `PRG/`; they are the source
used by NERD's byte-exact rebuild path. `PRG_NESASM/` contains analysis/listing
views, not a set of simultaneously assemblable files: a physical bank can have
multiple CPU addresses depending on mapper state.

## CHR-ROM tile representation

CHR output contains native 2bpp NES tile records in `CHR/`. Each 8x8 tile is
16 bytes: eight low-plane row bytes followed by eight high-plane row bytes.
NERD also writes an 8-bit-per-pixel *index* view in `CHR_8bpp/`, with pixel
indices 0-3, plus `CHR/tiles.json` describing tile dimensions and offsets.
The metadata supports tile atlases up to 256x256 tiles (65,536 tile slots);
NERD's 256 KiB CHR-ROM limit contains at most 16,384 actual tiles.

A native NES 2bpp tile can represent four pixel values, not 256 independent
colours. Display colours are selected by NES palette/attribute state outside
the CHR tile bytes. An editor may use a 256-entry RGB palette for its indexed
preview, but that palette is external metadata and is not recoverable from CHR
bytes alone.


## Mapper-aware control-flow analysis (MMC1/MMC3)

For mapper 1 and mapper 4 ROMs, NERD now emits `mapper_flow.json`.
The abstract interpreter follows reachable 6502 control flow while tracking
constant A/X/Y values and common mapper register writes:

- MMC3: `$8000` bank-select and `$8001` bank-data writes (R6/R7), including
  PRG mode bit 6.
- MMC1: serial writes to `$8000-$FFFF`, control, CHR0 outer-bank bit and PRG
  bank register; 16 KiB and 32 KiB PRG modes.
- Direct JMP/JSR, conditional branch forks, and RTS/RTI termination.
- Each reachable mapping records the physical PRG bank and CPU address.

This is conservative static analysis, not a complete NES emulator. It currently
models immediate loads and absolute STA/STX/STY mapper writes; indirect jumps,
stack restoration, arbitrary RAM data flow, indexed/RMW mapper writes, IRQ/NMI
entry and return-address-sensitive subroutines are not fully modelled.
A supplied Mesen CDL filters traversal to bytes marked as code. Without a CDL,
the initial `$8000` traversal is heuristic. The exhaustive bank/window source
listings and original-byte reconstruction remain the authoritative lossless
representation.

### NESASM output syntax

The generated analysis listings use NESASM's `.org` and `.db` directives,
semicolon comments, standard 6502 mnemonics and NESASM label placement
(bare labels at column 1). They deliberately do not emit ca65-only constructs
such as `.segment`, `.byte`, `.incbin` or linker directives. The supplied
NESASM source confirms `.org`, `.db`, `.dw`, `.include` and `.incbin` are
native pseudo-operations; `.byte` is not used as an alias for `.db`.

## NESASM 3.1 output and CHR PCX atlases

For MMC1/MMC3 mapper analysis, NERD emits separate bank/window assembly listings
under `PRG_NESASM/`. The listings use NESASM-style 6502 source, `.ORG`, and
`.BYTE` directives; labels are globally scoped and qualified by physical bank
and CPU window. They are analysis views, not the canonical byte-exact rebuild
input. The lossless PRG bank listings and `chr.bin` remain the baseline used by
the verifier.

CHR-ROM is exported as one indexed PCX atlas per physical 1 KiB CHR bank under
`CHR/`, with matching NESASM source under `CHR_NESASM/`. Each atlas is 64x64
pixels (8x8 tiles), with pixel indices 0..3. The PCX contains a 256-entry
palette table for compatibility with NESASM's 8-bit/one-plane PCX decoder;
only four indices are meaningful because NES CHR is 2bpp. The corresponding
source uses NESASM's `.INCHR "CHR/chrNNN.pcx"` pseudo-op, which converts the
image into native 8x8 planar NES tiles. NESASM's `.INCHR` implementation
accepts an entire PCX image or explicit tile-grid dimensions. Its documented
image limit is 1024x768 pixels, so the per-bank atlases remain comfortably
within that limit. The metadata file `chr_tiles.json` describes the tile count
and the supported 256x256 tile-grid indexing range; a 256 KiB CHR image itself
contains 16,384 tiles (128x128 tiles), not 65,536.

NESASM 3.1's source defines both `.BYTE` and `BYTE` as byte-emission aliases.
NERD emits `.BYTE` in generated assembly. `.INCHR` is the NESASM PCX-to-CHR
conversion directive. PCX-derived source is intended for NESASM reassembly;
the verifier's initial bit-exact baseline deliberately uses original extracted
`chr.bin` so that PCX conversion does not silently alter bytes if the source
image is edited or the assembler's tile-packing behaviour differs.


## NESASM 3.1 source output

NERD emits a NESASM-oriented source view alongside its canonical extracted ROM binaries:

- `PRG/prg000.asm` onward: one file per physical 8 KiB PRG bank (32 files for 256 KiB, 64 for 512 KiB).
- `CHR/chr000.pcx` onward: one indexed PCX per physical 1 KiB CHR bank (128 files for 128 KiB, 256 for 256 KiB). Each full-bank PCX is 64×64 pixels and contains 64 NES 8×8 tiles.
- `CHR_NESASM/chr.asm`: groups eight PCX atlases into each 8 KiB CHR bank and invokes NESASM's `.incchr` directive.
- `smb3_nesasm.asm`: top-level NESASM 3.1 entry point including all PRG and CHR source.

The supplied NESASM 3.1 source was inspected, including `source/inst.h`, `source/command.c`, `source/pcx.c`, `source/nes.c`, `source/defs.h`, and `usage.txt`. The actual directive is `INCCHR` / `.INCCHR` (not `INCHR`); it accepts a PCX filename alone to consume the complete image, or optional tile-grid extraction arguments. Its PCX loader accepts 8-bit, one-plane indexed PCX files, and its NES tile packer uses only the low two bits of each pixel index. Accordingly, NERD writes a 256-entry PCX palette but uses pixel indices 0–3 only: NES CHR remains 2bpp and cannot encode 256 independent colours.

NESASM's `BANK` and `ORG` select an 8 KiB ROM bank and CPU/PPU page; directives are emitted with indentation so the assembler parses dotted pseudo-instructions rather than treating them as local symbols. `.BYTE` is supported by the supplied source. The CHR master source assigns CHR banks after the PRG 8 KiB bank range.

Indirect 6502 operands are rendered in NESASM bracket notation (`[$xx,X]`, `[$xx],Y`, and `[$xxxx]`) rather than ca65-style parentheses.

The raw `header.bin`, `prg.bin`, and `chr.bin` remain the canonical byte-exact baseline inputs. The generated NESASM project is a separate source view; use NESASM itself to assemble edited listings.
