# Building NERD

NERD is a Python application. Build the executable with the existing PyInstaller workflow in `.github/workflows/build.yml`.

## Runtime dependency

The packaged application still invokes **NESASM 3.1** as an external executable. NESASM is not a Python package and is not bundled by the PyInstaller build. Install a platform-compatible NESASM executable and ensure it is discoverable on `PATH` as `nesasm` or `nesasm.exe`.

## Verify the build

```powershell
nerd --version
nerd check
```

`nerd check` reports NESASM discovery. No cc65 tools are required.

## Development checks

```powershell
python -m pip install -e ".[dev]"
ruff check .
mypy nerd
pytest tests/ -v
```

Integration tests that assemble a ROM require NESASM 3.1 on `PATH` and skip when it is unavailable.
