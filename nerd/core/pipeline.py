"""
High-level orchestration of the NERD workflow:

    split ROM -> generate NESASM PRG/CHR sources -> run NESASM 3.1
    -> restore the exact original header/trainer -> SHA-256 verification.

This module has no knowledge of the CLI or the GUI: both call into it the
same way, through Pipeline.run_disassembly() / Pipeline.run_build_and_verify().
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import build as build_mod
from . import cdl as cdl_mod
from . import rom as rom_mod
from . import mapper as mapper_mod
from . import mapper_flow as mapper_flow_mod
import json

LogFn = Callable[[str], None]


@dataclass
class PipelineConfig:
    rom_path: Path
    output_dir: Path
    cdl_path: Path | None = None
    cdl_header_size: int | None = None  # None = auto-detect (recommended)


class PipelineError(Exception):
    """Raised for any pipeline failure the caller should surface to the user."""


class Pipeline:
    def __init__(self, config: PipelineConfig, log: LogFn = print):
        self.config = config
        self.log = log

    # ---------------------------------------------------------------- split + disasm
    def run_disassembly(self) -> rom_mod.SplitRom:
        cfg = self.config
        if not cfg.rom_path.exists():
            raise PipelineError(f"ROM file not found: {cfg.rom_path}")
        if cfg.cdl_path and not cfg.cdl_path.exists():
            raise PipelineError(f"CDL file not found: {cfg.cdl_path}")

        self.log(f"Reading header from {cfg.rom_path.name}...")
        split = rom_mod.split_rom(cfg.rom_path)
        ines = split.ines
        self.log(
            f"{'NES 2.0' if ines.is_nes20 else 'iNES'} header: mapper {ines.mapper}, "
            f"PRG {ines.prg_rom_size // 1024}KB, "
            f"CHR {(ines.chr_rom_size // 1024) if ines.chr_rom_size else 0}KB"
            f"{' (CHR-RAM)' if ines.chr_rom_size == 0 else ''}, "
            f"{ines.mirroring} mirroring"
        )

        written = rom_mod.write_split(split, cfg.output_dir)
        self.log("Wrote " + ", ".join(p.name for p in written))

        chr_sources = rom_mod.write_chr_disassembly(split.chr, cfg.output_dir)
        if chr_sources:
            pcx_count = sum(path.suffix.lower() == ".pcx" for path in chr_sources)
            self.log(f"Generated {pcx_count} CHR PCX atlases and NESASM .incchr source.")

        cdl_flags = None
        if cfg.cdl_path:
            self.log(f"Reading CDL data from {cfg.cdl_path.name}...")
            header_info = (cdl_mod.CdlHeaderInfo(cfg.cdl_header_size, "manual override", None)
                           if cfg.cdl_header_size is not None
                           else cdl_mod.inspect_header(cfg.cdl_path, split.prg, ines.chr_rom_size))
            self.log(f"CDL format: {header_info.format} ({header_info.header_size}-byte header)")
            if header_info.crc_ok is False:
                self.log("WARNING: CDL PRG CRC does not match this ROM; code markings may be misaligned.")
            cdl_flags = cdl_mod.load_prg_cdl(cfg.cdl_path, ines.prg_rom_size, header_info.header_size)
        else:
            self.log("No CDL supplied; PRG bytes not identified as code remain lossless .BYTE data.")

        prg_sources = rom_mod.write_prg_bank_listings(split.prg, cfg.output_dir, cdl_flags)
        nesasm_entry = rom_mod.write_nesasm_project(split, cfg.output_dir, prg_sources)
        self.log(f"Generated {len(prg_sources)} NESASM PRG source files and {nesasm_entry.name}.")
        if ines.mapper in (1, 4):
            self.log(f"Generating mapper-aware {mapper_mod.mapper_name(ines.mapper)} bank-flow analysis...")
            self._write_mapper_disassembly(split, cdl_flags)
        self.log("Disassembly project is ready for NESASM 3.1.")
        return split

    def _write_mapper_disassembly(self, split: rom_mod.SplitRom, cdl_flags: bytes | None) -> None:
        """Emit exact raw banks and NESASM listings for mapper CPU-window views."""
        # The editable PRG source set is one file per physical 8 KiB bank.
        # Mapper/window-specific addresses and reachable mappings are recorded
        # in mapper_flow.json rather than multiplying source files per window.
        obsolete_views = self.config.output_dir / "PRG_NESASM"
        if obsolete_views.exists():
            for old_listing in obsolete_views.glob("*.asm"):
                old_listing.unlink()
        if split.ines.mapper not in (1, 4):
            raise PipelineError(f"Mapper-aware disassembly is not implemented for mapper {split.ines.mapper}.")

        # Explore reachable code with mapper-register state in the abstract
        # machine. This supplements the exhaustive bank/window listings: it
        # records which physical bank is visible at each reachable CPU PC.
        flow = mapper_flow_mod.analyse_mapper_flow(
            split.prg, split.ines.mapper,
            entry_points=(0x8000,),
            cdl=cdl_flags,
        )
        flow_path = self.config.output_dir / "mapper_flow.json"
        flow_path.write_text(json.dumps(flow, indent=2) + "\\n", encoding="utf-8")
        self.log(
            f"Mapper-aware control-flow analysis explored {flow['states_explored']} states "
            f"and found {len(flow['reachable_mappings'])} reachable bank/address mappings."
            + (" State limit reached; results are partial." if flow["state_limit_reached"] else "")
            + (" CDL-filtered." if cdl_flags is not None else " Heuristic traversal: no CDL was supplied.")
        )

    # ---------------------------------------------------------------- build + verify
    def run_build_and_verify(self) -> bool:
        cfg = self.config
        entry = cfg.output_dir / "smb3_nesasm.asm"
        if not entry.exists():
            raise PipelineError(
                f"No smb3_nesasm.asm found in {cfg.output_dir}. Run disassembly first (`nerd disasm` or `nerd run`)."
            )
        if not cfg.rom_path.exists():
            raise PipelineError(f"ROM file not found: {cfg.rom_path}")

        self.log("Assembling the generated project with NESASM 3.1 (-raw)...")
        stale_output = cfg.output_dir / "smb3_nesasm.nes"
        if stale_output.exists():
            stale_output.unlink()
        result = build_mod.assemble_nesasm(cfg.output_dir)
        if not result.ok:
            raise PipelineError(f"NESASM assembly failed:\n{result.stderr or result.stdout}")

        raw_output = cfg.output_dir / "smb3_nesasm.nes"
        if not raw_output.exists():
            raise PipelineError("NESASM completed but did not produce smb3_nesasm.nes.")
        original = rom_mod.split_rom(cfg.rom_path)
        expected_payload_size = len(original.prg) + len(original.chr)
        assembled_payload = raw_output.read_bytes()
        if len(assembled_payload) != expected_payload_size:
            raise PipelineError(
                f"NESASM produced {len(assembled_payload)} payload bytes; expected {expected_payload_size} "
                "(PRG + CHR). Check bank declarations, .ORG values and .INCCHR inputs."
            )

        rebuilt = cfg.output_dir / "output.nes"
        rebuilt.write_bytes(original.header + original.trainer + assembled_payload)
        orig_hash = build_mod.sha256_of(cfg.rom_path)
        new_hash = build_mod.sha256_of(rebuilt)
        self.log(f"Original SHA-256: {orig_hash}")
        self.log(f"Rebuilt  SHA-256: {new_hash}")
        match = orig_hash == new_hash
        self.log("NESASM build is byte-for-byte identical!" if match else "Mismatch: assembled ROM differs from the original.")
        return match
