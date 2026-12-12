"""
Generation of da65 .info configuration files: the GLOBAL block (I/O file
names, start address, CPU), the standard hardware LABEL block, and (when
CDL data is available) the computed RANGE block.
"""

from __future__ import annotations

from pathlib import Path

from ..resources.labels import NES_STANDARD_LABELS
from .cdl import CdlRange


def generate_info(
    output_path: Path,
    prg_bin_name: str,
    output_asm_name: str,
    start_addr: int,
    ranges: list[CdlRange] | None = None,
) -> None:
    lines = [
        "GLOBAL {",
        f'    OUTPUTNAME "{output_asm_name}";',
        f'    INPUTNAME  "{prg_bin_name}";',
        f"    STARTADDR  ${start_addr:04X};",
        '    CPU        "6502";',
        "};",
        "",
        NES_STANDARD_LABELS,
    ]

    if ranges:
        lines.append("# CDL Ranges")
        for r in ranges:
            lines.append(f"RANGE {{ START ${r.start:04X}; END ${r.end:04X}; TYPE {r.type}; }};")
        lines.append("")

    output_path.write_text("\n".join(lines))
