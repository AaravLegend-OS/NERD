"""
Parsing of NES Code/Data Logger (.cdl) files, as exported by Mesen 2's
debugger, and conversion into da65 RANGE directives.

A CDL file stores one status byte per ROM byte, recording how the emulator
saw that byte used at runtime (executed as an opcode, read as data, ...).
da65 uses this to disassemble code and data far more accurately than blind
linear disassembly would.

Mesen 2's "CDLv2" layout begins with a 9-byte header: the 5-byte ASCII
signature "CDLv2" followed by a little-endian CRC32 of the PRG-ROM, then
one status byte per PRG-ROM byte, then one status byte per CHR-ROM byte.
NERD recognizes this signature when present and cross-checks the embedded
CRC32 against the PRG data you're disassembling. This catches "wrong CDL
for this ROM" mistakes before they produce a garbled disassembly, rather
than silently mis-aligning by a few bytes. For any other CDL layout, NERD
falls back to inferring the header size from the file's total length,
which is the part that actually matters for correctness.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from pathlib import Path

CODE_FLAG = 0x01
CDLV2_MAGIC = b"CDLv2"
CDLV2_HEADER_SIZE = 9  # 5-byte magic + 4-byte little-endian CRC32 of PRG-ROM


@dataclass(frozen=True)
class CdlRange:
    start: int
    end: int
    type: str  # "Code" or "ByteTable", the only two da65 RANGE types NERD emits


@dataclass(frozen=True)
class CdlHeaderInfo:
    header_size: int
    format: str  # "CDLv2" or "unknown"
    crc_ok: bool | None  # None when there's nothing to check (non-CDLv2 file)


def inspect_header(cdl_path: Path, prg_data: bytes, chr_size: int) -> CdlHeaderInfo:
    """Work out how many header bytes precede the per-byte status data.

    `prg_data` must be the actual PRG-ROM bytes (e.g. `split.prg`), not just
    a size, since the CDLv2 CRC check needs the real ROM content to compare
    against, not the CDL file's own per-byte flag data.
    """
    data = cdl_path.read_bytes()

    if data[:5] == CDLV2_MAGIC:
        stored_crc = int.from_bytes(data[5:9], "little")
        actual_crc = zlib.crc32(prg_data)
        return CdlHeaderInfo(header_size=CDLV2_HEADER_SIZE, format="CDLv2", crc_ok=(actual_crc == stored_crc))

    header_size = len(data) - (len(prg_data) + chr_size)
    if header_size < 0:
        raise ValueError(
            f"'{cdl_path.name}' ({len(data)} bytes) is smaller than this ROM's "
            f"PRG+CHR size ({len(prg_data) + chr_size} bytes), this CDL file doesn't "
            "appear to match this ROM."
        )
    return CdlHeaderInfo(header_size=header_size, format="unknown", crc_ok=None)


def load_prg_cdl(cdl_path: Path, prg_size: int, header_size: int) -> bytes:
    """Read just the PRG-ROM portion of a CDL file's per-byte status flags."""
    data = cdl_path.read_bytes()
    end = header_size + prg_size
    if len(data) < end:
        raise ValueError(
            f"'{cdl_path.name}' is too short to contain {prg_size} PRG status bytes after a {header_size}-byte header."
        )
    return data[header_size:end]


def extract_ranges(prg_cdl: bytes, start_addr: int) -> list[CdlRange]:
    """Collapse a run of per-byte CDL flags into contiguous Code/ByteTable ranges."""
    ranges: list[CdlRange] = []
    current_type: str | None = None
    start_offset = 0

    for i, byte in enumerate(prg_cdl):
        t = "Code" if (byte & CODE_FLAG) else "ByteTable"
        if t != current_type:
            if current_type is not None:
                ranges.append(CdlRange(start_offset + start_addr, i - 1 + start_addr, current_type))
            current_type = t
            start_offset = i

    if current_type is not None:
        ranges.append(CdlRange(start_offset + start_addr, len(prg_cdl) - 1 + start_addr, current_type))

    return ranges
