from pathlib import Path

from nerd.core.cdl import CdlRange
from nerd.core.info_gen import generate_info


def test_generate_info_basic(tmp_path: Path):
    out = tmp_path / "game.info"
    ranges = [CdlRange(0x8000, 0x8002, "Code"), CdlRange(0x8003, 0x8004, "ByteTable")]
    generate_info(out, "prg.bin", "prg.s", 0x8000, ranges)
    text = out.read_text()

    assert 'OUTPUTNAME "prg.s"' in text
    assert 'INPUTNAME  "prg.bin"' in text
    assert "STARTADDR  $8000" in text
    assert 'LABEL { NAME "PPUCTRL";' in text
    assert 'LABEL { NAME "RESET_Vector"; ADDR $FFFC; };' in text
    assert "RANGE { START $8000; END $8002; TYPE Code; };" in text
    assert "RANGE { START $8003; END $8004; TYPE ByteTable; };" in text


def test_generate_info_without_ranges(tmp_path: Path):
    out = tmp_path / "game.info"
    generate_info(out, "prg.bin", "prg.s", 0xC000, ranges=None)
    text = out.read_text()

    assert "STARTADDR  $C000" in text
    assert "RANGE" not in text


def test_generate_info_different_start_addr(tmp_path: Path):
    out = tmp_path / "game.info"
    generate_info(out, "prg.bin", "prg.s", 0xC000, ranges=[])
    text = out.read_text()
    assert "STARTADDR  $C000" in text
