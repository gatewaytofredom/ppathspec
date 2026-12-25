# Benchmarks by version

Every commit on `main` that changes the code was built as a release wheel and timed with the same
`benchmarks/bench.py`, on Python 3.12 against pathspec 1.1.1. Each cell is the median over rounds in which
the versions were interleaved, and reads `this library's time (times faster than the reference)`.
0.1.1 is the last row of each table.

## x86-64 (i5-12400, Linux; 31 rounds, pinned to one core)

| Version | compile (x200) | match_file (2k) | match_files (2k) |
|---|---:|---:|---:|
| 0.1.0 | 1.55 ms (14.19x) | 1.74 ms (7.34x) | 1.62 ms (7.70x) |
| after #4: Match the directory path itself for patterns ending in /** | 1.57 ms (13.98x) | 1.77 ms (7.23x) | 1.67 ms (7.35x) |
| after #5: Report ignored files from check_files and check_tree_files | 1.58 ms (13.87x) | 1.82 ms (6.40x) | 1.69 ms (7.02x) |
| after #6: Rank a match on the path above a match on its directory | 1.57 ms (14.06x) | 1.57 ms (7.54x) | 1.46 ms (8.09x) |
| after #8: Upgrade PyO3 to 0.29.3 | 1.57 ms (14.10x) | 1.57 ms (7.57x) | 1.47 ms (8.06x) |

## Apple M4 (macOS; 7 rounds)

| Version | compile (x200) | match_file (2k) | match_files (2k) |
|---|---:|---:|---:|
| 0.1.0 | 1.27 ms (9.81x) | 1.25 ms (6.26x) | 1.17 ms (6.66x) |
| after #4: Match the directory path itself for patterns ending in /** | 1.29 ms (9.64x) | 1.23 ms (6.35x) | 1.14 ms (6.82x) |
| after #5: Report ignored files from check_files and check_tree_files | 1.29 ms (9.54x) | 1.24 ms (6.34x) | 1.15 ms (6.78x) |
| after #6: Rank a match on the path above a match on its directory | 1.28 ms (9.62x) | 1.09 ms (7.61x) | 1.02 ms (8.19x) |
| after #8: Upgrade PyO3 to 0.29.3 | 1.29 ms (9.40x) | 1.11 ms (7.01x) | 1.02 ms (7.61x) |
