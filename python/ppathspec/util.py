"""Utility functions and data structures for ppathspec."""

from __future__ import annotations

import os
import os.path
import pathlib
import posixpath
import stat
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Generic, TypeVar, Union, cast

from ._ppathspec import normalize_file_rs
from .pattern import Pattern

StrPath = Union[str, os.PathLike[str]]
TPattern = TypeVar("TPattern", bound=Pattern)
TPattern_co = TypeVar("TPattern_co", bound=Pattern, covariant=True)
TStrPath = TypeVar("TStrPath", bound=StrPath)

NORMALIZE_PATH_SEPS: list[str] = [sep for sep in (os.sep, os.altsep) if sep and sep != posixpath.sep]

_registered_patterns: dict[str, Callable[[Any], Pattern]] = {}


def _is_iterable(value: Any) -> bool:
    return isinstance(value, Iterable) and not isinstance(value, (str, bytes))


def register_pattern(
    name: str,
    pattern_factory: Callable[[Any], Pattern],
    override: bool | None = None,
) -> None:
    if not isinstance(name, str):
        raise TypeError(f"name:{name!r} is not a string.")
    if not callable(pattern_factory):
        raise TypeError(f"pattern_factory:{pattern_factory!r} is not callable.")
    if name in _registered_patterns and not override:
        raise ValueError(f"Pattern factory {name!r} is already registered.")
    _registered_patterns[name] = pattern_factory


def lookup_pattern(name: str) -> Callable[[Any], Pattern]:
    return _registered_patterns[name]


def normalize_file(
    file: StrPath | bytes | bytearray,
    separators: Collection[str] | None = None,
) -> str:
    if separators is None:
        seps: list[str] | None = NORMALIZE_PATH_SEPS if NORMALIZE_PATH_SEPS else None
    else:
        seps = list(separators)
    raw: str | bytes | bytearray = os.fspath(file) if isinstance(file, os.PathLike) else file
    return normalize_file_rs(raw, seps)


def normalize_files(
    files: Iterable[StrPath],
    separators: Collection[str] | None = None,
) -> dict[str, list[StrPath]]:
    result: dict[str, list[StrPath]] = {}
    for path in files:
        norm = normalize_file(path, separators=separators)
        result.setdefault(norm, []).append(path)
    return result


def append_dir_sep(path: pathlib.Path) -> str:
    str_path = str(path)
    if path.is_dir():
        str_path += os.sep
    return str_path


def check_match_file(
    patterns: Iterable[tuple[int, Pattern]],
    file: str,
    is_reversed: bool | None = None,
) -> tuple[bool | None, int | None]:
    if is_reversed:
        for index, pattern in patterns:
            if pattern.include is not None and pattern.match_file(file) is not None:
                return pattern.include, index
        return None, None
    out_include: bool | None = None
    out_index: int | None = None
    for index, pattern in patterns:
        if pattern.include is not None and pattern.match_file(file) is not None:
            out_include = pattern.include
            out_index = index
    return out_include, out_index


def match_file(patterns: Iterable[Pattern], file: str) -> bool:
    matched = False
    for pattern in patterns:
        if pattern.include is not None and pattern.match_file(file) is not None:
            matched = pattern.include
    return matched


def match_files(patterns: Iterable[Pattern], files: Iterable[str]) -> set[str]:
    use_patterns = [pat for pat in patterns if pat.include is not None]
    return {file for file in files if match_file(use_patterns, file)}


@dataclass()
class MatchDetail:
    __slots__ = ("patterns",)
    patterns: Sequence[Pattern]


def detailed_match_files(
    patterns: Iterable[Pattern],
    files: Iterable[str],
    all_matches: bool | None = None,
) -> dict[str, MatchDetail]:
    all_files = files if isinstance(files, Collection) else list(files)
    return_files: dict[str, MatchDetail] = {}
    for pattern in patterns:
        if pattern.include is not None:
            result_files = pattern.match(all_files)
            if pattern.include:
                for result_file in result_files:
                    if result_file in return_files:
                        if all_matches:
                            list(return_files[result_file].patterns).append(pattern)
                        else:
                            return_files[result_file] = MatchDetail([pattern])
                    else:
                        return_files[result_file] = MatchDetail([pattern])
            else:
                for file in result_files:
                    return_files.pop(file, None)
    return return_files


