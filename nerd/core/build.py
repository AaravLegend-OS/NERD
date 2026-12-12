"""NESASM assembly and exact ROM packaging/verification."""
from __future__ import annotations

import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .tools import check_tool


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    stdout: str
    stderr: str


def run_tool(args: list[str], cwd: Path, timeout: int = 180) -> ToolResult:
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return ToolResult(result.returncode == 0, result.stdout, result.stderr)
    except FileNotFoundError:
        return ToolResult(False, "", f"'{args[0]}' was not found on PATH. Install NESASM 3.1 and add it to PATH.")
    except subprocess.TimeoutExpired:
        return ToolResult(False, "", f"'{args[0]}' timed out after {timeout}s.")


def assemble_nesasm(project_dir: Path, source: str = "smb3_nesasm.asm") -> ToolResult:
    tool = check_tool()
    if not tool.found or not tool.path:
        return ToolResult(False, "", "NESASM was not found. Install NESASM 3.1 and add its executable to PATH.")
    # NESASM writes <source-basename>.nes in its working directory. -raw
    # suppresses its generated header; NERD prepends the exact original header
    # and trainer afterwards, preserving NES 2.0/reserved header bits too.
    return run_tool([tool.path, "-raw", source], cwd=project_dir)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_bit_exact(original: Path, rebuilt: Path) -> bool:
    return sha256_of(original) == sha256_of(rebuilt)
