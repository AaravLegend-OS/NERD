# Contributing

## Requirements

- Python 3.10 or later.
- NESASM 3.1 on `PATH` for assembler integration tests.
- Optional Mesen 2 for generating Code/Data Logs used by the disassembly workflow.

Install development dependencies with `python -m pip install -e ".[dev]"`.

## Tests

Run `pytest tests/ -v`, `ruff check .` and `mypy nerd`. Add tests for both generated source structure and real NESASM assembly where a toolchain test is appropriate. Synthetic ROM tests should cover mapper IDs, 8 KiB PRG bank boundaries, CHR PCX generation, trainer preservation and exact header restoration.

## Design rule

Generated assembly must use syntax supported by the supplied NESASM 3.1 source. In particular, use `.incchr` for PCX-to-CHR conversion, `.BYTE`/`.DB` for byte data, `.BANK` for physical 8 KiB bank selection, and `.ORG` for the bank-relative address page. Do not introduce ca65 segments, linker configuration or syntax into the NESASM output path.
