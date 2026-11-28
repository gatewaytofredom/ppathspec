from __future__ import annotations

import concurrent.futures
import tracemalloc

from ppathspec import GitIgnoreSpec


def test_multithreaded_concurrency() -> None:
    spec = GitIgnoreSpec.from_lines(
        [
            "*.pyc",
            "__pycache__/",
            "build/",
            "dist/",
            ".venv/",
            "*.egg-info/",
            "!src/**/*.py",
            "docs/_build/",
        ]
    )
    paths = [
        "src/app/main.py",
        "src/app/__pycache__/main.cpython-312.pyc",
        "build/lib/foo.py",
        "docs/_build/html/index.html",
        "README.md",
    ] * 200

    def worker(_: int) -> list[bool]:
        return [spec.match_file(p) for p in paths]

    expected = worker(0)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(16)))
    for res in results:
        assert res == expected


def test_no_memory_leaks_tracemalloc() -> None:
    lines = ["*.pyc", "__pycache__/", "build/", "!build/", "build/*", "!build/keep.txt"]
    # Warmup
    for _ in range(500):
        s = GitIgnoreSpec.from_lines(lines)
        s.match_file("src/__pycache__/mod.pyc")

    tracemalloc.start()
    snap1 = tracemalloc.take_snapshot()
    for _ in range(25000):
        s = GitIgnoreSpec.from_lines(lines)
        s.match_file("src/__pycache__/mod.pyc")
        s.match_file("build/keep.txt")
    snap2 = tracemalloc.take_snapshot()
    tracemalloc.stop()

    diff = sum(stat.size_diff for stat in snap2.compare_to(snap1, "lineno"))
    # Allow small Python allocator jitter, fail on real leaks.
    assert diff < 512 * 1024, f"Memory grew by {diff} bytes over 25k iterations"
