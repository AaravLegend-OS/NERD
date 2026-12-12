"""Locate the NESASM 3.1 assembler used for all NERD builds."""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolStatus:
    name: str
    found: bool
    path: str | None
    version: str | None


def check_tool(name: str = "nesasm") -> ToolStatus:
    candidates = [name]
    if name == "nesasm":
        candidates.extend(["NESASM", "nesasm3", "nesasm.exe"])
    path = next((shutil.which(candidate) for candidate in candidates if shutil.which(candidate)), None)
    if not path:
        return ToolStatus(name="nesasm", found=False, path=None, version=None)
    version = None
    try:
        result = subprocess.run([path], capture_output=True, text=True, timeout=5)
        output = (result.stdout or result.stderr).strip()
        version = next((line.strip() for line in output.splitlines() if "NES Assembler" in line), None)
    except (OSError, subprocess.SubprocessError):
        pass
    return ToolStatus(name="nesasm", found=True, path=path, version=version)


def check_tools() -> dict[str, ToolStatus]:
    return {"nesasm": check_tool()}


def missing_tools() -> list[str]:
    return [name for name, status in check_tools().items() if not status.found]
