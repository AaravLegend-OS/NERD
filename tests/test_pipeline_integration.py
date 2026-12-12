"""End-to-end integration tests using the actual NESASM 3.1 executable."""

from pathlib import Path

import pytest

from nerd.core.pipeline import Pipeline, PipelineConfig
from nerd.core.tools import missing_tools

_missing = missing_tools()
pytestmark = pytest.mark.skipif(bool(_missing), reason=f"NESASM not on PATH: {_missing}")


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


def test_banked_prg_and_chr_source_round_trip_with_nesasm(tmp_path: Path) -> None:
    # 64 KiB PRG forces the bank-preserving source path. This path deliberately
    # exercises NESASM assembly from generated PRG and PCX source.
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

    assert len(list((output / "PRG").glob("prg[0-9][0-9][0-9].asm"))) == prg_banks * 2
    assert len(list((output / "CHR").glob("chr*.pcx"))) == chr_banks * 8
    assert pipeline.run_build_and_verify() is True


def test_maximum_supported_rom_512k_prg_256k_chr(tmp_path: Path) -> None:
    """Exercise the maximum physical bank count through the real assembler."""
    header = bytes([0x4E, 0x45, 0x53, 0x1A, 32, 32, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    prg = bytes([0xEA]) * (512 * 1024)
    chr_data = bytes(256 * 1024)
    rom_path = tmp_path / "maximum.nes"
    rom_path.write_bytes(header + prg + chr_data)
    output = tmp_path / "maximum-project"
    pipeline = Pipeline(PipelineConfig(rom_path=rom_path, output_dir=output), log=lambda _msg: None)
    pipeline.run_disassembly()
    assert len(list((output / "PRG").glob("prg[0-9][0-9][0-9].asm"))) == 64
    assert len(list((output / "CHR").glob("chr*.pcx"))) == 256
    assert pipeline.run_build_and_verify() is True
