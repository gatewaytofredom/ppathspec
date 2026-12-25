# Benchmarks by version

Every commit on `main` was built as a release wheel and timed with the same `benchmarks/bench.py`,
on Python 3.12 against pathspec 1.1.1. Each cell is the median of 7 rounds, with the versions
interleaved within a round. It reads `this library's time (times faster than the reference)`.
0.1.1 is the last row of each table.

## x86-64 (i5-12400, Linux)

| Version | compile (x200) | match_file (2k) | match_files (2k) |
|---|---:|---:|---:|
| 0.1.0 | 1.79 ms (11.77x) | 1.67 ms (6.74x) | 1.57 ms (7.11x) |
| after #4: Match the directory path itself for patterns ending in /** | 1.83 ms (11.50x) | 1.74 ms (6.58x) | 1.63 ms (6.92x) |
| after #5: Report ignored files from check_files and check_tree_files | 1.52 ms (13.99x) | 1.75 ms (6.98x) | 1.63 ms (7.30x) |
| after #6: Rank a match on the path above a match on its directory | 1.53 ms (13.75x) | 1.50 ms (8.09x) | 1.41 ms (8.39x) |

## Apple M4 (macOS)

| Version | compile (x200) | match_file (2k) | match_files (2k) |
|---|---:|---:|---:|
| 0.1.0 | 1.23 ms (9.77x) | 1.20 ms (6.27x) | 1.12 ms (6.75x) |
| after #4: Match the directory path itself for patterns ending in /** | 1.22 ms (9.93x) | 1.17 ms (6.49x) | 1.09 ms (6.95x) |
| after #5: Report ignored files from check_files and check_tree_files | 1.28 ms (9.49x) | 1.21 ms (6.35x) | 1.12 ms (6.84x) |
| after #6: Rank a match on the path above a match on its directory | 1.24 ms (9.56x) | 1.05 ms (7.23x) | 0.97 ms (7.80x) |
