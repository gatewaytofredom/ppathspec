"""Base gitignore pattern and GitIgnorePatternError."""

from __future__ import annotations

from typing import AnyStr

from ..._ppathspec import GitIgnoreMatcher, GitIgnorePatternError, validate_gitignore_pattern
from ...pattern import RegexMatchResult, RegexPattern

_BYTES_ENCODING = "latin1"


class _GitIgnoreBasePattern(RegexPattern):
    """Base implementation for compiled gitignore patterns."""

    __slots__ = ("_matcher",)

    def __init__(
        self,
        pattern: AnyStr | None,
        include: bool | None = None,
        *,
        errors: str | None = None,
    ) -> None:
        self._matcher: GitIgnoreMatcher | None = None
        if isinstance(pattern, (str, bytes)):
            pat_str = pattern if isinstance(pattern, str) else pattern.decode(_BYTES_ENCODING)
            inc = validate_gitignore_pattern(pat_str, errors)
            super().__init__(None, None)
            self.pattern = pattern
            self.include = inc
            if inc is not None:
                self._matcher = GitIgnoreMatcher([pat_str], errors)
        else:
            super().__init__(pattern, include)

    def match_file(self, file: AnyStr) -> RegexMatchResult | None:
        if self._matcher is not None:
            raw = file if isinstance(file, str) else file.decode(_BYTES_ENCODING)
            inc, _ = self._matcher.match_normalized(raw)
            if inc is not None:
                return RegexMatchResult(None)  # type: ignore[arg-type]
            return None
        return super().match_file(file)

    @staticmethod
    def escape(s: AnyStr) -> AnyStr:
        if isinstance(s, str):
            string = s
            is_bytes = False
        elif isinstance(s, bytes):
            string = s.decode(_BYTES_ENCODING)
            is_bytes = True
        else:
            raise TypeError(f"s:{s!r} is not a unicode or byte string.")

        out_string = "".join((f"\\{x}" if x in "\\[]!*#?" else x) for x in string)
        stripped = out_string.rstrip(" ")
        trailing = len(out_string) - len(stripped)
        if trailing:
            out_string = stripped + "\\ " * trailing

        if is_bytes:
            return out_string.encode(_BYTES_ENCODING)  # type: ignore[return-value]
        return out_string  # type: ignore[return-value]


__all__ = ["GitIgnorePatternError", "_GitIgnoreBasePattern"]
