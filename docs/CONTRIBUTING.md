# Contributing to NERD

Thanks for considering it. This covers how to get set up, what's expected of a PR, and (since it's by far the most-requested gap) how to approach bank-switched mapper support specifically.

Read [ARCHITECTURE.md](ARCHITECTURE.md) first if you're touching anything in `nerd/core/`. Several things in there look like they could be simplified and aren't, for reasons explained in that document.

## Ways to contribute

- **Bug reports**: use the [Bug report](../.github/ISSUE_TEMPLATE/bug_report.yml) issue template.
- **Feature requests**: use the [Feature request](../.github/ISSUE_TEMPLATE/feature_request.yml) template.
- **Mapper support**: the single biggest gap (see below), use the [Mapper support request](../.github/ISSUE_TEMPLATE/mapper_support.yml) template, whether you're requesting it or offering to build it.
- **Documentation**: this file and its neighbors in `docs/` are fair game for PRs like anything else.
- **Code**: see the workflow below.

## Development setup

```bash
git clone https://github.com/Hexadecinull/NERD.git
cd NERD
pip install -e ".[dev]"   # adds pytest, ruff, mypy
sudo apt install cc65     # or your platform's equivalent, see the README's Getting Started section
```

## Before opening a PR

```bash
ruff check .          # lint
ruff format .          # format (or `ruff format --check .` to only check)
mypy nerd               # type-check
pytest tests/ -v          # unit tests + the real-toolchain integration test
```

All four run in CI (`.github/workflows/ci.yml`) on every push/PR. Running them locally first just saves a round trip. The PR template has a checklist mirroring this.

### Rule: no copyrighted ROM data, anywhere

Test fixtures, example files, screenshots, everything: must not include actual game ROM content. This project's own validation during development used a real commercial ROM, but that ROM is not, and will not be, committed anywhere in this repository. Every existing test builds a synthetic ROM in a few lines instead (fixed fill bytes, no real code or graphics): see `tests/test_pipeline_integration.py`'s `_make_rom()` for the pattern, or `tests/test_rom.py`'s `make_ines()` for a more configurable version. Follow the same approach for anything new. This isn't just a legal precaution; it's also what keeps the test suite runnable by anyone who clones the repo, without needing to separately obtain a ROM.

## Coding conventions

- **Type hints throughout**, checked with `mypy` (see `[tool.mypy]` in `pyproject.toml`). The GUI module is checked less strictly (`disallow_untyped_defs = false` for `nerd.gui.*`) because Tkinter's stubs are incomplete enough that fighting them line-by-line isn't worth it. That relaxation is scoped to the GUI specifically, not a general opt-out.
- **`ruff` for lint + format** (config in `pyproject.toml`); 119-character line length. Import order matters (`ruff check --fix` will sort it for you).
- **`nerd/core/` has no CLI/GUI knowledge**, and `nerd/cli.py`/`nerd/gui/app.py` have no disassembly logic. Both are thin translators to/from `nerd.core.pipeline.Pipeline`. Keep it that way; if you're adding a feature, the actual logic almost certainly belongs in `core/`.
- **Log via the `log` callback, not `print`**, inside anything `Pipeline` calls: this is what lets the same code path feed both the CLI's stdout and the GUI's log pane.
- **Docstrings explain *why*, not just *what*,** particularly in `core/`. Several modules include a paragraph on a design decision that looks arbitrary until you know the reason (see `cdl.py`'s module docstring, or the `STARTADDR` comment in `pipeline.py`). If you find another one of these while working on something, it's worth writing down before it's forgotten.

## Extending bank-switched mapper analysis

NERD now accepts up to 512 KiB PRG-ROM and emits lossless 16 KiB `.byte` source files for PRG images larger than 32 KiB. It also emits CHR-ROM as editable 1 KiB source files containing NES 2bpp tile records, up to 256 KiB. The current limitation is **semantic** rather than byte preservation: NERD does not yet infer mapper-specific runtime bank selection, identify executable regions in each switched bank, or resolve bank-local control flow.

A good next step is mapper-aware CDL interpretation and per-bank `da65` runs, with unique symbol namespaces for banks that share CPU addresses. Keep the existing exact-byte fallback for unknown or unclassified ranges. Add synthetic multi-bank tests that prove all source bytes are retained and the reconstructed ROM's SHA-256 matches the input.

## Pull request process

1. Fork, branch, make your change.
2. Run the checks above.
3. Open a PR, the template will prompt for the relevant checklist.
4. CI runs automatically (lint, type-check, tests, and CodeQL). A maintainer will review once it's green.

Small, focused PRs are easier to review than large ones: if a change naturally splits into independent pieces (e.g. "refactor X" and "add feature Y that depends on X"), consider opening them separately.

## Reporting a security issue

If you've found something that looks like an actual security vulnerability (as opposed to a regular bug), please use GitHub's private vulnerability reporting (repository **Security** tab → **Report a vulnerability**) rather than a public issue, so there's time to address it before it's publicly visible.

## Code of conduct

Be respectful, assume good faith, and keep discussion focused on the technical substance. Maintainers may close or lock discussions that don't meet this bar.