class RecursivePathError(Exception):
    def __init__(self, real_path: str, first_path: str, second_path: str) -> None:
        super().__init__(real_path, first_path, second_path)

    @property
    def first_path(self) -> str:
        return cast(str, self.args[1])

    @property
    def message(self) -> str:
        return f"Real path {self.real_path!r} was encountered at {self.first_path!r} and then {self.second_path!r}."

    @property
    def real_path(self) -> str:
        return cast(str, self.args[0])

    @property
    def second_path(self) -> str:
        return cast(str, self.args[2])


@dataclass(frozen=True)
class CheckResult(Generic[TStrPath]):
    __slots__ = ("file", "include", "index")
    file: TStrPath
    include: bool | None
    index: int | None


class TreeEntry:
    __slots__ = ("_lstat", "name", "path", "_stat")

    def __init__(
        self,
        name: str,
        path: str,
        lstat: os.stat_result,
        stat: os.stat_result,
    ) -> None:
        self._lstat = lstat
        self.name = name
        self.path = path
        self._stat = stat

    def is_dir(self, follow_links: bool | None = None) -> bool:
        if follow_links is None:
            follow_links = True
        node_stat = self._stat if follow_links else self._lstat
        return stat.S_ISDIR(node_stat.st_mode)

    def is_file(self, follow_links: bool | None = None) -> bool:
        if follow_links is None:
            follow_links = True
        node_stat = self._stat if follow_links else self._lstat
        return stat.S_ISREG(node_stat.st_mode)

    def is_symlink(self) -> bool:
        return stat.S_ISLNK(self._lstat.st_mode)

    def stat(self, follow_links: bool | None = None) -> os.stat_result:
        if follow_links is None:
            follow_links = True
        return self._stat if follow_links else self._lstat


def _iter_tree_entries_next(
    root_full: str,
    dir_rel: str,
    memo: dict[str, str],
    on_error: Callable[[OSError], None] | None,
    follow_links: bool,
) -> Iterator[TreeEntry]:
    dir_full = os.path.join(root_full, dir_rel)
    try:
        with os.scandir(dir_full) as scan_iter:
            entries = list(scan_iter)
    except OSError as e:
        if on_error is not None:
            on_error(e)
        return

    for entry in entries:
        node_rel = os.path.join(dir_rel, entry.name) if dir_rel else entry.name
        try:
            lstat_res = entry.stat(follow_symlinks=False)
            is_link = stat.S_ISLNK(lstat_res.st_mode)
            stat_res = entry.stat(follow_symlinks=True) if is_link and follow_links else lstat_res
        except OSError as e:
            if on_error is not None:
                on_error(e)
            continue

        yield TreeEntry(entry.name, node_rel, lstat_res, stat_res)

        if stat.S_ISDIR(stat_res.st_mode):
            try:
                real_path = os.path.realpath(entry.path)
            except OSError as e:
                if on_error is not None:
                    on_error(e)
                continue
            if real_path in memo:
                raise RecursivePathError(real_path, memo[real_path], node_rel)
            memo[real_path] = node_rel
            yield from _iter_tree_entries_next(root_full, node_rel, memo, on_error, follow_links)


def iter_tree_entries(
    root: StrPath,
    on_error: Callable[[OSError], None] | None = None,
    follow_links: bool | None = None,
) -> Iterator[TreeEntry]:
    if follow_links is None:
        follow_links = True
    root_full = os.path.abspath(os.fspath(root))
    memo = {os.path.realpath(root_full): "."}
    yield from _iter_tree_entries_next(root_full, "", memo, on_error, follow_links)


def iter_tree_files(
    root: StrPath,
    on_error: Callable[[OSError], None] | None = None,
    follow_links: bool | None = None,
) -> Iterator[str]:
    for entry in iter_tree_entries(root, on_error=on_error, follow_links=follow_links):
        if entry.is_file(follow_links):
            yield entry.path


def iter_tree(
    root: StrPath,
    on_error: Callable[[OSError], None] | None = None,
    follow_links: bool | None = None,
) -> Iterator[str]:
    return iter_tree_files(root, on_error=on_error, follow_links=follow_links)
