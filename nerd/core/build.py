"""
Reassembly (ca65 + ld65) and bit-exact verification against the original
ROM. SHA-256 is computed with hashlib rather than shelling out to
`sha256sum`, so this works identically on Windows, macOS, and Linux.
"""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    stdout: str
    stderr: str


def run_tool(args: list[str], cwd: Path, timeout: int = 120) -> ToolResult:
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return ToolResult(ok=(result.returncode == 0), stdout=result.stdout, stderr=result.stderr)
    except FileNotFoundError:
        return ToolResult(ok=False, stdout="", stderr=f"'{args[0]}' was not found on PATH.")
    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, stdout="", stderr=f"'{args[0]}' timed out after {timeout}s.")


def assemble_and_link(
    project_dir: Path,
    main_s: str = "main.s",
    cfg: str = "nes.cfg",
    obj: str = "main.o",
    out_nes: str = "output.nes",
) -> ToolResult:
    asm_result = run_tool(["ca65", main_s, "-o", obj], cwd=project_dir)
    if not asm_result.ok:
        return asm_result
    return run_tool(["ld65", "-C", cfg, obj, "-o", out_nes], cwd=project_dir)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def verify_bit_exact(original: Path, rebuilt: Path) -> bool:
    return sha256_of(original) == sha256_of(rebuilt)
