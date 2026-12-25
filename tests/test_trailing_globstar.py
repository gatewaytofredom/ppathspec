"""A pattern ending in `/**` matches what is below the directory, and the directory written as `dir/`.

Regression tests for gatewaytofredom/ppathspec#3.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from ppathspec import GitIgnoreSpec


@pytest.mark.parametrize(
    ("pattern", "path"),
    [
        ("a/**", "a/"),
        ("a/**", "a/b"),
        ("a/**", "a/b/"),
        ("a/**", "a/b/c"),
        ("/a/**", "a/"),
        ("a/b/**", "a/b/"),
        ("**/a/**", "a/"),
        ("**/a/**", "x/a/"),
        ("**/a/**", "x/y/a/z"),
        ("**/*/**", "a/"),
        ("a/*/**", "a/b/"),
    ],
)
def test_matches(pattern: str, path: str) -> None:
    assert GitIgnoreSpec.from_lines([pattern]).match_file(path) is True


@pytest.mark.parametrize(
    ("pattern", "path"),
    [
        ("a/**", "a"),  # a file called `a`
        ("a/**", "b/"),
        ("a/**", "x/a/"),  # anchored to the root
        ("a/**", "ab/"),
        ("a/b/**", "a/"),
        ("**/a/**", "a"),
        ("**/a/**", "x/a"),
        ("**/a/**", "x/ab/"),
        ("a/*/**", "a/"),
        ("a/**/", "a/"),  # trailing slash: only what is below `a`
        ("a/**/", "a/b"),  # and only directories, as git does
    ],
)
def test_does_not_match(pattern: str, path: str) -> None:
    assert GitIgnoreSpec.from_lines([pattern]).match_file(path) is False


@pytest.mark.parametrize("path", ["a/", "x/a/"])
def test_negation_applies_to_the_directory_path_too(path: str) -> None:
    spec = GitIgnoreSpec.from_lines(["a/", "!**/a/**"])
    assert spec.match_file(path) == spec.check_file(path).include


_SEGMENT = st.sampled_from(["a", "b", "ab", "x"])
_PATH = st.builds(
    lambda parts, slash: "/".join(parts) + slash,
    st.lists(_SEGMENT, min_size=1, max_size=4),
    st.sampled_from(["", "/"]),
)
_PATTERN = st.sampled_from(["a/**", "/a/**", "a/b/**", "**/a/**", "**/*/**", "a/*/**", "a/**/b/**", "a*/**", "?/**"])


@given(pattern=_PATTERN, negate=st.booleans(), path=_PATH)
@settings(max_examples=1500, deadline=None)
def test_matches_pathspec(pattern: str, negate: bool, path: str) -> None:
    pathspec = pytest.importorskip("pathspec")
    lines = ["!" + pattern] if negate else [pattern]
    want = pathspec.GitIgnoreSpec.from_lines(lines).check_file(path)
    got = GitIgnoreSpec.from_lines(lines).check_file(path)
    assert (got.include, got.index) == (want.include, want.index)
