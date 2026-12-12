"""
Locating and sanity-checking the external cc65 toolchain (da65, ca65, ld65)
that NERD shells out to. NERD never bundles or reimplements these, it just
needs to know they're on PATH.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass

REQUIRED_TOOLS = ["da65", "ca65", "ld65"]


@dataclass(frozen=True)
class ToolStatus:
    name: str
    found: bool
    path: str | None
    version: str | None


def check_tool(name: str) -> ToolStatus:
    path = shutil.which(name)
    if not path:
        return ToolStatus(name=name, found=False, path=None, version=None)

    version = None
    try:
        result = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=5)
        text = (result.stdout or result.stderr).strip()
        if text:
            version = text.splitlines()[0]
    except Exception:
        pass  # --version failed or timed out, non-fatal.

    return ToolStatus(name=name, found=True, path=path, version=version)


def check_tools() -> dict[str, ToolStatus]:
    return {name: check_tool(name) for name in REQUIRED_TOOLS}


def missing_tools() -> list[str]:
    return [name for name, status in check_tools().items() if not status.found]
