# Usage Guide

## Requirements

- Python 3.10+ (when running from source).
- NESASM 3.1 available as `nesasm` or `nesasm.exe` on `PATH`.
- Optional: Mesen 2 to produce a Code/Data Log (CDL), improving code/data classification.

NERD does **not** require cc65, `da65`, `ca65` or `ld65`.

## 1. Generate a CDL (recommended)

1. Open the exact ROM revision in Mesen 2.
2. Open **Debug → Debugger**.
3. Play through menus, levels, transitions and other code paths to increase coverage.
4. In the debugger's Code/Data Logger menu, save the CDL next to the ROM.

A CDL is optional. Without one, bytes not confidently classified as code remain `.BYTE` data, preserving them without inventing instruction boundaries.

## 2. Run NERD

Full generation, assembly and verification:

```powershell
nerd run "D:\Games\SMB3\smb3.nes" --cdl "D:\Games\SMB3\smb3.cdl" -o "D:\Games\SMB3\Disassembly"
```

Generate source without assembling:

```powershell
nerd disasm "D:\Games\SMB3\smb3.nes" --cdl "D:\Games\SMB3\smb3.cdl" -o "D:\Games\SMB3\Disassembly"
```

Assemble an existing generated project and verify it against its original ROM:

```powershell
nerd verify "D:\Games\SMB3\Disassembly" "D:\Games\SMB3\smb3.nes"
```

Check the assembler dependency:

```powershell
nerd check
```

## 3. Generated project layout

```text
Disassembly/
├── PRG/
│   ├── prg000.asm
│   ├── prg001.asm
│   └── ...
├── CHR/
│   ├── chr000.pcx
│   ├── chr001.pcx
│   └── ...
├── CHR_NESASM/
│   └── chr.asm
├── smb3_nesasm.asm
├── header.bin
├── trainer.bin       (only when present)
├── prg.bin
├── chr.bin           (only when present)
└── mapper_flow.json  (MMC1/MMC3 only)
```

There is one PRG source file per physical 8 KiB bank: 32 files for 256 KiB and 64 files for 512 KiB. There is one PCX file per 1 KiB CHR segment: normally 128 for 128 KiB and 256 for 256 KiB. The CHR master source groups eight PCX files into each 8 KiB CHR bank using `.incchr`.

## 4. Editing and rebuilding

Edit `PRG/prgNNN.asm` for program/data changes and the corresponding `CHR/chrNNN.pcx` files for graphics changes. The top-level `smb3_nesasm.asm` includes the PRG files and `CHR_NESASM/chr.asm`.

NERD runs NESASM with `-raw`, then restores the original header and optional trainer verbatim. It checks the resulting complete ROM using SHA-256. A successful match means the assembled project reproduces the original file byte-for-byte. After editing, a mismatch is expected unless the changes happen to preserve all original bytes.

## 5. CHR format notes

Each NES tile is 8×8 pixels and 16 bytes in 2bpp planar format. Each 1 KiB PCX atlas contains 64 tiles arranged 8×8 (64×64 pixels). PCX files have a 256-entry palette table, but only pixel indices 0–3 are meaningful to NES CHR; the NES does not store 256 independent colours per tile.

## Troubleshooting

- **`[MISSING] nesasm`:** install NESASM 3.1, add its executable directory to `PATH`, and open a new terminal.
- **PCX cannot be opened:** check that the relative `CHR/chrNNN.pcx` paths remain intact under the project directory.
- **Assembler reports bank overflow:** do not change the generated `.bank`/`.org` layout without checking the physical 8 KiB bank boundaries.
- **Hash mismatch after editing:** this is normal when the assembly or PCX assets have changed. If no edits were made, inspect the first NESASM error/warning and verify that all generated PCX assets are present.
