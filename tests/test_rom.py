from pathlib import Path

import pytest

from nerd.core import rom


def make_ines(
    prg_banks=2,
    chr_banks=1,
    mapper=0,
    trainer=False,
    nes20=False,
    byte9=0x00,
    prg_fill=0xEA,
    chr_fill=0x00,
):
    flags6 = ((mapper & 0x0F) << 4) | (0x04 if trainer else 0)
    flags7 = (mapper & 0xF0) | (0x08 if nes20 else 0x00)
    header = bytes([0x4E, 0x45, 0x53, 0x1A, prg_banks, chr_banks, flags6, flags7, 0, byte9, 0, 0, 0, 0, 0, 0])
    data = header
    if trainer:
        data += bytes(512)
    data += bytes([prg_fill]) * (prg_banks * rom.PRG_BANK_SIZE)
    data += bytes([chr_fill]) * (chr_banks * rom.CHR_BANK_SIZE)
    return data


def test_parse_header_basic():
    header = rom.parse_header(make_ines(prg_banks=2, chr_banks=1, mapper=0))
    assert header.prg_rom_size == 32768
    assert header.chr_rom_size == 8192
    assert header.mapper == 0
    assert not header.has_trainer
    assert header.mirroring == "horizontal"


def test_parse_header_mapper_and_nes20_bits():
    # flags6=0x10, flags7=0x08 -> mapper 1, NES 2.0, horizontal mirroring
    header = rom.parse_header(make_ines(prg_banks=2, chr_banks=2, mapper=1, nes20=True))
    assert header.mapper == 1
    assert header.is_nes20 is True
    assert header.mirroring == "horizontal"


def test_parse_header_rejects_bad_magic():
    with pytest.raises(ValueError):
        rom.parse_header(b"NOT A ROM" + bytes(20))


def test_parse_header_rejects_too_short():
    with pytest.raises(ValueError):
        rom.parse_header(b"NES\x1a\x00")


def test_extended_size_flagged():
    header = rom.parse_header(make_ines(nes20=True, byte9=0x01))
    assert header.uses_extended_size is True


def test_split_rom(tmp_path: Path):
    rom_path = tmp_path / "game.nes"
    rom_path.write_bytes(make_ines(prg_banks=2, chr_banks=1))

    split = rom.split_rom(rom_path)
    assert len(split.header) == 16
    assert len(split.prg) == 32768
    assert len(split.chr) == 8192
    assert split.trainer == b""

    out_dir = tmp_path / "out"
    written = rom.write_split(split, out_dir)
    names = {p.name for p in written}
    assert names == {"header.bin", "prg.bin", "chr.bin"}
    assert (out_dir / "prg.bin").read_bytes() == split.prg


def test_split_rom_with_trainer(tmp_path: Path):
    rom_path = tmp_path / "game.nes"
    rom_path.write_bytes(make_ines(prg_banks=1, chr_banks=1, trainer=True))

    split = rom.split_rom(rom_path)
    assert len(split.trainer) == 512
    assert len(split.prg) == 16384


def test_split_rom_decodes_nes20_extended_size(tmp_path: Path):
    # NES 2.0 PRG MSB nibble = 1: 258 x 16 KiB; this exceeds NERD's cap
    # and must be rejected by the supported-size guard, not misparsed.
    rom_path = tmp_path / "game.nes"
    rom_path.write_bytes(make_ines(nes20=True, byte9=0x01))
    with pytest.raises(ValueError, match="PRG-ROM"):
        rom.split_rom(rom_path)


def test_start_addr_formula_32k():
    header = rom.parse_header(make_ines(prg_banks=2))
    assert 0x10000 - header.prg_rom_size == 0x8000


def test_start_addr_formula_16k():
    header = rom.parse_header(make_ines(prg_banks=1))
    assert 0x10000 - header.prg_rom_size == 0xC000


def test_fits_linear_disassembly_boundary():
    ok = rom.parse_header(make_ines(prg_banks=2))  # 32KB
    assert ok.fits_linear_disassembly is True

    too_big = rom.parse_header(make_ines(prg_banks=4))  # 64KB
    assert too_big.fits_linear_disassembly is False


