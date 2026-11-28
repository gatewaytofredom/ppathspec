from __future__ import annotations

import statistics
import time

import ppathspec

try:
    import pathspec as ref_pathspec
except ImportError:
    ref_pathspec = None  # type: ignore[assignment]


GITIGNORE_LINES = [
    "*.py[cod]",
    "*$py.class",
    "__pycache__/",
    "*.so",
    ".Python",
    "build/",
    "develop-eggs/",
    "dist/",
    "downloads/",
    "eggs/",
    ".eggs/",
    "lib/",
    "lib64/",
    "parts/",
    "sdist/",
    "var/",
    "wheels/",
    "*.egg-info/",
    ".installed.cfg",
    "*.egg",
    ".env",
    ".venv/",
    "env/",
    "venv/",
    "ENV/",
    ".mypy_cache/",
    ".pytest_cache/",
    ".ruff_cache/",
    "docs/_build/",
    "node_modules/",
    "!.venv/keep.txt",
]

PATHS = [
    "src/package/module.py",
    "src/package/sub/helper.py",
    "src/package/__pycache__/module.cpython-312.pyc",
    "tests/unit/test_core.py",
    "build/lib/package/core.so",
    "docs/_build/html/index.html",
    ".mypy_cache/3.12/package/core.meta.json",
    "node_modules/lodash/index.js",
    "README.md",
    "pyproject.toml",
] * 200  # 2,000 paths


def bench_one(fn, iters: int = 5) -> float:
    fn()  # warmup
    times = []
    for _ in range(iters):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(times)


def main() -> None:
    ours_spec = ppathspec.GitIgnoreSpec.from_lines(GITIGNORE_LINES)

    def ours_compile() -> None:
        for _ in range(200):
            ppathspec.GitIgnoreSpec.from_lines(GITIGNORE_LINES)

    def ours_match_2k() -> None:
        for p in PATHS:
            ours_spec.match_file(p)

    def ours_match_2k_batch() -> None:
        list(ours_spec.match_files(PATHS))

    t_ours_compile = bench_one(ours_compile)
    t_ours_match = bench_one(ours_match_2k)
    t_ours_batch = bench_one(ours_match_2k_batch)

    print(f"ppathspec compile (x200):   {t_ours_compile:.2f} ms")
    print(f"ppathspec match_file (2k):  {t_ours_match:.2f} ms")
    print(f"ppathspec match_files (2k): {t_ours_batch:.2f} ms")

    if ref_pathspec is not None:
        ref_spec = ref_pathspec.GitIgnoreSpec.from_lines(GITIGNORE_LINES)

        def ref_compile() -> None:
            for _ in range(200):
                ref_pathspec.GitIgnoreSpec.from_lines(GITIGNORE_LINES)

        def ref_match_2k() -> None:
            for p in PATHS:
                ref_spec.match_file(p)

        def ref_match_2k_batch() -> None:
            list(ref_spec.match_files(PATHS))

        t_ref_compile = bench_one(ref_compile)
        t_ref_match = bench_one(ref_match_2k)
        t_ref_batch = bench_one(ref_match_2k_batch)

        print(f"pathspec  compile (x200):   {t_ref_compile:.2f} ms  (speedup: {t_ref_compile / t_ours_compile:.2f}x)")
        print(f"pathspec  match_file (2k):  {t_ref_match:.2f} ms  (speedup: {t_ref_match / t_ours_match:.2f}x)")
        print(f"pathspec  match_files (2k): {t_ref_batch:.2f} ms  (speedup: {t_ref_batch / t_ours_batch:.2f}x)")


if __name__ == "__main__":
    main()
