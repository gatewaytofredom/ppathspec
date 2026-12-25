"""Which rule wins when several match.

A rule matching the path itself outranks a rule that only matches one of its directories.
Regression tests for gatewaytofredom/ppathspec#1.
"""

from __future__ import annotations

import os
import pathlib
import random
import shutil
import subprocess

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from ppathspec import GitIgnoreSpec, PathSpec
from ppathspec.patterns.gitignore import GitIgnoreSpecPattern

# (lines, path, ignored, index of the deciding line)
CASES: list[tuple[list[str], str, bool, int | None]] = [
    # A negated directory must not rescue files that their own rule ignores.
    (["*.env", "!config"], "config/prod.env", True, 0),
    (["*.env", "!config/"], "config/prod.env", True, 0),
    (["*.env", "!/config"], "config/prod.env", True, 0),
    (["*.key", "!/certs"], "certs/a.key", True, 0),
    (["*", "!b"], "b/a", True, 0),
    (["secret", "!/app"], "app/secret", True, 0),
    (["*.log", "!logs/"], "logs/deep/er/x.log", True, 0),
    (["*.env", "!config", "build/"], "config/prod.env", True, 0),
    # A negation that matches the file itself still re-includes it.
    (["*.env", "!config/prod.env"], "config/prod.env", False, 1),
    (["*.env", "!keep.env"], "config/keep.env", False, 1),
    (["*.env", "!config/*.env"], "config/prod.env", False, 1),
    (["*", "!*.py"], "pkg/mod.py", False, 1),
    # A negation of a directory still works when only directory rules are involved.
    (["build/", "!build/"], "build/out.o", False, 1),
    # `*` matches the path itself, so it outranks a directory-only negation even for the directory
    # path. git disagrees here (it re-includes `keep/`); this library follows pathspec.
    (["*", "!keep/"], "keep/", True, 0),
    # The last matching file rule wins, and so does the last matching directory rule.
    (["*.env", "!*.env", "*.env"], "a.env", True, 2),
    (["build/", "!build/", "build/"], "build/out.o", True, 2),
    # Directory rules decide when no rule matches the file itself.
    (["config/"], "config/prod.env", True, 0),
    (["config"], "config/prod.env", True, 0),
    # Nothing matches: neither ignored nor re-included.
    (["*.env", "!config"], "src/main.py", False, None),
    (["*.env"], "env/readme.md", False, None),
    (["secret", "!/app"], "app/secrets", False, 1),
    (["/certs"], "src/certs", False, None),
]


def _ids(case: tuple[list[str], str, bool, int | None]) -> str:
    return f"{' '.join(case[0])} -> {case[1]}"


@pytest.mark.parametrize(("lines", "path", "ignored", "index"), CASES, ids=map(_ids, CASES))
def test_case(lines: list[str], path: str, ignored: bool, index: int | None) -> None:
    spec = GitIgnoreSpec.from_lines(lines)
    result = spec.check_file(path)
    assert spec.match_file(path) is ignored
    assert result.index == index
    assert result.include is (None if index is None else ignored)


@pytest.mark.parametrize(("lines", "path", "ignored", "index"), CASES, ids=map(_ids, CASES))
def test_case_matches_pathspec(lines: list[str], path: str, ignored: bool, index: int | None) -> None:
    pathspec = pytest.importorskip("pathspec")
    result = pathspec.GitIgnoreSpec.from_lines(lines).check_file(path)
    assert (bool(result.include), result.index) == (ignored, index)


@pytest.mark.parametrize("lines", [["*.env", "!config"], ["secret", "!/app"], ["*", "!b"]])
def test_every_way_of_building_a_spec_gives_the_same_precedence(lines: list[str]) -> None:
    path = {"*.env": "config/prod.env", "secret": "app/secret", "*": "b/a"}[lines[0]]
    first, second = lines
    added = GitIgnoreSpec.from_lines([first]) + GitIgnoreSpec.from_lines([second])
    iadded = GitIgnoreSpec.from_lines([first])
    iadded += PathSpec.from_lines("gitignore", [second])
    assigned = GitIgnoreSpec.from_lines([])
    assigned.patterns = [GitIgnoreSpecPattern(line) for line in lines]
    for spec in (GitIgnoreSpec([GitIgnoreSpecPattern(line) for line in lines]), added, iadded, assigned):
        assert spec.match_file(path) is True
        assert [r.include for r in spec.check_files([path])] == [True]


