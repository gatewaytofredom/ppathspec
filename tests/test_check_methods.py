"""Every matching method reports the same verdict.

Regression tests for gatewaytofredom/ppathspec#2.
"""

from __future__ import annotations

import pathlib

import pytest
from ppathspec import GitIgnoreSpec, PathSpec, RegexPattern
from ppathspec.patterns.gitignore import GitIgnoreSpecPattern

LINES = ["*.env", "build/", "!keep.env"]
# path -> (include, index of the deciding line)
EXPECTED: dict[str, tuple[bool | None, int | None]] = {
    "a.env": (True, 0),
    "sub/b.env": (True, 0),
    "build/out.o": (True, 1),
    "keep.env": (False, 2),
    "main.py": (None, None),
    "sub/build.txt": (None, None),
}
IGNORED = sorted(path for path, (include, _) in EXPECTED.items() if include)
KEPT = sorted(set(EXPECTED) - set(IGNORED))


def _from_lines() -> GitIgnoreSpec:
    return GitIgnoreSpec.from_lines(LINES)


def _from_objects() -> GitIgnoreSpec:
    return GitIgnoreSpec([GitIgnoreSpecPattern(line) for line in LINES])


def _added() -> GitIgnoreSpec:
    return GitIgnoreSpec.from_lines(LINES[:1]) + GitIgnoreSpec.from_lines(LINES[1:])


def _added_in_place() -> GitIgnoreSpec:
    spec = GitIgnoreSpec.from_lines(LINES[:1])
    spec += GitIgnoreSpec.from_lines(LINES[1:])
    return spec


def _added_path_spec() -> GitIgnoreSpec:
    spec = GitIgnoreSpec.from_lines(LINES[:1])
    spec += PathSpec.from_lines("gitignore", LINES[1:])
    return spec


def _objects_added_in_place() -> GitIgnoreSpec:
    spec = GitIgnoreSpec([GitIgnoreSpecPattern(LINES[0])])
    spec += GitIgnoreSpec([GitIgnoreSpecPattern(line) for line in LINES[1:]])
    return spec


def _patterns_assigned() -> GitIgnoreSpec:
    spec = GitIgnoreSpec.from_lines(["*.py"])
    spec.patterns = [GitIgnoreSpecPattern(line) for line in LINES]
    return spec


BUILDERS = [
    _from_lines,
    _from_objects,
    _added,
    _added_in_place,
    _added_path_spec,
    _objects_added_in_place,
    _patterns_assigned,
]


@pytest.fixture
def tree(tmp_path: pathlib.Path) -> pathlib.Path:
    for name in EXPECTED:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    return tmp_path


@pytest.mark.parametrize("build", BUILDERS)
def test_check_file_and_check_files(build) -> None:  # type: ignore[no-untyped-def]
    spec = build()
    results = list(spec.check_files(EXPECTED))
    assert [r.file for r in results] == list(EXPECTED)
    for result in results:
        assert (result.include, result.index) == EXPECTED[result.file]
        single = spec.check_file(result.file)
        assert (single.include, single.index) == EXPECTED[result.file]


@pytest.mark.parametrize("build", BUILDERS)
def test_match_file_and_match_files(build) -> None:  # type: ignore[no-untyped-def]
    spec = build()
    assert sorted(p for p in EXPECTED if spec.match_file(p)) == IGNORED
    assert sorted(spec.match_files(EXPECTED)) == IGNORED
    assert sorted(spec.match_files(EXPECTED, negate=True)) == KEPT


@pytest.mark.parametrize("build", BUILDERS)
def test_tree_methods(build, tree: pathlib.Path) -> None:  # type: ignore[no-untyped-def]
    spec = build()
    checked = {r.file.replace("\\", "/"): (r.include, r.index) for r in spec.check_tree_files(tree)}
    assert checked == EXPECTED
    assert sorted(p.replace("\\", "/") for p in spec.match_tree_files(tree)) == IGNORED
    assert sorted(p.replace("\\", "/") for p in spec.match_tree_files(tree, negate=True)) == KEPT
    entries = [e for e in spec.match_tree_entries(tree) if e.is_file()]
    assert sorted(e.path.replace("\\", "/") for e in entries) == IGNORED


@pytest.mark.parametrize("lines", [[], [""], ["# only a comment"]])
def test_spec_with_no_rules_ignores_nothing(lines: list[str]) -> None:
    spec = GitIgnoreSpec.from_lines(lines)
    assert [(r.include, r.index) for r in spec.check_files(["a.env"])] == [(None, None)]
    assert list(spec.match_files(["a.env"])) == []


def test_custom_pattern_class_keeps_its_own_meaning() -> None:
    class Exact(RegexPattern):
        @classmethod
        def pattern_to_regex(cls, pattern):  # type: ignore[no-untyped-def]
            return "^" + pattern.replace(".", r"\.").replace("*", r"\*") + "$", True

    spec = GitIgnoreSpec.from_lines(["*.env"], Exact)
    assert [r.include for r in spec.check_files(["*.env", "a.env"])] == [True, None]
