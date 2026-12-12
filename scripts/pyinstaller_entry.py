"""
Entry point used only for PyInstaller builds (see .github/workflows/build.yml).

`nerd/__main__.py` uses a relative import (`from .cli import main`), which
only works when it's run as part of the `nerd` package (`python -m nerd`).
PyInstaller analyzes whatever script you point it at as a standalone
top-level module, where that relative import fails, so packaged builds
go through this tiny absolute-import shim instead. Everything else about
NERD is unaffected; this file exists purely for packaging.
"""

import sys

from nerd.cli import main

if __name__ == "__main__":
    sys.exit(main())
