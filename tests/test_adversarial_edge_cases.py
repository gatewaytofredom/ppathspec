from __future__ import annotations

import pathlib

import ppathspec
import pytest
from ppathspec import GitIgnoreSpec, PathSpec
from ppathspec.patterns.gitignore import GitIgnorePatternError


def test_input_types_str_bytes_bytearray_pathlike() -> None:
    spec = GitIgnoreSpec.from_lines(["*.pyc", "__pycache__/"])
    assert spec.match_file("foo/bar.pyc") is True
    assert spec.match_file(b"foo/bar.pyc") is True
    assert spec.match_file(bytearray(b"foo/bar.pyc")) is True
    assert spec.match_file(pathlib.Path("foo/bar.pyc")) is True
    assert spec.match_file("foo/bar.py") is False


def test_invalid_utf8_and_bad_types() -> None:
    spec = GitIgnoreSpec.from_lines(["*.py"])
    with pytest.raises(UnicodeDecodeError):
        spec.match_file(b"\xff\xfe.py")
    with pytest.raises(UnicodeDecodeError):
        spec.match_file(bytearray(b"\x80.py"))
    with pytest.raises(TypeError):
        spec.match_file(123)  # type: ignore[arg-type]


def test_negation_and_dir_override() -> None:
    # Matches pathspec 1.1.1 / yamllint semantics: later negation overrides earlier dir rule.
    spec = GitIgnoreSpec.from_lines(["*.dont-lint-me.yaml", "/bin/", "!/bin/*.lint-me-anyway.yaml"])
    assert spec.match_file("./bin/file.lint-me-anyway.yaml") is False
    assert spec.match_file("bin/other.yaml") is True

    spec2 = GitIgnoreSpec.from_lines(["build/", "!build/", "build/*", "!build/app.exe"])
    assert spec2.match_file("build/app.exe") is False
    assert spec2.match_file("build/other.o") is True

    # Re-including a subdirectory under an excluded wildcard (black test_gitignore_reinclude)
    spec3 = GitIgnoreSpec.from_lines(["exclude/*", "!exclude/still_exclude/"])
    assert spec3.match_file("exclude/still_exclude/a.py") is False
    assert spec3.match_file("exclude/other.py") is True


def test_gitignore_edge_cases() -> None:
    spec = GitIgnoreSpec.from_lines(
        [
            "# comment",
            r"\#notcomment",
            r"\!notneg",
            "trailing_space\\ ",
            "unquoted_space   ",
            "[[:digit:]].txt",
            "a/**/",
        ]
    )
    assert spec.match_file("#notcomment") is True
    assert spec.match_file("!notneg") is True
    assert spec.match_file("trailing_space ") is True
    assert spec.match_file("unquoted_space") is True
    assert spec.match_file("unquoted_space   ") is False
    assert spec.match_file("5.txt") is True
    assert spec.match_file("a/b/") is True
    assert spec.match_file("a/") is False

    spec_all = GitIgnoreSpec.from_lines(["***"])
    assert spec_all.match_file("anything/at/all.txt") is True


def test_invalid_pattern_raises_gitignore_pattern_error() -> None:
    with pytest.raises(GitIgnorePatternError):
        GitIgnoreSpec.from_lines(["!"])
    with pytest.raises(GitIgnorePatternError):
        ppathspec._ppathspec.validate_gitignore_pattern("[z-a]", "raise")
    with pytest.raises(GitIgnorePatternError):
        ppathspec._ppathspec.validate_gitignore_pattern("foo\\", "raise")
    with pytest.raises(GitIgnorePatternError):
        ppathspec._ppathspec.validate_gitignore_pattern("[[:bogus:]]", "raise")


def test_spec_algebra_and_tree_matching(tmp_path: pathlib.Path) -> None:
    s1 = GitIgnoreSpec.from_lines(["*.log"])
    s2 = GitIgnoreSpec.from_lines(["!keep.log"])
    combined = s1 + s2
    assert len(combined) == 2
    assert combined.match_file("app.log") is True
    assert combined.match_file("keep.log") is False
    assert combined == GitIgnoreSpec.from_lines(["*.log", "!keep.log"])

    s1 += s2
    assert s1 == combined

    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.log").write_text("y")
    matched = list(combined.match_tree_files(tmp_path))
    assert matched == ["b.log"]

    ps = PathSpec.from_lines("gitignore", ["*.py"])
    assert ps.match_file("main.py") is True