# --- properties ---

_PATTERNS = [
    "a", "b", "c", "a/", "b/", "/a", "/b", "a/b", "a/b/", "/a/b", "*", "**", "*/", "**/", "*.x", "a*", "?",
    "[ab]", "[!a]", "a/*", "**/a", "**/a/", "a/**/b", "a/**/b/", "**/a/**/b", "**/a/b", "a/*/c", "*/b",
    "b.x", "**/*", "*/*", "/*", "a ", "\\!a", "#a", "", "a/**", "**/a/**", "**/*/**",
]  # fmt: skip
_LINE = st.builds(
    lambda negate, pattern: "!" + pattern if negate and pattern and pattern[0] != "#" else pattern,
    st.booleans(),
    st.sampled_from(_PATTERNS),
)
_PATH = st.builds(
    lambda parts, slash: "/".join(parts) + slash,
    st.lists(st.sampled_from(["a", "b", "c", "a.x", "b.x", "ab", "!a"]), min_size=1, max_size=4),
    st.sampled_from(["", "/"]),
)


@given(lines=st.lists(_LINE, min_size=1, max_size=6), paths=st.lists(_PATH, min_size=1, max_size=8))
@settings(max_examples=1500, deadline=None)
def test_paths_match_pathspec_including_the_deciding_line(lines: list[str], paths: list[str]) -> None:
    pathspec = pytest.importorskip("pathspec")
    reference = pathspec.GitIgnoreSpec.from_lines(lines)
    spec = GitIgnoreSpec.from_lines(lines)
    for path in paths:
        want, got = reference.check_file(path), spec.check_file(path)
        assert (got.include, got.index) == (want.include, want.index), (lines, path)


# --- against git itself ---

_GIT_PATTERNS = [
    "a", "b", "a/", "b/", "/a", "/b", "f", "g", "*.x", "a/b", "a/b/", "*", "a/*", "**/a", "**/f", "a/**/f",
    "f*", "/*", "[ab]", "?",
]  # fmt: skip


def _tree() -> list[str]:
    leaves = ["f", "f.x", "g"]
    dirs = ["a", "b"]
    return (
        leaves
        + [f"{d}/{n}" for d in dirs for n in leaves]
        + [f"{d}/{e}/{n}" for d in dirs for e in dirs for n in leaves]
    )


def _git_ignored(repo: pathlib.Path, paths: list[str]) -> dict[str, bool]:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    run = subprocess.run(
        ["git", "-c", f"core.excludesfile={os.devnull}", "check-ignore", "--no-index", "-z", "--stdin", "-v", "-n"],
        cwd=repo,
        env=env,
        input="\0".join(paths).encode() + b"\0",
        capture_output=True,
    )
    assert run.returncode in (0, 1), run.stderr
    fields = run.stdout.split(b"\0")[:-1]
    # Records are: source, line number, pattern, path.
    return {
        fields[i + 3].decode(): bool(fields[i + 2]) and not fields[i + 2].startswith(b"!")
        for i in range(0, len(fields), 4)
    }


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_random_specs_match_git(tmp_path: pathlib.Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    files = _tree()
    for name in files:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    directories = sorted({f.rsplit("/", 1)[0] + "/" for f in files if "/" in f})

    rng = random.Random(20261224)
    compared = 0
    for _ in range(300):
        lines = [rng.choice(["", "!"]) + rng.choice(_GIT_PATTERNS) for _ in range(rng.randint(1, 5))]
        (tmp_path / ".gitignore").write_text("\n".join(lines) + "\n")
        git = _git_ignored(tmp_path, directories + files)
        spec = GitIgnoreSpec.from_lines(lines)
        for path in files:
            parts = path.split("/")
            # Git never re-includes a file under an ignored directory; pathspec does. Skip those.
            if any(git["/".join(parts[:i]) + "/"] for i in range(1, len(parts))):
                continue
            assert spec.match_file(path) is git[path], (lines, path)
            compared += 1
    assert compared > 2000
