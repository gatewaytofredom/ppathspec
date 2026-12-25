"""GitIgnoreSpec backed by the Rust/SIMD GitIgnoreMatcher."""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from typing import Any, TypeVar

from ._ppathspec import GitIgnoreMatcher
from .pathspec import PathSpec
from .pattern import Pattern
from .patterns.gitignore.spec import GitIgnoreSpecPattern
from .util import NORMALIZE_PATH_SEPS, CheckResult, StrPath, TreeEntry, TStrPath, _is_iterable, lookup_pattern

Self = TypeVar("Self", bound="GitIgnoreSpec")


def _resolve_seps(separators: Collection[str] | None) -> list[str] | None:
    if separators is None:
        return NORMALIZE_PATH_SEPS if NORMALIZE_PATH_SEPS else None
    return list(separators)


def _to_str_line(line: str | bytes) -> str:
    if isinstance(line, str):
        return line
    if isinstance(line, (bytes, bytearray)):
        return line.decode("latin1")
    raise TypeError(f"pattern:{line!r} is not a str or bytes.")


def _is_native(pattern: Any) -> bool:
    """Whether the Rust matcher, compiled from the pattern's text, matches the same as the object."""
    return (
        isinstance(pattern, GitIgnoreSpecPattern)
        and isinstance(pattern.pattern, str)
        and type(pattern).match_file is GitIgnoreSpecPattern.match_file
    )


