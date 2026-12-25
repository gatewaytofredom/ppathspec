# ppathspec

[![CI](https://github.com/gatewaytofredom/ppathspec/actions/workflows/ci.yml/badge.svg)](https://github.com/gatewaytofredom/ppathspec/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/ppathspec.svg)](https://pypi.org/project/ppathspec/)
[![Python Versions](https://img.shields.io/pypi/pyversions/ppathspec.svg)](https://pypi.org/project/ppathspec/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/gatewaytofredom/ppathspec/blob/main/LICENSE)

Fast gitignore-style file path pattern matching for Python — a drop-in replacement for `pathspec` that is **7–14x faster** at compiling `.gitignore` rules and matching thousands of file paths.

## Install

```bash
pip install ppathspec
```

Prebuilt wheels are included for Linux, macOS, and Windows (Python 3.9+, no Rust toolchain needed).

## Usage

```python
from ppathspec import GitIgnoreSpec

spec = GitIgnoreSpec.from_lines(["*.pyc", "__pycache__/", "build/", "!build/keep.txt"])
spec.match_file("src/__pycache__/mod.cpython-312.pyc")  # True
list(spec.match_files(["src/main.py", "build/out.o", "build/keep.txt"]))  # ["build/out.o"]
```

## Performance

Version 0.1.1 against `pathspec` 1.1.1, on a 31-rule `.gitignore` and 2,000 file paths (Python 3.12, median of repeated runs of `benchmarks/bench.py`):

| Workload | `pathspec` (x86-64) | `ppathspec` (x86-64, i5-12400) | `pathspec` (M4) | `ppathspec` (Apple M4) |
|---|---:|---:|---:|---:|
| Compile 31 rules (x200) | 22.14 ms | **1.57 ms** (14.1x) | 12.13 ms | **1.29 ms** (9.4x) |
| `match_file` (2,000 paths) | 11.88 ms | **1.57 ms** (7.6x) | 7.78 ms | **1.11 ms** (7.0x) |
| `match_files` (2,000 paths) | 11.85 ms | **1.47 ms** (8.1x) | 7.76 ms | **1.02 ms** (7.6x) |

[BENCHMARKS.md](https://github.com/gatewaytofredom/ppathspec/blob/main/BENCHMARKS.md) has the figures for every version.

## Differences from `pathspec`

A pattern ending in `/**/`, such as `a/**/`, ignores the directories below `a` and what is in them, but not files directly in `a`, which is what git does. `pathspec` ignores those files too, and also matches `a/` itself.

## Under the hood

- Written in Rust (PyO3) with zero external runtime dependencies and runtime SIMD dispatch (AVX2 / SSE2 / ARM64 NEON)
- Compact `cp39-abi3` wheel with PEP 561 type stubs (`py.typed` + `__init__.pyi`). The published wheels are for standard CPython; free-threaded Python 3.14t builds from source (`gil_used = false`), and 3.13t is not supported
- Verified with Hypothesis differential fuzzing against `pathspec` and tested as a drop-in replacement in `black`, `yamllint`, and `hatchling`

## License

MIT
