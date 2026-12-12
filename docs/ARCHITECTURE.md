# Architecture

NERD's build pipeline is NESASM-native. It does not invoke cc65, da65, ca65 or ld65.

## Pipeline

1. `rom.py` parses iNES/NES 2.0 sizes and splits the exact header, optional trainer, PRG and CHR payloads.
2. PRG is split into physical 8 KiB banks. `disasm6502.py` emits recognised CDL-marked instructions and preserves all remaining bytes as `.BYTE` directives in NESASM source.
3. MMC1/MMC3 ROMs additionally pass through `mapper_flow.py`, which tracks abstract mapper-register state and records reachable physical-bank/CPU-address mappings.
4. CHR is decoded from native NES 2bpp tile planes into indexed PCX atlases, one PCX per 1 KiB physical CHR segment. `CHR_NESASM/chr.asm` groups eight such images per NESASM 8 KiB bank and uses `.INCCHR`.
5. `smb3_nesasm.asm` is the top-level NESASM 3.1 project. `build.py` invokes NESASM with `-raw`.
6. NERD prepends the exact original header and optional trainer to the assembler's PRG+CHR payload, then verifies SHA-256 equality.

## Why `-raw` is used

NESASM's `.INESPRG`, `.INESCHR`, `.INESMAP` and `.INESMIR` directives describe standard header fields, but an original ROM may contain reserved bits or NES 2.0 metadata that those directives do not reproduce. NERD therefore asks NESASM for a headerless payload and restores the original header/trainer bytes verbatim. This keeps assembly output authoritative for PRG and CHR while preserving the original container metadata.

## Bank layout

NESASM numbers physical ROM banks in 8 KiB units. Supported maximums are 512 KiB PRG (64 banks) and 256 KiB CHR (32 banks), for 96 total physical banks. PRG source is `PRG/prg000.asm` through `prg063.asm`; CHR PCX files are `CHR/chr000.pcx` through `chr255.pcx` at the maximum CHR size.

## CHR conversion

Each NES tile is 8×8 pixels and 16 bytes: eight low-plane row bytes followed by eight high-plane row bytes. NERD converts each 1 KiB/64-tile chunk into an 8×8 tile atlas (64×64 pixels). Pixel values are 0–3. The PCX has a 256-entry palette table for compatibility with the assembler's indexed PCX reader, but the NES CHR data remains 2bpp and stores only four indices per tile.

## Main modules

| Module | Responsibility |
|---|---|
| `nerd/core/rom.py` | Header parsing, extraction, PRG source, PCX generation and NESASM project generation. |
| `nerd/core/disasm6502.py` | 6502 decoding and NESASM source formatting. |
| `nerd/core/mapper.py` | MMC1/MMC3 bank mapping helpers. |
| `nerd/core/mapper_flow.py` | Mapper-register abstract state and control-flow exploration. |
| `nerd/core/build.py` | NESASM invocation, payload packaging and SHA-256 verification. |
| `nerd/core/tools.py` | NESASM executable discovery for CLI and GUI. |
| `nerd/core/cdl.py` | Mesen CDL parsing and code/data classification input. |

## Verification boundary

A successful verification proves the assembled project reproduces the exact input bytes. It does not by itself prove every code/data classification or mapper-flow inference is semantically correct. CDL coverage and static analysis affect readability and analysis quality; byte preservation is checked independently by the final hash comparison.
