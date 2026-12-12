# Usage Guide

This covers everything from getting a CDL log out of Mesen 2 through to iterating on a disassembly. For *why* things work this way, see [ARCHITECTURE.md](ARCHITECTURE.md). For turning NERD into a standalone executable, see [BUILDING.md](BUILDING.md).

## Contents

- [Step 1: Generate a CDL log in Mesen 2](#step-1-generate-a-cdl-log-in-mesen-2-highly-recommended)
- [Step 2: Run NERD](#step-2-run-nerd)
- [CLI reference](#cli-reference)
- [GUI reference](#gui-reference)
- [Output files reference](#output-files-reference)
- [Troubleshooting](#troubleshooting)
- [Example workflows](#example-workflows)

## Step 1: Generate a CDL log in Mesen 2 (highly recommended)

A Code/Data Log records, at runtime, which ROM bytes the CPU actually executed as instructions versus read as data. Without one, `da65` has to guess, and for anything beyond trivial code, it guesses wrong often enough that `ca65` fails to reassemble the result at all (see [Troubleshooting](#reassembly-fails-with-a-range-error-or-similar-without-a-cdl-file)). Generating a CDL log is a few minutes of playing the game; skipping it usually costs more time than that in debugging a failed rebuild.

1. Launch **Mesen 2** and open your ROM.
2. Open the debugger: **Debug → Debugger**, or `Ctrl+D`.
3. Play through as much of the game as you can: visit menus, play multiple levels, let deaths/game-overs happen, let music loop, exercise as many code paths as possible. The CDL only knows about code that actually ran.
4. In the debugger window's file/disk menu, go to **Code/Data Logger → Save CDL data as...**
5. Save it next to your ROM (e.g. `game.cdl` alongside `game.nes`).

(Exact menu wording/placement can drift slightly between Mesen versions, look for "Code/Data Logger" under the debugger's file menu if the above doesn't match exactly.)

You can re-open the same ROM later, load more debugger sessions, and re-save the CDL to accumulate more coverage: Mesen merges newly-observed code/data into the existing log rather than starting over, so playing more of the game and re-saving only improves the result.

## Step 2: Run NERD

```bash
nerd run game.nes --cdl game.cdl -o build/
```

This splits the ROM, converts the CDL into `da65` ranges, disassembles, reassembles, and reports whether the rebuild is bit-exact, all in one step. See below for doing these individually, and for what to do once you have a working `build/` directory (editing `prg.s` and re-verifying).

## CLI reference

```
nerd [--version] <command> [args]
```

Running `nerd` with **no arguments at all** launches the GUI. Everything below is for the CLI specifically.

### `nerd run <rom> [options]`

Split, disassemble, reassemble, and verify in one step.

| Flag | Description |
| --- | --- |
| `rom` | Path to the `.nes` file (positional, required). |
| `-o, --output PATH` | Output directory. Default: `nerd_output`. |
| `-c, --cdl PATH` | Path to a Mesen 2 `.cdl` file. Optional but highly recommended. |
| `--cdl-header-size N` | Override the auto-detected CDL header size, in bytes. You shouldn't need this for a genuine Mesen 2 `CDLv2` export, it exists for CDL files from other/older tools that don't carry the `CDLv2` signature NERD otherwise auto-detects. |
| `--no-verify` | Stop after disassembly; skip the reassemble/verify step. |

Exit codes: `0` bit-exact match, `1` pipeline error (bad path, `da65`/`ca65`/`ld65` failure, unsupported ROM shape), `2` the rebuild succeeded but didn't match the original, useful for scripting/CI (`nerd run game.nes --cdl game.cdl -o build/ && echo verified`).

### `nerd disasm <rom> [options]`

Same as `run`, but stops after producing `prg.s`/`main.s`/`nes.cfg`, no reassembly. Same `-o`/`-c`/`--cdl-header-size` flags as `run`. Useful if you only want the disassembly to read, or want to inspect/edit `game.info` before reassembling.

### `nerd verify <project_dir> <rom>`

Reassembles an existing project directory (one that already has `main.s`/`nes.cfg` in it, from a prior `disasm` or `run`) and checks the result against `rom`. This is what lets you edit `prg.s` by hand and re-check bit-exactness without re-running the disassembly step:

```bash
nerd disasm game.nes --cdl game.cdl -o build/
# ... edit build/prg.s ...
nerd verify build/ game.nes   # will NOT be bit-exact anymore once you've actually changed something, by design
```

### `nerd check`

Reports whether `da65`, `ca65`, and `ld65` are found on `PATH`, with their resolved paths. Exit code `0` if all three are found, `1` otherwise. Good first step if anything else fails unexpectedly.

### `nerd gui`

Explicitly launch the GUI (equivalent to running `nerd` with no arguments, this subcommand exists mainly so `nerd gui` is discoverable from `--help`).

### `nerd --version`

Prints the installed NERD version.

## GUI reference

Launch with `nerd` (no arguments) or `nerd gui`.

**1. Inputs**
- **ROM file (.nes)**: required. Selecting a ROM auto-fills the output folder as `<romname>_nerd` next to it if you haven't set one yet.
- **CDL file (optional)**: see [Step 1](#step-1-generate-a-cdl-log-in-mesen-2-highly-recommended) above for why you generally want this.
- **Output folder**: where every generated file goes.

**2. Run**
- **Disassemble**: split + CDL processing + `da65`, equivalent to `nerd disasm`.
- **Reassemble && Verify**: `ca65`/`ld65` + SHA-256 compare, equivalent to `nerd verify`. Disabled until a disassembly has completed in this session.
- **Run Full Pipeline**: both steps back to back, equivalent to `nerd run`.

All three run on a background thread, so the window stays responsive; the progress bar animates while a job is running.

**Log pane** shows the same messages the CLI prints to stdout, live.

**Status bar** (bottom): left side shows the current job state; right side shows whether `da65`/`ca65`/`ld65` were found (**Tools → Check Dependencies** to refresh).

**Help menu**: the educational-use notice and an About dialog with the same information.

## Output files reference

Written into your chosen output directory:

| File | What it is |
| --- | --- |
| `header.bin` | The original 16-byte iNES/NES 2.0 header. |
| `trainer.bin` | The 512-byte trainer block, only written if the ROM has one. |
| `prg.bin` | Raw PRG-ROM bytes, exactly as extracted from the ROM. |
| `chr.bin` | Raw CHR-ROM bytes retained for reference; CHR-RAM games have no CHR-ROM file. |
| `CHR/chrNNN.s` | Editable 1 KiB CHR source banks, with one `.byte` record per 16-byte NES 2bpp tile. |
| `PRG/prg_bankNNN.s` | For PRG images larger than 32 KiB, editable 16 KiB bank listings that preserve every byte. |
| `game.info` | The generated `da65` config: start address, standard PPU/APU/vector labels, and (if a CDL was provided) the `RANGE` directives derived from it. Safe to hand-edit before reassembling. |
| `prg.s` | `da65`'s disassembly output: this is the file you actually read/edit. |
| `main.s` | The top-level `ca65` source that stitches `header.bin` (+ `trainer.bin` if present) + `prg.s` + `chr.bin` (if present) into segments. |
| `nes.cfg` | The `ld65` linker config matching `main.s`'s segments. |
| `main.o` | Intermediate object file from `ca65`. Not needed after linking. |
| `output.nes` | The reassembled ROM: compare against your original to confirm bit-exactness. |

## Troubleshooting

#### `[MISSING] da65` / `ca65` / `ld65` when running `nerd check`

The `cc65` suite isn't installed or isn't on `PATH`. See the README's [Getting Started](../README.md#getting-started) section for install steps per platform. This is a system-level dependency NERD orchestrates but doesn't bundle, true whether you're running from source or a prebuilt NERD executable.

#### Reassembly fails with a "Range error" (or similar) without a CDL file

This means `da65`, without any runtime trace to go on, disassembled part of a data table as if it were code, commonly producing a phantom branch instruction whose target ends up further away than an 8-bit relative offset can reach once `ca65` tries to re-encode it. This is expected for anything beyond trivial code; see [Step 1](#step-1-generate-a-cdl-log-in-mesen-2-highly-recommended). Fix: provide `--cdl`.

#### `WARNING: the CRC32 embedded in this CDL file does not match prg.bin`

The `.cdl` file's embedded checksum doesn't match the PRG-ROM you're disassembling, almost always because the CDL was logged against a different ROM, a different revision/region of the same game, or a different build. NERD still proceeds (the ranges just might be misaligned), but you should treat the disassembly's accuracy with suspicion until you regenerate the CDL against the exact ROM file you're disassembling.

#### PRG-ROM larger than 32 KiB

NERD supports PRG images up to 512 KiB by writing separate 16 KiB editable `.byte` source files for banked PRG images. These preserve every byte and are used by `nerd verify` to rebuild and SHA-256-check the ROM. They are not yet mapper-aware semantic instruction disassemblies: switched banks may occupy the same CPU addresses, so control-flow analysis requires mapper-specific runtime mapping. CHR-ROM up to 256 KiB is emitted as 1 KiB source files containing 16-byte 2bpp tile records.

NERD also decodes the NES 2.0 PRG/CHR size fields, including the exponent/multiplier form, within the supported size limits.

#### GUI won't launch: `_tkinter.TclError` or `ModuleNotFoundError: No module named 'tkinter'`

Tkinter isn't installed. On some Linux distributions it's a separate system package from Python itself: `sudo apt install python3-tk`. Windows/macOS python.org installers bundle it.

#### `No main.s found in ...`

You ran `nerd verify` (or clicked **Reassemble && Verify**) on a directory that doesn't have a completed `nerd disasm`/`nerd run` in it yet.

## Example workflows

**Quick look at a homebrew ROM, no CDL on hand yet:**

```bash
nerd disasm my_homebrew.nes -o build/
less build/prg.s
```

**The recommended full round-trip:**

```bash
nerd run my_game.nes --cdl my_game.cdl -o build/
```

**Iterating on a modification:**

```bash
nerd disasm game.nes --cdl game.cdl -o build/
# confirm your starting point is sound before changing anything:
nerd verify build/ game.nes
# now make your changes in build/prg.s, then rebuild as often as you like:
nerd verify build/ game.nes   # will differ from the original now, that's expected once you've changed something
```

At this point `build/output.nes` is your modified ROM. If you plan on sharing the modification, consider distributing it as an IPS/BPS patch against the original rather than the full ROM (see the README's educational-use note).

**Scripting / CI:**

```bash
nerd run game.nes --cdl game.cdl -o build/
case $? in
  0) echo "bit-exact" ;;
  2) echo "rebuilt but doesn't match, investigate build/prg.s" ; exit 1 ;;
  *) echo "pipeline failed" ; exit 1 ;;
esac
```

## Extended mapper and CHR output

NERD's extended bank-analysis path recognises mapper 1 (MMC1) and mapper 4
(MMC3) for PRG images larger than 32 KiB. It writes physical-bank byte sources
under `PRG/` for exact reconstruction and CPU-addressed, NESASM-syntax analysis
listings under `PRG_NESASM/`. MMC3 banks are 8 KiB; MMC1 banks are 16 KiB.
The generated address views document possible bank placements rather than
claiming that a single static mapping describes every runtime register state.

When a Mesen CDL is supplied, bytes marked as executed are decoded using the
official 6502 instruction set. Unmarked bytes and undocumented opcodes remain
`.db` directives. This avoids silently treating arbitrary data as executable
code. Without a CDL, mapper-aware listings remain lossless data directives;
use a matching runtime CDL to obtain reliable code/data classification.

CHR output is written in two forms:

* `CHR/chrNNN.asm`: native NES planar 2bpp bytes as NESASM `.db` directives.
* `CHR_8bpp/chrNNN.8bpp`: expanded row-major 8x8 pixel records, one byte per
  pixel (64 bytes per tile). The values are 0..3 because standard NES CHR
  stores two bitplanes. The byte-wide format can represent 256 indices, but
  CHR data alone does not provide a 256-colour palette; NES palette RAM and
  attribute selection are separate runtime data. The 256 KiB CHR limit holds
  up to 16,384 standard 8x8 tiles (128 x 128 tiles in a square atlas).

The `.asm` files in `PRG_NESASM/` are analysis/disassembly listings. The exact
reconstruction path continues to use the editable raw-byte bank sources, so
unsupported opcodes, data tables, and mapper ambiguity cannot corrupt the
round-trip image. The current build verifier reconstructs the original image
and checks SHA-256; NESASM listings are not yet the active linker input.

### MMC1 / MMC3 bank-aware listings and NESASM syntax

For mapper 1 (MMC1) and mapper 4 (MMC3), `nerd disasm` also writes
`PRG_NESASM/` listings for each physical PRG bank and each CPU window in which
that bank can appear. MMC1 uses 16 KiB banks and MMC3 uses 8 KiB banks. Labels
are scoped by physical bank and CPU window, so the same CPU address in two
switchable banks cannot accidentally share a label. References are symbolic
only when their target is resolvable inside the same bank/window view.

Supply a Mesen CDL file with `-c path/to/game.cdl` to identify executable
bytes. NERD decodes official 6502 instructions only where the CDL marks the
complete instruction as code. Other bytes are emitted as NESASM `.db` data.
Without a CDL, the mapper listings intentionally remain `.db` data because
linear sweeping banked ROM can misinterpret level, graphics, sound, and pointer
tables as instructions.

The NESASM listing dialect uses `.org`, `.db`, labels, and standard 6502
mnemonics. The editable lossless PRG bank source in `PRG/` remains authoritative
for NERD's automatic byte-for-byte reconstruction; mapper listings are
bank-specific analysis views and should not all be assembled together.

CHR-ROM is emitted as native 2bpp tile records (16 bytes per 8x8 tile), plus
an 8-bit indexed-pixel view whose values are 0-3. `CHR/tiles.json` documents
tile indexing and supports atlas layouts up to 256x256 tiles. NES CHR itself
cannot encode 256 colours per tile: each 2bpp tile has four pixel indices, and
palette RAM/attributes supply the visible colours separately.