def test_split_max_supported_prg_and_chr(tmp_path: Path):
    rom_path = tmp_path / "maximum.nes"
    header = bytes([0x4E, 0x45, 0x53, 0x1A, 32, 32, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    prg = bytes((i & 0xFF for i in range(512 * 1024)))
    chr_data = bytes((i & 0xFF for i in range(256 * 1024)))
    rom_path.write_bytes(header + prg + chr_data)
    split = rom.split_rom(rom_path)
    assert len(split.prg) == 512 * 1024
    assert len(split.chr) == 256 * 1024


def test_chr_disassembly_writes_nesasm_pcx_and_incchr_source(tmp_path: Path):
    data = bytes(1024)  # one 1 KiB CHR bank
    written = rom.write_chr_disassembly(data, tmp_path)
    pcx = next(path for path in written if path.suffix == ".pcx")
    source = next(path for path in written if path.suffix == ".asm")
    assert pcx.read_bytes()[0] == 0x0A
    assert pcx.read_bytes()[3] == 8
    assert pcx.read_bytes()[65] == 1
    assert '.incchr "CHR/chr000.pcx"' in source.read_text()
    assert ".INCHR" not in source.read_text().upper()
    assert ".bank 0" in source.read_text()
    assert ".org $0000" in source.read_text()

def test_prg_bank_listing_is_lossless(tmp_path: Path):
    data = bytes((i & 0xFF for i in range(0x2000 * 2)))
    written = rom.write_prg_bank_listings(data, tmp_path)
    assert len(written) == 2
    assert written[0].name == "prg000.asm"
    assert written[1].name == "prg001.asm"
    assert ".bank 0" in written[0].read_text()
    assert ".org $8000" in written[0].read_text().lower()


def test_banked_pipeline_rebuilds_from_prg_and_chr_sources(tmp_path: Path):
    from nerd.core.pipeline import Pipeline, PipelineConfig

    prg_banks, chr_banks = 4, 2
    header = bytes([0x4E, 0x45, 0x53, 0x1A, prg_banks, chr_banks, 0x10, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    prg = bytes((i * 7) & 0xFF for i in range(prg_banks * rom.PRG_BANK_SIZE))
    chr_data = bytes((i * 13) & 0xFF for i in range(chr_banks * rom.CHR_BANK_SIZE))
    rom_path = tmp_path / "banked.nes"
    rom_path.write_bytes(header + prg + chr_data)
    output = tmp_path / "project"

    pipeline = Pipeline(PipelineConfig(rom_path=rom_path, output_dir=output), log=lambda _msg: None)
    pipeline.run_disassembly()
    assert len(list((output / "PRG").glob("prg*.asm"))) == prg_banks * 2
    assert len(list((output / "CHR").glob("chr*.pcx"))) == chr_banks * 8
    assert len(list((output / "CHR_NESASM").glob("chr*.asm"))) == 1
    assert '.incchr "CHR/chr000.pcx"' in (output / "CHR_NESASM" / "chr.asm").read_text()
    assert len(list((output / "PRG").glob("prg*.asm"))) == prg_banks * 2
    assert pipeline.run_build_and_verify() is True


def test_maximum_size_prg_chr_source_generation(tmp_path: Path):
    header = bytes([0x4E, 0x45, 0x53, 0x1A, 32, 32, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    prg = bytes((i * 3) & 0xFF for i in range(512 * 1024))
    chr_data = bytes((i * 5) & 0xFF for i in range(256 * 1024))
    rom_path = tmp_path / "max.nes"
    rom_path.write_bytes(header + prg + chr_data)
    split = rom.split_rom(rom_path)
    prg_files = rom.write_prg_bank_listings(split.prg, tmp_path / "project")
    chr_files = rom.write_chr_disassembly(split.chr, tmp_path / "project")
    assert len(prg_files) == 64
    pcx_chr = [path for path in chr_files if path.suffix == ".pcx"]
    asm_chr = [path for path in chr_files if path.suffix == ".asm"]
    assert len(pcx_chr) == 256
    assert len(asm_chr) == 1
    assert len(rom.read_byte_listings(prg_files)) == len(prg)
    assert (tmp_path / "project" / "chr_tiles.json").exists()


def test_mapper_bank_windows_and_6502_decode(tmp_path: Path):
    from nerd.core.mapper import mmc1_windows, mmc3_windows
    from nerd.core.disasm6502 import decode_one, write_nesasm_listing

    mmc3 = mmc3_windows(512 * 1024, bank_select=0)
    assert [w.cpu_start for w in mmc3] == [0x8000, 0xA000, 0xC000, 0xE000]
    assert mmc3[-1].bank == 63
    mmc1 = mmc1_windows(512 * 1024, control=0x0C, prg_bank=3)
    assert [w.cpu_start for w in mmc1] == [0x8000, 0xC000]
    ins = decode_one(bytes([0xD0, 0xFE]), 0, 0x8000)
    assert ins.text == "BNE $8000"
    assert ins.target == 0x8000
    listing = tmp_path / "bank.asm"
    write_nesasm_listing([ins], listing, bank=2, cpu_start=0x8000)
    assert "BNE bank002_slot8000_loc_8000" in listing.read_text()


def test_mapper_window_enumeration_covers_mmc3_and_mmc1_512k():
    from nerd.core.mapper import all_mmc1_windows, all_mmc3_windows

    mmc3 = all_mmc3_windows(512 * 1024)
    assert {w.bank for w in mmc3} == set(range(64))
    assert {w.cpu_start for w in mmc3} == {0x8000, 0xA000, 0xC000, 0xE000}
    mmc1 = all_mmc1_windows(512 * 1024)
    assert {w.bank for w in mmc1} == set(range(32))
    assert {w.cpu_start for w in mmc1} == {0x8000, 0xC000}


def test_cdl_disassembly_requires_all_instruction_bytes_and_scopes_labels(tmp_path: Path):
    from nerd.core.disasm6502 import disassemble_cdl_bank, write_nesasm_listing

    bank = bytes([0xA9, 0x42, 0xD0, 0xFC, 0xEA])
    # LDA #$42 and BNE $8000 are marked; NOP is deliberately data.
    cdl = bytes([1, 1, 1, 1, 0])
    decoded = disassemble_cdl_bank(bank, 0x8000, 0, cdl)
    assert [item.text for item in decoded] == ["LDA #$42", "BNE $8000", ".BYTE $EA"]
    out = tmp_path / "mapper_bank.asm"
    write_nesasm_listing(decoded, out, bank=7, cpu_start=0x8000, mapper="MMC3", slot=0x8000)
    text = out.read_text()
    assert ".ORG $8000" in text
    assert "LDA #$42" in text
    assert "BNE bank007_slot8000_loc_8000" in text
    assert "    .BYTE $EA" in text


def test_chr_metadata_describes_native_2bpp_and_palette_limits(tmp_path: Path):
    import json

    rom.write_chr_disassembly(bytes(256 * 1024), tmp_path)
    metadata = json.loads((tmp_path / "chr_tiles.json").read_text())
    assert metadata["tile_count"] == 16384
    assert metadata["bitplanes"] == 2
    assert metadata["pixel_indices_per_tile"] == 4
    assert metadata["maximum_supported_tile_grid"] == [256, 256]
    assert "not encoded in CHR" in metadata["palette_note"]


def test_mapper_pipeline_emits_bank_cpu_views_and_round_trips(tmp_path: Path):
    from nerd.core.pipeline import Pipeline, PipelineConfig

    for mapper, prg_kib in ((1, 64), (4, 128)):
        prg = bytes((i * 11 + mapper) & 0xFF for i in range(prg_kib * 1024))
        chr_data = bytes((i * 3) & 0xFF for i in range(8 * 1024))
        flags6 = mapper << 4
        header = bytes([0x4E, 0x45, 0x53, 0x1A, len(prg) // 16384, 1, flags6, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        rom_path = tmp_path / f"mapper{mapper}.nes"
        rom_path.write_bytes(header + prg + chr_data)
        output = tmp_path / f"mapper{mapper}_project"
        pipeline = Pipeline(PipelineConfig(rom_path=rom_path, output_dir=output), log=lambda _msg: None)
        pipeline.run_disassembly()
        listings = list((output / "PRG").glob("prg*.asm"))
        assert len(listings) == len(prg) // 0x2000
        assert pipeline.run_build_and_verify() is True
        assert (output / "output.nes").read_bytes() == rom_path.read_bytes()


def test_mmc1_surom_outer_bank_fixed_windows():
    from nerd.core.mapper import mmc1_windows

    # SUROM outer bank 1: mode 2 fixes the first bank of the selected 256 KiB
    # region at $8000; mode 3 fixes its final bank at $C000.
    mode2 = mmc1_windows(512 * 1024, control=0x08, prg_bank=3, prg_bank_high=1)
    assert [w.bank for w in mode2] == [16, 19]
    mode3 = mmc1_windows(512 * 1024, control=0x0C, prg_bank=3, prg_bank_high=1)
    assert [w.bank for w in mode3] == [19, 31]


def test_nesasm_indirect_operand_bracket_syntax():
    from nerd.core.disasm6502 import decode_one

    assert decode_one(bytes([0xA1, 0x44]), 0, 0x8000).text == "LDA [$44,X]"
    assert decode_one(bytes([0xB1, 0x44]), 0, 0x8000).text == "LDA [$44],Y"
    assert decode_one(bytes([0x6C, 0x34, 0x12]), 0, 0x8000).text == "JMP [$1234]"
