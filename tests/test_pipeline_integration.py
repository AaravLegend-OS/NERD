"""
End-to-end integration test: builds a tiny synthetic ROM in memory, runs it
through the full split -> disassemble -> reassemble -> verify pipeline using
the *real* da65/ca65/ld65, and checks the rebuild is bit-exact.

This exists because none of the three real bugs found while building NERD
(da65 rejecting a duplicate input filename, a CRC check comparing the wrong
bytes, main.s silently dropping the trainer block) were things the
pure-logic unit tests could have caught. Only actually running the
toolchain surfaced them.

Skipped automatically if cc65 isn't on PATH (e.g. a contributor's machine
without it installed); CI installs cc65 specifically so this runs there.
Uses only synthetic, generated-in-memory ROM data, no copyrighted game
content is used or required.
"""

from pathlib import Path

import pytest

from nerd.core.pipeline import Pipeline, PipelineConfig
from nerd.core.tools import missing_tools

_missing = missing_tools()
pytestmark = pytest.mark.skipif(bool(_missing), reason=f"cc65 tools not on PATH: {_missing}")


def _make_rom(prg_banks: int = 1, chr_banks: int = 1, trainer: bool = False, prg_fill: int = 0xEA) -> bytes:
    flags6 = 0x04 if trainer else 0x00
    header = bytes([0x4E, 0x45, 0x53, 0x1A, prg_banks, chr_banks, flags6, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    data = header
    if trainer:
        data += bytes(512)
    data += bytes([prg_fill]) * (prg_banks * 16384)  # NOPs, trivial to disassemble even with no CDL
    data += bytes([0x00]) * (chr_banks * 8192)
    return data


@pytest.mark.parametrize(
    "prg_banks,chr_banks,trainer",
    [
        (2, 1, False),  # 32KB PRG / 8KB CHR, STARTADDR $8000
        (1, 1, False),  # 16KB PRG / 8KB CHR, STARTADDR $C000
        (1, 0, False),  # CHR-RAM (no chr.bin at all)
        (1, 1, True),  # trainer block present
    ],
)
def test_full_pipeline_bit_exact(tmp_path: Path, prg_banks: int, chr_banks: int, trainer: bool) -> None:
    rom_path = tmp_path / "synthetic.nes"
    rom_path.write_bytes(_make_rom(prg_banks=prg_banks, chr_banks=chr_banks, trainer=trainer))

    cfg = PipelineConfig(rom_path=rom_path, output_dir=tmp_path / "build")
    pipeline = Pipeline(cfg, log=lambda _msg: None)

    pipeline.run_disassembly()
    assert pipeline.run_build_and_verify() is True


def test_banked_prg_and_chr_source_round_trip_without_cc65(tmp_path: Path) -> None:
    # 64 KiB PRG forces the bank-preserving source path. This path deliberately
    # does not need cc65 because it reconstructs editable .byte source listings.
    prg_banks = 4
    chr_banks = 2
    header = bytes([0x4E, 0x45, 0x53, 0x1A, prg_banks, chr_banks, 0x10, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    prg = bytes((i * 7) & 0xFF for i in range(prg_banks * 16384))
    chr_data = bytes((i * 13) & 0xFF for i in range(chr_banks * 8192))
    rom_path = tmp_path / "banked.nes"
    rom_path.write_bytes(header + prg + chr_data)

    output = tmp_path / "project"
    pipeline = Pipeline(PipelineConfig(rom_path=rom_path, output_dir=output), log=lambda _msg: None)
    pipeline.run_disassembly()

    assert len(list((output / "PRG").glob("prg_bank*.s"))) == prg_banks
    assert len(list((output / "CHR").glob("chr*.s"))) == chr_banks * 16
    assert pipeline.run_build_and_verify() is True
