"""
iNES / NES 2.0 header parsing and ROM splitting.

Reads the 16-byte header at the front of a .nes file to work out exactly
how large the PRG-ROM and CHR-ROM areas are, then slices the file into
header.bin / (trainer.bin) / prg.bin / chr.bin, generalizing the fixed
32KB+16KB assumption a hand-written splitter would otherwise hard-code.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

INES_MAGIC = b"NES\x1a"
HEADER_SIZE = 16
TRAINER_SIZE = 512
PRG_BANK_SIZE = 16384  # 16 KiB
CHR_BANK_SIZE = 8192  # 8 KiB

# NERD's supported cartridge image limits. PRG is analysed linearly only when
# it fits the 6502's upper 32 KiB window; larger images are emitted as exact
# bank-preserving byte source because a mapper-aware control-flow analysis is
# required before treating switched banks as one CPU address space.
MAX_PRG_ROM_SIZE = 512 * 1024
MAX_CHR_ROM_SIZE = 256 * 1024
MAX_LINEAR_PRG_SIZE = 32768


@dataclass(frozen=True)
class INesHeader:
    raw: bytes
    prg_rom_size: int  # bytes
    chr_rom_size: int  # bytes (0 means CHR-RAM, nothing to disassemble/split)
    mapper: int
    has_trainer: bool
    battery_backed: bool
    mirroring: str
    is_nes20: bool
    uses_extended_size: bool  # NES 2.0 byte 9 nonzero, sizes may be undercounted

    @property
    def prg_banks(self) -> int:
        return self.prg_rom_size // PRG_BANK_SIZE

    @property
    def chr_banks(self) -> int:
        return self.chr_rom_size // CHR_BANK_SIZE

    @property
    def fits_linear_disassembly(self) -> bool:
        return self.prg_rom_size <= MAX_LINEAR_PRG_SIZE


def parse_header(data: bytes) -> INesHeader:
    if len(data) < HEADER_SIZE:
        raise ValueError("File is too short to contain a 16-byte iNES header.")
    header = data[:HEADER_SIZE]
    if header[:4] != INES_MAGIC:
        raise ValueError(
            "Not a valid iNES/NES 2.0 ROM, missing the 'NES\\x1a' magic bytes "
            "at offset 0. Is this actually a .nes file?"
        )

    flags6 = header[6]
    flags7 = header[7]
    is_nes20 = (flags7 & 0x0C) == 0x08

    mapper = (flags7 & 0xF0) | (flags6 >> 4)
    has_trainer = bool(flags6 & 0x04)
    battery_backed = bool(flags6 & 0x02)
    mirroring = "four-screen" if (flags6 & 0x08) else ("vertical" if (flags6 & 0x01) else "horizontal")

    prg_units = header[4]
    chr_units = header[5]
    prg_msb = (header[9] & 0x0F) if is_nes20 else 0
    chr_msb = (header[9] >> 4) if is_nes20 else 0
    uses_extended_size = bool(prg_msb or chr_msb)

    def nes20_size(lsb: int, msb: int, unit: int) -> int:
        # NES 2.0: an MSB nibble of $F selects exponent/multiplier encoding.
        if msb == 0x0F:
            exponent = lsb >> 2
            multiplier = (lsb & 0x03) * 2 + 1
            return (2 ** exponent) * multiplier
        return ((msb << 8) | lsb) * unit

    if is_nes20:
        prg_size = nes20_size(prg_units, prg_msb, PRG_BANK_SIZE)
        chr_size = nes20_size(chr_units, chr_msb, CHR_BANK_SIZE)
    else:
        prg_size = prg_units * PRG_BANK_SIZE
        chr_size = chr_units * CHR_BANK_SIZE

    return INesHeader(
        raw=header,
        prg_rom_size=prg_size,
        chr_rom_size=chr_size,
        mapper=mapper,
        has_trainer=has_trainer,
        battery_backed=battery_backed,
        mirroring=mirroring,
        is_nes20=is_nes20,
        uses_extended_size=uses_extended_size,
    )


@dataclass(frozen=True)
class SplitRom:
    header: bytes
    trainer: bytes
    prg: bytes
    chr: bytes
    ines: INesHeader


def split_rom(rom_path: Path) -> SplitRom:
    data = rom_path.read_bytes()
    ines = parse_header(data)

    if ines.prg_rom_size > MAX_PRG_ROM_SIZE:
        raise ValueError(f"PRG-ROM is {ines.prg_rom_size} bytes; NERD supports up to {MAX_PRG_ROM_SIZE} bytes (512 KiB).")
    if ines.chr_rom_size > MAX_CHR_ROM_SIZE:
        raise ValueError(f"CHR-ROM is {ines.chr_rom_size} bytes; NERD supports up to {MAX_CHR_ROM_SIZE} bytes (256 KiB).")

    offset = HEADER_SIZE
    trainer = b""
    if ines.has_trainer:
        trainer = data[offset : offset + TRAINER_SIZE]
        offset += TRAINER_SIZE

    prg = data[offset : offset + ines.prg_rom_size]
    offset += ines.prg_rom_size
    chr_data = data[offset : offset + ines.chr_rom_size]

    if len(prg) != ines.prg_rom_size:
        raise ValueError(
            f"PRG-ROM data is truncated: header declares {ines.prg_rom_size} "
            f"bytes but only {len(prg)} were available in the file."
        )
    if ines.chr_rom_size and len(chr_data) != ines.chr_rom_size:
        raise ValueError(
            f"CHR-ROM data is truncated: header declares {ines.chr_rom_size} "
            f"bytes but only {len(chr_data)} were available in the file."
        )

    return SplitRom(header=ines.raw, trainer=trainer, prg=prg, chr=chr_data, ines=ines)


def write_byte_listing(data: bytes, path: Path, *, label_prefix: str, bytes_per_line: int = 16) -> None:
    """Write lossless NESASM-compatible .BYTE source with stable bank/tile labels."""
    lines = [f"; Generated by NERD. {len(data)} bytes; values are preserved verbatim."]
    for offset in range(0, len(data), bytes_per_line):
        lines.append(f"{label_prefix}_{offset:06X}:")
        chunk = data[offset:offset + bytes_per_line]
        lines.append("    .byte " + ", ".join(f"${value:02X}" for value in chunk))
    path.write_text("\n".join(lines) + "\n")


def _write_indexed_pcx(path: Path, width: int, height: int, pixels: bytes) -> None:
    """Write an 8-bit, one-plane, indexed PCX accepted by NESASM's PCX loader.

    Pixel indices are the native NES 2bpp values 0..3. A full 256-entry
    palette is emitted for PCX compatibility; entries 0..3 are greyscale and
    the remaining entries are reserved/black. NESASM's .incchr performs the
    actual 8x8 tile packing into NES planar 2bpp bytes.
    """
    if len(pixels) != width * height:
        raise ValueError("PCX pixel buffer has an incorrect size")
    if width > 65535 or height > 65535:
        raise ValueError("PCX dimensions exceed the PCX format limit")
    bytes_per_line = width + (width & 1)  # PCX scanlines must be even-sized
    header = bytearray(128)
    header[0] = 0x0A       # manufacturer
    header[1] = 5          # PCX version 3.0+
    header[2] = 1          # RLE encoding
    header[3] = 8          # 8 bits per pixel
    header[4:6] = (0).to_bytes(2, "little")
    header[6:8] = (0).to_bytes(2, "little")
    header[8:10] = (width - 1).to_bytes(2, "little")
    header[10:12] = (height - 1).to_bytes(2, "little")
    header[65] = 1         # one colour plane
    header[66:68] = bytes_per_line.to_bytes(2, "little")
    header[68:70] = (1).to_bytes(2, "little")  # colour/BW
    encoded = bytearray()
    for y in range(height):
        row = pixels[y * width:(y + 1) * width]
        if bytes_per_line != width:
            row += b"\x00"
        i = 0
        while i < len(row):
            value = row[i]
            run = 1
            while i + run < len(row) and row[i + run] == value and run < 63:
                run += 1
            if run > 1 or value >= 0xC0:
                encoded.extend((0xC0 | run, value))
            else:
                encoded.append(value)
            i += run
    palette = bytearray(769)
    palette[0] = 0x0C
    for i in range(256):
        # The source is NES 2bpp: only indices 0..3 are meaningful.
        shade = (i * 85) if i < 4 else 0
        palette[1 + i * 3:1 + i * 3 + 3] = bytes((shade, shade, shade))
    path.write_bytes(bytes(header) + bytes(encoded) + bytes(palette))


def write_chr_disassembly(chr_data: bytes, out_dir: Path) -> list[Path]:
    """Export CHR-ROM as NESASM-ready PCX tile atlases and .incchr source.

    Each 1 KiB physical CHR bank becomes an 8x8 tile atlas (64x64 pixels),
    with pixels represented by NES 2bpp indices 0..3. NESASM's .incchr
    directive converts the PCX atlas back into native planar tile bytes.
    The raw chr.bin remains the canonical byte-exact rebuild input.
    """
    if not chr_data:
        return []
    if len(chr_data) % 16:
        raise ValueError("CHR-ROM size must be a multiple of 16 bytes per tile")
    out_dir.mkdir(parents=True, exist_ok=True)
    pcx_dir = out_dir / "CHR"
    asm_dir = out_dir / "CHR_NESASM"
    pcx_dir.mkdir(parents=True, exist_ok=True)
    asm_dir.mkdir(parents=True, exist_ok=True)
    for stale in pcx_dir.glob("chr[0-9][0-9][0-9].pcx"):
        stale.unlink()
    written: list[Path] = []
    for bank_start in range(0, len(chr_data), 1024):
        bank = chr_data[bank_start:bank_start + 1024]
        bank_index = bank_start // 1024
        tile_count = len(bank) // 16
        columns = 8
        rows = (tile_count + columns - 1) // columns
        width, height = columns * 8, rows * 8
        pixels = bytearray(width * height)
        for local_tile in range(tile_count):
            tile = bank[local_tile * 16:(local_tile + 1) * 16]
            tx, ty = (local_tile % columns) * 8, (local_tile // columns) * 8
            for y in range(8):
                plane0, plane1 = tile[y], tile[y + 8]
                for x in range(8):
                    bit = 7 - x
                    pixels[(ty + y) * width + tx + x] = ((plane0 >> bit) & 1) | (((plane1 >> bit) & 1) << 1)
        pcx_path = pcx_dir / f"chr{bank_index:03d}.pcx"
        _write_indexed_pcx(pcx_path, width, height, bytes(pixels))
        written.append(pcx_path)

    # NESASM uses 8 KiB ROM banks. Eight 1 KiB PCX atlases therefore make
    # one CHR bank. Emit one aggregate source file rather than 128-256 tiny
    # assembly files; each .incchr consumes the complete 64x64 PCX (64 tiles).
    # Remove obsolete per-PCX assembly files from earlier NERD builds.
    for stale in asm_dir.glob("chr[0-9][0-9][0-9].asm"):
        stale.unlink()
    chr_source = asm_dir / "chr.asm"
    chr_lines = ["; NESASM 3.1 CHR-ROM source generated by NERD.",
                 "; Each PCX is one physical 1 KiB CHR bank (64 8x8 tiles).",
                 "; INCCHR is the NESASM directive (not INCHR)."]
    first_chr_bank = len((out_dir / "prg.bin").read_bytes()) // 0x2000 if (out_dir / "prg.bin").exists() else 0
    for group_start in range(0, len(chr_data), 8192):
        nesasm_bank = first_chr_bank + group_start // 8192
        chr_lines.extend(["", f"    .bank {nesasm_bank}", "    .org $0000"])
        for bank_index in range(group_start // 1024, min((group_start + 8192) // 1024, (len(chr_data) + 1023) // 1024)):
            chr_lines.append(f'    .incchr "CHR/chr{bank_index:03d}.pcx"')
    chr_source.write_text("\n".join(chr_lines) + "\n", encoding="ascii")
    written.append(chr_source)

    import json
    tile_count = len(chr_data) // 16
    metadata = {
        "format": "NES-CHR-2bpp-PCX",
        "source_bytes": len(chr_data),
        "tile_count": tile_count,
        "tile_width_pixels": 8,
        "tile_height_pixels": 8,
        "bytes_per_tile": 16,
        "bitplanes": 2,
        "pixel_indices_per_tile": 4,
        "pixel_index_range": [0, 3],
        "pcx_count": (len(chr_data) + 1023) // 1024,
        "pcx_bank_size_bytes": 1024,
        "pcx_tiles_per_full_file": 64,
        "pcx_dimensions_full_bank": [64, 64],
        "maximum_tile_grid": [256, 256],
        "maximum_supported_tile_grid": [256, 256],
        "maximum_describable_tiles": 65536,
        "pcx_palette_entries": 256,
        "meaningful_pcx_indices": 4,
        "palette_note": "A 256-entry PCX palette is included, but NES CHR stores only 2bpp indices 0..3; actual displayed colours are selected by NES palette RAM and attributes and are not encoded in CHR.",
        "nesasm_directive": ".incchr",
        "note": "The 256-entry PCX palette is a file-format palette. NES CHR stores four pixel indices per tile; displayed RGB colours are selected by NES palette RAM and attributes."
    }
    metadata_path = out_dir / "chr_tiles.json"
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    written.append(metadata_path)
    return written


def write_prg_bank_listings(prg_data: bytes, out_dir: Path, cdl: bytes | None = None) -> list[Path]:
    """Write one NESASM source file per physical 8 KiB PRG bank.

    Files are named prg000.asm..prg063.asm for the supported 512 KiB maximum.
    Each file selects the corresponding NESASM 8 KiB ROM bank and uses an
    $8000 analysis origin. CDL-marked instructions are decoded; unmarked and
    unknown bytes remain .byte directives so the listing never guesses data
    into executable code. The original prg.bin remains the byte-exact source
    for verification/reconstruction.
    """
    from . import disasm6502

    if len(prg_data) % 0x2000:
        raise ValueError("PRG-ROM size must be a multiple of 8 KiB for NESASM bank output")
    bank_dir = out_dir / "PRG"
    bank_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("prg_bank*.s", "prg[0-9][0-9][0-9].asm"):
        for stale in bank_dir.glob(pattern):
            stale.unlink()
    written: list[Path] = []
    for bank_start in range(0, len(prg_data), 0x2000):
        bank_index = bank_start // 0x2000
        bank = prg_data[bank_start:bank_start + 0x2000]
        instructions = disasm6502.disassemble_cdl_bank(
            bank, 0x8000, bank_start, cdl
        )
        path = bank_dir / f"prg{bank_index:03d}.asm"
        disasm6502.write_nesasm_listing(
            instructions, path, bank=bank_index, cpu_start=0x8000,
            mapper="physical 8 KiB bank", slot=0x8000,
        )
        source = path.read_text(encoding="ascii")
        path.write_text(
            f"    .bank {bank_index}\n" + source,
            encoding="ascii",
        )
        written.append(path)
    return written



def write_nesasm_project(split: SplitRom, out_dir: Path, prg_sources: list[Path]) -> Path:
    """Write a top-level NESASM 3.1 source file including generated PRG/CHR assets."""
    if split.ines.mapper > 255:
        raise ValueError("NESASM 3.1 supports only 8-bit mapper identifiers in its iNES header directives")
    if split.ines.prg_rom_size % 0x4000 or split.ines.chr_rom_size % 0x2000:
        raise ValueError("NESASM 3.1 header directives require PRG 16 KiB and CHR 8 KiB units")
    mirroring = 2 if split.header[6] & 0x08 else (1 if split.header[6] & 0x01 else 0)
    lines = [
        "; NERD-generated NESASM 3.1 project entry point.",
        "; The raw header.bin is retained separately for exact-header verification.",
        f"    .inesprg {split.ines.prg_rom_size // 0x4000}",
        f"    .ineschr {split.ines.chr_rom_size // 0x2000}",
        f"    .inesmap {split.ines.mapper}",
        f"    .inesmir {mirroring}",
        "",
        "; Physical 8 KiB PRG banks (prg000.asm through prgNNN.asm).",
    ]
    lines.extend(f'    .include "PRG/{path.name}"' for path in prg_sources)
    if split.chr:
        lines += ["", "; CHR-ROM PCX atlases, packed by NESASM INCCHR.",
                  '    .include "CHR_NESASM/chr.asm"']
    entry = out_dir / "smb3_nesasm.asm"
    entry.write_text("\n".join(lines) + "\n", encoding="ascii")
    return entry


def write_split(split: SplitRom, out_dir: Path) -> list[Path]:
    """Write header.bin / trainer.bin / prg.bin / chr.bin. Returns the paths written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []

    header_path = out_dir / "header.bin"
    header_path.write_bytes(split.header)
    written.append(header_path)

    if split.trainer:
        trainer_path = out_dir / "trainer.bin"
        trainer_path.write_bytes(split.trainer)
        written.append(trainer_path)

    prg_path = out_dir / "prg.bin"
    prg_path.write_bytes(split.prg)
    written.append(prg_path)

    if split.chr:
        chr_path = out_dir / "chr.bin"
        chr_path.write_bytes(split.chr)
        written.append(chr_path)

    return written


def read_byte_listings(paths: list[Path]) -> bytes:
    """Reconstruct bytes from NERD's generated, editable .byte listing files."""
    import re

    output = bytearray()
    for path in paths:
        for line_number, line in enumerate(path.read_text().splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith(";") or stripped.endswith(":"):
                continue
            if stripped.lower().startswith((".bank ", ".org ")):
                continue
            directive = stripped[:4].lower()
            if directive not in (".db ", ".by ") and not stripped.lower().startswith(".byte "):
                raise ValueError(f"Unsupported directive in {path.name}:{line_number}: {stripped}")
            values = stripped.split(None, 1)[1].split(",")
            for value in values:
                token = value.strip()
                if not re.fullmatch(r"\$[0-9A-Fa-f]{2}", token):
                    raise ValueError(f"Invalid byte value in {path.name}:{line_number}: {token}")
                output.append(int(token[1:], 16))
    return bytes(output)