class GitIgnoreSpec(PathSpec[GitIgnoreSpecPattern]):
    """Gitignore-compatible PathSpec accelerated by Rust + SIMD."""

    def __init__(
        self,
        patterns: Sequence[GitIgnoreSpecPattern] | Iterable[GitIgnoreSpecPattern],
        *,
        backend: str | None = None,
        _matcher: GitIgnoreMatcher | None = None,
        _lines: list[str] | None = None,
    ) -> None:
        if _matcher is not None and _lines is not None:
            self._backend_name = backend or "best"
            self._matcher: GitIgnoreMatcher | None = _matcher
            self._lines: list[str] | None = _lines
            self._patterns_cache: Sequence[GitIgnoreSpecPattern] | None = None
            self._reversed_patterns = []
            self._native = True
        else:
            self._backend_name = backend or "best"
            self._compile(patterns if isinstance(patterns, Sequence) else list(patterns))

    def _compile(self, patterns: Sequence[GitIgnoreSpecPattern]) -> None:
        """Rebuild every piece of state that is derived from a sequence of pattern objects."""
        self._patterns_cache = patterns
        self._lines = [str(p) for p in patterns]
        try:
            self._matcher = GitIgnoreMatcher(self._lines)
        except ValueError:
            self._matcher = None
        self._native = all(_is_native(p) for p in patterns)
        self._reversed_patterns = [(i, p) for i, p in reversed(list(enumerate(patterns))) if p.include is not None]

    @property
    def patterns(self) -> Sequence[GitIgnoreSpecPattern]:
        if self._patterns_cache is None:
            lines = self._lines or []
            self._patterns_cache = [GitIgnoreSpecPattern(line) for line in lines]
        return self._patterns_cache

    @patterns.setter
    def patterns(self, value: Sequence[GitIgnoreSpecPattern]) -> None:
        self._compile(value)

    def _match_norm(self, norm_file: str) -> tuple[bool | None, int | None]:
        # `check_files` and `check_tree_files` come through here. A spec built by `from_lines` has no
        # pattern objects to walk, and walking them would not apply gitignore precedence.
        matcher = self._matcher
        if matcher is not None and self._native:
            return matcher.match_normalized(norm_file)
        return super()._match_norm(norm_file)

    def __len__(self) -> int:
        if self._lines is not None:
            return len(self._lines)
        return len(self.patterns)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, GitIgnoreSpec):
            if self._lines is not None and other._lines is not None and self._lines == other._lines:
                return True
            return super().__eq__(other)
        if isinstance(other, PathSpec):
            return False
        return NotImplemented

    def __add__(self: Self, other: PathSpec[Any]) -> Self:
        if isinstance(other, GitIgnoreSpec) and self._native and other._native:
            assert self._lines is not None and other._lines is not None
            combined = [*self._lines, *other._lines]
            return self.__class__(
                (),
                backend=self._backend_name,
                _matcher=GitIgnoreMatcher(combined),
                _lines=combined,
            )
        if isinstance(other, PathSpec):
            return self.__class__([*self.patterns, *other.patterns], backend=self._backend_name)
        return NotImplemented

    def __iadd__(self: Self, other: PathSpec[Any]) -> Self:
        if isinstance(other, GitIgnoreSpec) and self._native and other._native:
            assert self._lines is not None and other._lines is not None
            combined = [*self._lines, *other._lines]
            self._lines = combined
            self._matcher = GitIgnoreMatcher(combined)
            self._patterns_cache = None
            self._reversed_patterns = []
            return self
        if isinstance(other, PathSpec):
            patterns = [*self.patterns, *other.patterns]
            self.patterns = patterns
            return self
        return NotImplemented

    @classmethod
    def from_lines(  # type: ignore[override]
        cls: type[Self],
        lines: Iterable[Any] | str | Callable[[Any], Pattern],
        pattern_factory: str | type[Pattern] | Callable[[Any], Pattern] | None = None,
        *,
        backend: str | None = None,
    ) -> Self:
        if (isinstance(lines, (str, bytes)) or callable(lines)) and _is_iterable(pattern_factory):
            pattern_factory, lines = lines, pattern_factory  # type: ignore[assignment]

        if not _is_iterable(lines):
            raise TypeError(f"lines:{lines!r} is not an iterable.")

        if pattern_factory is None or pattern_factory == "gitignore" or pattern_factory is GitIgnoreSpecPattern:
            str_lines = [_to_str_line(line) for line in lines if line]  # type: ignore[union-attr]
            matcher = GitIgnoreMatcher(str_lines)
            return cls((), backend=backend, _matcher=matcher, _lines=str_lines)

        use_factory: Callable[[Any], Pattern] = (
            lookup_pattern(pattern_factory) if isinstance(pattern_factory, str) else pattern_factory
        )

        assert isinstance(lines, Iterable)
        patterns = [use_factory(line) for line in lines if line]
        return cls(patterns, backend=backend)  # type: ignore[arg-type]

    def match_file(
        self,
        file: StrPath | bytes | bytearray,
        separators: Collection[str] | None = None,
    ) -> bool:
        matcher = self._matcher
        if matcher is not None:
            raw: str | bytes | bytearray = os.fspath(file) if isinstance(file, os.PathLike) else file
            return matcher.match_file(raw, _resolve_seps(separators))
        return super().match_file(file, separators=separators)  # type: ignore[arg-type]

    def check_file(
        self,
        file: TStrPath,
        separators: Collection[str] | None = None,
    ) -> CheckResult[TStrPath]:
        matcher = self._matcher
        if matcher is not None:
            raw: str | bytes | bytearray = os.fspath(file) if isinstance(file, os.PathLike) else file
            include, index = matcher.check_file(raw, _resolve_seps(separators))
            return CheckResult(file, include, index)
        return super().check_file(file, separators=separators)

    def match_files(
        self,
        files: Iterable[TStrPath],
        separators: Collection[str] | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[TStrPath]:
        if not _is_iterable(files):
            raise TypeError(f"files:{files!r} is not an iterable.")
        matcher = self._matcher
        if matcher is None:
            yield from super().match_files(files, separators=separators, negate=negate)
            return

        seps = _resolve_seps(separators)
        neg = bool(negate)
        for orig_file in files:
            raw: str | bytes | bytearray = os.fspath(orig_file) if isinstance(orig_file, os.PathLike) else orig_file
            matched = matcher.match_file(raw, seps)
            if neg:
                matched = not matched
            if matched:
                yield orig_file

    def match_entries(
        self,
        entries: Iterable[TreeEntry],
        separators: Collection[str] | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[TreeEntry]:
        if not _is_iterable(entries):
            raise TypeError(f"entries:{entries!r} is not an iterable.")
        matcher = self._matcher
        if matcher is None:
            yield from super().match_entries(entries, separators=separators, negate=negate)
            return

        seps = _resolve_seps(separators)
        neg = bool(negate)
        for entry in entries:
            path = entry.path
            if entry.is_dir() and not path.endswith("/"):
                path = path + "/"
            matched = matcher.match_file(path, seps)
            if neg:
                matched = not matched
            if matched:
                yield entry
