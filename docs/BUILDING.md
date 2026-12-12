# Building NERD into a Standalone App

This covers turning the Python source into a single-file executable that doesn't require Python to be installed. NERD ships this for Windows/macOS/Linux automatically via CI (see below); this document is for building locally, understanding how it works, or customizing it.

Note this only packages **NERD itself**. The `cc65` suite (`da65`/`ca65`/`ld65`) is a separate system dependency the built executable still shells out to, see the README's Getting Started section. Bundling `cc65` itself isn't currently done; see [Possible improvements](#possible-improvements) below if you're interested in that.

## How it works

NERD is packaged with [PyInstaller](https://pyinstaller.org/) via the committed [`nerd.spec`](../nerd.spec) file, building a single-file executable from `scripts/pyinstaller_entry.py`.

### Why there's a separate entry-point script

`nerd/__main__.py` (what `python -m nerd` runs) uses a relative import: `from .cli import main`. That only works when the module is loaded as part of the `nerd` package. PyInstaller analyzes whatever script you point it at as a **standalone top-level script**, where a relative import has no package context to resolve against and fails outright. `scripts/pyinstaller_entry.py` is a two-line shim that does the equivalent import as an absolute one (`from nerd.cli import main`) instead, purely so PyInstaller has something it can actually analyze. It changes nothing about NERD's behavior. It's packaging plumbing, not a second entry point with different behavior.

### Why `pathex=["."]` is in `nerd.spec` and matters

This is the single most important line in the spec file, and it was found by actually building and running the executable, not anticipated in advance. NERD is normally installed editable (`pip install -e .`), which (since `pip` 21.3-era editable installs, PEP 660) works via import hooks (a `.pth` file plus a generated finder module) rather than the package's files simply existing under `site-packages`. PyInstaller's static import analysis doesn't follow those hooks. Without `pathex=["."]` telling it to also look in the project root directly, a build **completes successfully**, no error, a binary is produced, but running it fails immediately with:

```
ModuleNotFoundError: No module named 'nerd'
```

This is a nasty failure mode specifically because the build itself gives no indication anything's wrong. It's why `.github/workflows/build.yml` has an explicit smoke-test step (`nerd --help`) right after building, on every platform in the matrix: a clean PyInstaller exit code is not sufficient evidence the binary actually works.

### Why the build is console-mode (`console=True`)

NERD is a dual CLI/GUI tool: `nerd run ...` needs to print to a terminal, `nerd` with no arguments launches the GUI. A Windows executable's subsystem (console vs. windowed) is fixed at build time, you can't have one binary dynamically choose. Building windowed (`console=False`) would make GUI usage prettier (no console flash) but would **silently swallow all `stdout`/`stderr`** for CLI usage, making `nerd run`/`nerd check`/etc. useless from a terminal. Console mode was chosen deliberately as the option that keeps the tool fully functional in both modes, at the cost of a console window appearing briefly alongside the GUI when double-clicked. See [Possible improvements](#possible-improvements) for the alternative.

## Building locally

```bash
git clone https://github.com/Hexadecinull/NERD.git
cd NERD
pip install -e .
pip install pyinstaller
pyinstaller nerd.spec --noconfirm
```

The executable lands in `dist/`: `dist/nerd.exe` on Windows, `dist/nerd` on macOS/Linux. Sanity-check it before trusting it:

```bash
./dist/nerd --help     # should print usage, not a traceback
./dist/nerd check      # should find da65/ca65/ld65 if cc65 is installed
```

On Linux, building requires the `python3-tk` system package (`sudo apt install python3-tk`) even though the *end-user* running the built executable doesn't need Python or Tk installed at all, everything gets bundled into the single output file.

## Building via CI

`.github/workflows/build.yml` builds all three platforms (via a matrix: `windows-latest`, `macos-latest`, `ubuntu-latest`) and runs automatically on:

- **Pushing a tag matching `v*`** (e.g. `v0.2.0`): also creates a GitHub release and attaches the three executables to it automatically, named `nerd-windows-x64.exe`, `nerd-macos-arm64`, and `nerd-linux-x64`.
- **Manual trigger** (`workflow_dispatch`, from the Actions tab): builds and uploads as workflow artifacts for testing, without cutting a release.

To cut a release:

```bash
git tag v0.2.0
git push origin v0.2.0
```

## Customizing the build

All of this goes in `nerd.spec`:

- **Icon**: add `icon="path/to/icon.ico"` (Windows) to the `EXE(...)` call. macOS wants a `.icns`; PyInstaller's docs cover per-platform icon handling in more detail than is worth duplicating here.
- **Name**: change `name="nerd"`, this affects the output filename (`dist/<name>.exe` etc.), not the `nerd` console-script name from `pyproject.toml`, which is separate.
- **Windowed build**: set `console=False` if you specifically want a GUI-only build with no console window. See the tradeoff explained above first.
- **Extra hidden imports**: if you add a dependency PyInstaller's analysis doesn't automatically detect (this can happen with plugins/dynamically-imported modules), add it to `hiddenimports=[...]`.

## Known limitations

- **No code signing.** The built executables are unsigned. Windows SmartScreen and macOS Gatekeeper will both warn on first run ("Windows protected your PC" / "cannot be opened because the developer cannot be verified"). This is normal for an unsigned open-source binary, not a sign of corruption. Users can proceed via "More info → Run anyway" (Windows) or right-click → Open (macOS), but it's worth knowing about before you hand this to someone non-technical.
- **`macos-latest` currently means Apple Silicon (arm64).** There's no Intel (`x86_64`) build. If that's needed, add an `macos-13` (or similar Intel-runner) leg to `build.yml`'s matrix.
- **`cc65` isn't bundled.** See below.

## Possible improvements

Contributions welcome on any of these:

- **Bundle `cc65`** into the executable so it's a true zero-dependency download. Non-trivial: `cc65` isn't a Python package, so this means vendoring platform-specific binaries and adjusting `nerd.core.tools`'s discovery to check a bundled path first.
- **Ship a second, windowed-only build** (`nerdw.exe`-style, mirroring Python's own `python.exe`/`pythonw.exe` convention) for a cleaner GUI-only double-click experience, alongside (not instead of) the console build the CLI needs.
- **Code signing** for Windows/macOS, which needs a paid certificate/Apple Developer account and isn't something CI can do for free.
