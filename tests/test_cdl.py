import zlib
from pathlib import Path

import pytest

from nerd.core import cdl


def test_extract_ranges_simple():
    # 3 code bytes, 2 data bytes, 4 code bytes
    prg_cdl = bytes([0x01, 0x01, 0x01, 0x00, 0x00, 0x01, 0x01, 0x01, 0x01])
    ranges = cdl.extract_ranges(prg_cdl, start_addr=0x8000)
    assert len(ranges) == 3
    assert ranges[0] == cdl.CdlRange(0x8000, 0x8002, "Code")
    assert ranges[1] == cdl.CdlRange(0x8003, 0x8004, "ByteTable")
    assert ranges[2] == cdl.CdlRange(0x8005, 0x8008, "Code")


def test_extract_ranges_all_code():
    ranges = cdl.extract_ranges(bytes([0x01] * 10), start_addr=0x8000)
    assert len(ranges) == 1
    assert ranges[0].type == "Code"


def test_extract_ranges_extra_bits_still_count_as_code():
    # Mesen sets other bits alongside bit 0 (e.g. operand bytes); only bit 0 matters here.
    prg_cdl = bytes([0x03, 0x05, 0x08])
    ranges = cdl.extract_ranges(prg_cdl, start_addr=0x8000)
    assert ranges[0].type == "Code"
    assert ranges[0].end == 0x8001
    assert ranges[1].type == "ByteTable"


def test_extract_ranges_empty():
    assert cdl.extract_ranges(b"", start_addr=0x8000) == []


def test_inspect_header_cdlv2(tmp_path: Path):
    prg = bytes([0xEA]) * 100  # the *actual* PRG-ROM content
    crc = zlib.crc32(prg)
    flags_body = bytes([0x01]) * 100 + bytes([0x00]) * 50  # per-byte CDL flags for prg then chr
    cdl_bytes = b"CDLv2" + crc.to_bytes(4, "little") + flags_body

    path = tmp_path / "game.cdl"
    path.write_bytes(cdl_bytes)

    info = cdl.inspect_header(path, prg_data=prg, chr_size=50)
    assert info.format == "CDLv2"
    assert info.header_size == 9
    assert info.crc_ok is True


def test_inspect_header_cdlv2_crc_mismatch(tmp_path: Path):
    prg = bytes([0xEA]) * 100
    wrong_crc = zlib.crc32(prg) ^ 0xFFFFFFFF  # deliberately wrong
    flags_body = bytes([0x01]) * 100 + bytes([0x00]) * 50
    cdl_bytes = b"CDLv2" + wrong_crc.to_bytes(4, "little") + flags_body

    path = tmp_path / "game.cdl"
    path.write_bytes(cdl_bytes)

    info = cdl.inspect_header(path, prg_data=prg, chr_size=50)
    assert info.crc_ok is False


def test_inspect_header_cdlv2_detects_wrong_rom(tmp_path: Path):
    # simulates "applied the wrong CDL log to this ROM"
    original_prg = bytes([0xEA]) * 100
    crc = zlib.crc32(original_prg)
    flags_body = bytes([0x01]) * 100 + bytes([0x00]) * 50
    cdl_bytes = b"CDLv2" + crc.to_bytes(4, "little") + flags_body
    path = tmp_path / "game.cdl"
    path.write_bytes(cdl_bytes)

    different_prg = bytes([0x4C]) * 100
    info = cdl.inspect_header(path, prg_data=different_prg, chr_size=50)
    assert info.crc_ok is False


def test_inspect_header_legacy_no_header(tmp_path: Path):
    prg = bytes([0xEA]) * 100
    body = bytes([0x01]) * 100 + bytes([0x00]) * 50
    path = tmp_path / "game.cdl"
    path.write_bytes(body)

    info = cdl.inspect_header(path, prg_data=prg, chr_size=50)
    assert info.format == "unknown"
    assert info.header_size == 0


def test_inspect_header_too_small_raises(tmp_path: Path):
    prg = bytes([0xEA]) * 100
    path = tmp_path / "game.cdl"
    path.write_bytes(bytes(10))
    with pytest.raises(ValueError):
        cdl.inspect_header(path, prg_data=prg, chr_size=50)


def test_load_prg_cdl_roundtrip(tmp_path: Path):
    header = bytes(9)
    prg_flags = bytes([0x01, 0x00, 0x01])
    path = tmp_path / "game.cdl"
    path.write_bytes(header + prg_flags + bytes([0x00, 0x00]))

    result = cdl.load_prg_cdl(path, prg_size=3, header_size=9)
    assert result == prg_flags
