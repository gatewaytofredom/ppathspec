"""Pattern base classes."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any, AnyStr, TypeVar

RegexPatternSelf = TypeVar("RegexPatternSelf", bound="RegexPattern")


class Pattern:
    """Abstract base definition of a pattern."""

    __slots__ = ("include",)

    def __init__(self, include: bool | None) -> None:
        self.include = include

    def match(self, files: Iterable[str]) -> Iterator[str]:
        for file in files:
            if self.match_file(file) is not None:
                yield file

    def match_file(self, file: str) -> Any | None:
        raise NotImplementedError(
            f"{self.__class__.__module__}.{self.__class__.__qualname__} must override match_file()."
        )


@dataclass()
class RegexMatchResult:
    """Match result wrapping a regex match."""

    __slots__ = ("match",)
    match: re.Match[Any]


class RegexPattern(Pattern):
    """Pattern implementation backed by a regular expression."""

    __slots__ = ("pattern", "regex")

    def __init__(
        self,
        pattern: AnyStr | re.Pattern[Any] | None,
        include: bool | None = None,
        **kw: Any,
    ) -> None:
        regex: re.Pattern[Any] | None = None
        if isinstance(pattern, (str, bytes)):
            assert include is None, f"{include=!r} must be null when {pattern=!r} is a string."
            raw_regex, include = self.pattern_to_regex(pattern, **kw)
            if include is not None:
                assert raw_regex is not None, f"{raw_regex=!r} must be non-null when {include=!r} is not None."
                regex = re.compile(raw_regex)
        elif pattern is not None and hasattr(pattern, "match"):
            regex = pattern
        elif pattern is None:
            assert include is None, f"{include=!r} must be null when {pattern=!r} is null."
        else:
            raise TypeError(f"{pattern=!r} is not a string, re.Pattern, or None.")

        super().__init__(include)
        self.pattern: str | bytes | re.Pattern[Any] | None = pattern
        self.regex: re.Pattern[Any] | None = regex

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(pattern={self.pattern!r}, include={self.include!r})"

    def __str__(self) -> str:
        return str(self.pattern or "")

    def __copy__(self: RegexPatternSelf) -> RegexPatternSelf:
        other = self.__class__(self.regex, self.include)
        other.pattern = self.pattern
        return other

    def __eq__(self, other: object) -> bool:
        if isinstance(other, RegexPattern):
            return self.include == other.include and self.regex == other.regex
        return NotImplemented

    def match_file(self, file: AnyStr) -> RegexMatchResult | None:
        if self.regex is not None and (match := self.regex.search(file)) is not None:
            return RegexMatchResult(match)
        return None

    @classmethod
    def pattern_to_regex(cls, pattern: AnyStr) -> tuple[AnyStr | None, bool | None]:
        return (pattern, True)
