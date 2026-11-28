"""PathSpec interface."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from itertools import zip_longest
from typing import Any, Generic, TypeVar

from . import util
from .pattern import Pattern
from .util import CheckResult, StrPath, TPattern, TPattern_co, TreeEntry, TStrPath, _is_iterable, normalize_file

Self = TypeVar("Self", bound="PathSpec[Any]")


class PathSpec(Generic[TPattern_co]):
    """Wrapper around a sequence of compiled patterns."""

    def __init__(
        self,
        patterns: Sequence[TPattern_co] | Iterable[TPattern_co],
        *,
        backend: str | None = None,
    ) -> None:
        if isinstance(patterns, Sequence):
            use_patterns: Sequence[TPattern_co] = patterns
        else:
            use_patterns = list(patterns)

        self._backend_name = backend or "best"
        self.patterns: Sequence[TPattern_co] = use_patterns
        self._reversed_patterns: list[tuple[int, Pattern]] = [
            (i, p) for i, p in reversed(list(enumerate(use_patterns))) if p.include is not None
        ]

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(patterns={self.patterns!r}, backend={self._backend_name!r})"

    def __add__(self: Self, other: PathSpec[Any]) -> Self:
        if isinstance(other, PathSpec):
            return self.__class__([*self.patterns, *other.patterns], backend=self._backend_name)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PathSpec):
            return all(a == b for a, b in zip_longest(self.patterns, other.patterns))
        return NotImplemented

    def __iadd__(self: Self, other: PathSpec[Any]) -> Self:
        if isinstance(other, PathSpec):
            patterns = [*self.patterns, *other.patterns]
            self.patterns = patterns
            self._reversed_patterns = [(i, p) for i, p in reversed(list(enumerate(patterns))) if p.include is not None]
            return self
        return NotImplemented

    def __len__(self) -> int:
        return len(self.patterns)

    def _match_norm(self, norm_file: str) -> tuple[bool | None, int | None]:
        return util.check_match_file(self._reversed_patterns, norm_file, is_reversed=True)

    def check_file(
        self,
        file: TStrPath,
        separators: Collection[str] | None = None,
    ) -> CheckResult[TStrPath]:
        norm_file = normalize_file(file, separators)
        include, index = self._match_norm(norm_file)
        return CheckResult(file, include, index)

    def check_files(
        self,
        files: Iterable[TStrPath],
        separators: Collection[str] | None = None,
    ) -> Iterator[CheckResult[TStrPath]]:
        if not _is_iterable(files):
            raise TypeError(f"files:{files!r} is not an iterable.")
        for orig_file in files:
            norm_file = normalize_file(orig_file, separators)
            include, index = self._match_norm(norm_file)
            yield CheckResult(orig_file, include, index)

    def check_tree_files(
        self,
        root: StrPath,
        on_error: Callable[[OSError], None] | None = None,
        follow_links: bool | None = None,
    ) -> Iterator[CheckResult[str]]:
        yield from self.check_files(util.iter_tree_files(root, on_error=on_error, follow_links=follow_links))

    @classmethod
    def from_lines(
        cls: type[Self],
        pattern_factory: str | type[TPattern] | Callable[[Any], TPattern],
        lines: Iterable[Any],
        *,
        backend: str | None = None,
    ) -> Self:
        if isinstance(pattern_factory, str):
            use_factory = util.lookup_pattern(pattern_factory)
        elif callable(pattern_factory):
            use_factory = pattern_factory
        else:
            raise TypeError(f"pattern_factory:{pattern_factory!r} is not callable.")

        if not _is_iterable(lines):
            raise TypeError(f"lines:{lines!r} is not an iterable.")

        patterns = [use_factory(line) for line in lines if line]
        return cls(patterns, backend=backend)

    def match_entries(
        self,
        entries: Iterable[TreeEntry],
        separators: Collection[str] | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[TreeEntry]:
        if not _is_iterable(entries):
            raise TypeError(f"entries:{entries!r} is not an iterable.")
        for entry in entries:
            norm_file = normalize_file(entry.path, separators)
            if entry.is_dir() and not norm_file.endswith("/"):
                norm_file += "/"
            include, _ = self._match_norm(norm_file)
            matched = bool(include)
            if negate:
                matched = not matched
            if matched:
                yield entry

    def match_file(
        self,
        file: StrPath,
        separators: Collection[str] | None = None,
    ) -> bool:
        norm_file = normalize_file(file, separators)
        include, _ = self._match_norm(norm_file)
        return bool(include)

    def match_files(
        self,
        files: Iterable[TStrPath],
        separators: Collection[str] | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[TStrPath]:
        if not _is_iterable(files):
            raise TypeError(f"files:{files!r} is not an iterable.")
        for orig_file in files:
            norm_file = normalize_file(orig_file, separators)
            include, _ = self._match_norm(norm_file)
            matched = bool(include)
            if negate:
                matched = not matched
            if matched:
                yield orig_file

    def match_tree_entries(
        self,
        root: StrPath,
        on_error: Callable[[OSError], None] | None = None,
        follow_links: bool | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[TreeEntry]:
        entries = util.iter_tree_entries(root, on_error=on_error, follow_links=follow_links)
        yield from self.match_entries(entries, negate=negate)

    def match_tree(
        self,
        root: StrPath,
        on_error: Callable[[OSError], None] | None = None,
        follow_links: bool | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[str]:
        return self.match_tree_files(root, on_error=on_error, follow_links=follow_links, negate=negate)

    def match_tree_files(
        self,
        root: StrPath,
        on_error: Callable[[OSError], None] | None = None,
        follow_links: bool | None = None,
        *,
        negate: bool | None = None,
    ) -> Iterator[str]:
        files = util.iter_tree_files(root, on_error=on_error, follow_links=follow_links)
        yield from self.match_files(files, negate=negate)
