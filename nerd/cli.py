"""
Command-line interface for NERD.

Running `nerd` (or `python -m nerd`) with no arguments launches the GUI.
Everything else is subcommands for scripting/CI use.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core.pipeline import Pipeline, PipelineConfig, PipelineError
from .core.tools import check_tools


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nerd", description="NERD – NES ROM Disassembler")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Split, disassemble, reassemble, and verify in one step")
    p_run.add_argument("rom", type=Path)
    p_run.add_argument("-o", "--output", type=Path, default=Path("nerd_output"))
    p_run.add_argument("-c", "--cdl", type=Path, default=None)
    p_run.add_argument("--cdl-header-size", type=int, default=None, help="Override auto-detected CDL header size")
    p_run.add_argument("--no-verify", action="store_true", help="Skip the reassemble/verify step")

    p_disasm = sub.add_parser("disasm", help="Split and disassemble only (no rebuild/verify)")
    p_disasm.add_argument("rom", type=Path)
    p_disasm.add_argument("-o", "--output", type=Path, default=Path("nerd_output"))
    p_disasm.add_argument("-c", "--cdl", type=Path, default=None)
    p_disasm.add_argument("--cdl-header-size", type=int, default=None)

    p_verify = sub.add_parser("verify", help="Rebuild an existing project directory and check bit-exactness")
    p_verify.add_argument("project_dir", type=Path)
    p_verify.add_argument("rom", type=Path)

    sub.add_parser("check", help="Check that da65/ca65/ld65 are installed and on PATH")
    sub.add_parser("gui", help="Launch the graphical interface")

    return parser


def _cmd_check() -> int:
    statuses = check_tools()
    all_found = True
    for name, status in statuses.items():
        mark = "OK" if status.found else "MISSING"
        extra = f" ({status.path})" if status.path else ""
        print(f"[{mark:7}] {name}{extra}")
        all_found = all_found and status.found
    if not all_found:
        print("\nInstall the cc65 suite and ensure it's on PATH (e.g. `sudo apt install cc65` on Debian/Ubuntu/WSL).")
    return 0 if all_found else 1


def _cmd_disasm(args: argparse.Namespace) -> int:
    cfg = PipelineConfig(
        rom_path=args.rom, output_dir=args.output, cdl_path=args.cdl, cdl_header_size=args.cdl_header_size
    )
    pipeline = Pipeline(cfg, log=print)
    try:
        pipeline.run_disassembly()
    except PipelineError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    rc = _cmd_disasm(args)
    if rc != 0 or args.no_verify:
        return rc
    cfg = PipelineConfig(rom_path=args.rom, output_dir=args.output)
    pipeline = Pipeline(cfg, log=print)
    try:
        match = pipeline.run_build_and_verify()
    except PipelineError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0 if match else 2


def _cmd_verify(args: argparse.Namespace) -> int:
    cfg = PipelineConfig(rom_path=args.rom, output_dir=args.project_dir)
    pipeline = Pipeline(cfg, log=print)
    try:
        match = pipeline.run_build_and_verify()
    except PipelineError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0 if match else 2


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        from .gui.app import launch

        launch()
        return 0

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check":
        return _cmd_check()
    if args.command == "gui":
        from .gui.app import launch

        launch()
        return 0
    if args.command == "disasm":
        return _cmd_disasm(args)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "verify":
        return _cmd_verify(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
