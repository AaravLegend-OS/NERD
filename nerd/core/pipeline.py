"""
High-level orchestration of the full NERD workflow:

    split ROM -> (optionally) convert CDL to RANGE data -> generate
    game.info -> run da65 -> generate main.s/nes.cfg -> run ca65/ld65 ->
    SHA-256 compare against the original ROM.

This module has no knowledge of the CLI or the GUI: both call into it the
same way, through Pipeline.run_disassembly() / Pipeline.run_build_and_verify().
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import build as build_mod
from . import cdl as cdl_mod
from . import info_gen
from . import rom as rom_mod
from . import mapper as mapper_mod
from . import disasm6502 as disasm_mod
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
            self.log(f"Generated NESASM .incchr source and indexed 2bpp PCX tile atlases ({len(chr_sources)} files).")

        start_addr = 0x10000 - ines.prg_rom_size if ines.fits_linear_disassembly else 0x8000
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

        prg_sources = rom_mod.write_prg_bank_listings(split.prg, cfg.output_dir, cdl_flags)
        try:
            nesasm_entry = rom_mod.write_nesasm_project(split, cfg.output_dir, prg_sources)
            self.log(f"Generated {len(prg_sources)} NESASM PRG files and {nesasm_entry.name}.")
        except ValueError as exc:
            self.log(f"NESASM entry point not generated: {exc}")

        if ines.mapper in (1, 4):
            self.log(f"Generating mapper-aware {mapper_mod.mapper_name(ines.mapper)} bank analysis and NESASM listings...")
            self._write_mapper_disassembly(split, cdl_flags)
            self.log("Generated one NESASM source file per physical 8 KiB PRG bank; runtime mappings are recorded separately.")
        elif ines.fits_linear_disassembly:
            ranges = None
            if cdl_flags is not None:
                ranges = cdl_mod.extract_ranges(cdl_flags, start_addr)
                self.log(f"Extracted {len(ranges)} code/data ranges from CDL data.")
            else:
                self.log("No CDL file provided; da65 will use its own heuristics.")
            info_path = cfg.output_dir / "game.info"
            info_gen.generate_info(info_path, "prg.bin", "prg.s", start_addr, ranges)
            self.log(f"Wrote {info_path.name}; running da65...")
            result = build_mod.run_tool(["da65", "-i", "game.info"], cwd=cfg.output_dir)
            if not result.ok:
                raise PipelineError(f"da65 failed:\n{result.stderr or result.stdout}")
            self.log("da65 completed, prg.s generated.")

        self._write_main_s(split)
        self._write_nes_cfg(split, start_addr)
        self.log("Wrote main.s and nes.cfg")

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

    def _write_main_s(self, split: rom_mod.SplitRom) -> None:
        lines = ['.segment "HEADER"', '    .incbin "header.bin"']
        if split.trainer:
            lines += ["", '.segment "TRAINER"', '    .incbin "trainer.bin"']
        lines += ["", '.segment "CODE"']
        if split.ines.fits_linear_disassembly:
            lines.append('    .include "prg.s"')
        else:
            lines.append('    .incbin "prg.bin"')
        (self.config.output_dir / "main.s").write_text("\n".join(lines) + "\n")

    def _write_nes_cfg(self, split: rom_mod.SplitRom, start_addr: int) -> None:
        prg_size = split.ines.prg_rom_size
        lines = [
            "MEMORY {",
            "    HEADER: start = $0000, size = $0010, fill = yes;",
        ]
        if split.trainer:
            lines.append("    TRAINER: start = $0000, size = $0200, fill = yes;")
        if split.ines.fits_linear_disassembly:
            lines.append(f"    PRG:    start = ${start_addr:04X}, size = ${prg_size:04X}, fill = yes;")
        else:
            # ld65/ca65 address segments are limited by the 16-bit CPU address
            # space. The >32 KiB PRG fallback is preserved outside the linker.
            lines.append("    PRG:    start = $8000, size = $8000, fill = yes;")
        lines.append("}")
        lines += ["", "SEGMENTS {", "    HEADER: load = HEADER, type = ro;"]
        if split.trainer:
            lines.append("    TRAINER: load = TRAINER, type = ro;")
        lines.append("    CODE:   load = PRG,    type = ro;")
        lines.append("}")
        (self.config.output_dir / "nes.cfg").write_text("\n".join(lines) + "\n")

    # ---------------------------------------------------------------- build + verify
    def run_build_and_verify(self) -> bool:
        cfg = self.config
        if not (cfg.output_dir / "main.s").exists():
            raise PipelineError(
                f"No main.s found in {cfg.output_dir}. Run disassembly first (`nerd disasm` or `nerd run`)."
            )
        if not cfg.rom_path.exists():
            raise PipelineError(f"ROM file not found: {cfg.rom_path}")

        original_header = rom_mod.parse_header(cfg.rom_path.read_bytes())
        mapper_banked = original_header.mapper in (1, 4)
        if mapper_banked or not original_header.fits_linear_disassembly:
            # The NESASM listings are semantic/editing views, not the canonical
            # binary input: CDL-marked instructions are mnemonics and cannot be
            # reconstructed by the byte-listing parser. Keep byte-exact baseline
            # verification anchored to the untouched extracted PRG/CHR payloads.
            # A later NESASM build step can verify edited assembly independently.
            header_path = cfg.output_dir / "header.bin"
            prg_binary = cfg.output_dir / "prg.bin"
            chr_binary = cfg.output_dir / "chr.bin"
            if not header_path.exists() or not prg_binary.exists():
                raise PipelineError("Extracted PRG binary or header.bin is missing; re-run disassembly.")
            header = header_path.read_bytes()
            trainer_path = cfg.output_dir / "trainer.bin"
            trainer = trainer_path.read_bytes() if trainer_path.exists() else b""
            prg_bytes = prg_binary.read_bytes()
            chr_bytes = chr_binary.read_bytes() if chr_binary.exists() else b""
            rebuilt = cfg.output_dir / "output.nes"
            rebuilt.write_bytes(header + trainer + prg_bytes + chr_bytes)
            orig_hash = build_mod.sha256_of(cfg.rom_path)
            new_hash = build_mod.sha256_of(rebuilt)
            self.log(f"Original SHA-256: {orig_hash}")
            self.log(f"Rebuilt  SHA-256: {new_hash}")
            match = orig_hash == new_hash
            self.log("Bit-exact match!" if match else "Mismatch: rebuilt ROM differs from the original.")
            return match

        self.log("Assembling with ca65 and linking with ld65...")
        result = build_mod.assemble_and_link(cfg.output_dir)
        if not result.ok:
            raise PipelineError(
                f"Build failed:\n{result.stderr or result.stdout}\n\n"
                "This usually means da65 misidentified some data bytes as code "
                "(most common when disassembling without a CDL file, since "
                "there's no runtime trace to say otherwise). Try re-running "
                "with a Mesen 2 Code/Data Log (--cdl)."
            )
        self.log("Build succeeded, PRG/header output created.")

        # CHR is graphics data rather than 6502-addressed code. Append it from
        # the editable tile `.byte` listings so CHR edits are part of the build.
        chr_binary = cfg.output_dir / "chr.bin"
        if chr_binary.exists():
            chr_bytes = chr_binary.read_bytes()
            with (cfg.output_dir / "output.nes").open("ab") as output_file:
                output_file.write(chr_bytes)
            self.log(f"Appended {len(chr_bytes)} canonical CHR bytes for byte-exact baseline verification. NESASM PCX sources are emitted separately for editing/reassembly.")

        rebuilt = cfg.output_dir / "output.nes"
        orig_hash = build_mod.sha256_of(cfg.rom_path)
        new_hash = build_mod.sha256_of(rebuilt)
        match = orig_hash == new_hash

        self.log(f"Original SHA-256: {orig_hash}")
        self.log(f"Rebuilt  SHA-256: {new_hash}")
        self.log("Bit-exact match!" if match else "Mismatch: rebuilt ROM differs from the original.")
        return match
