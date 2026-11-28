from __future__ import annotations

import ppathspec
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

pathspec = pytest.importorskip("pathspec")

SEG_CHARS = "abc012_-"
PATTERN_TOKEN = st.sampled_from(
    [
        "*.py",
        "*.pyc",
        "__pycache__/",
        "build/",
        "!important.py",
        "!build/",
        "!build/keep.txt",
        "/root_only",
        "a/**/b",
        "a/**",
        "**/foo",
        "foo*",
        "*bar",
        "f?o",
        "[a-c]*.txt",
        "[!a-c].log",
        "# comment",
        "",
        "   ",
        "space\\ ",
        "a/b/c",
        "docs/_build/",
        "**/",
        "*",
    ]
)

PATH_SEG = st.text(alphabet=SEG_CHARS, min_size=1, max_size=6)
FILE_PATH = st.builds(
    lambda segs, lead, trail: f"{lead}{'/'.join(segs)}{trail}",
    st.lists(PATH_SEG, min_size=1, max_size=5),
    st.sampled_from(["", "./", "/"]),
    st.sampled_from(["", "/"]),
)


@given(lines=st.lists(PATTERN_TOKEN, min_size=0, max_size=15), paths=st.lists(FILE_PATH, min_size=1, max_size=10))
@settings(max_examples=200, deadline=None)
def test_differential_gitignore_spec(lines: list[str], paths: list[str]) -> None:
    ref = pathspec.GitIgnoreSpec.from_lines(lines)
    ours = ppathspec.GitIgnoreSpec.from_lines(lines)
    for p in paths:
        assert ours.match_file(p) == ref.match_file(p), f"Mismatch for lines={lines!r}, path={p!r}"
        ours_chk = ours.check_file(p)
        ref_chk = ref.check_file(p)
        assert ours_chk.include == ref_chk.include, f"CheckResult mismatch for lines={lines!r}, path={p!r}"


@given(path=FILE_PATH)
@settings(max_examples=200, deadline=None)
def test_differential_normalize_file(path: str) -> None:
    assert ppathspec.util.normalize_file(path) == pathspec.util.normalize_file(path)
