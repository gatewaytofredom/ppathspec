"""Deprecated gitwildmatch pattern alias."""

from __future__ import annotations

import warnings
from typing import Any

from .. import util
from .gitignore import GitIgnorePatternError as GitWildMatchPatternError
from .gitignore.spec import GitIgnoreSpecPattern


class GitWildMatchPattern(GitIgnoreSpecPattern):
    """Deprecated alias for GitIgnoreSpecPattern."""

    def __init__(self, *args: Any, **kw: Any) -> None:
        warnings.warn(
            "GitWildMatchPattern ('gitwildmatch') is deprecated. Use 'gitignore' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        super().__init__(*args, **kw)


util.register_pattern("gitwildmatch", GitWildMatchPattern)

__all__ = ["GitWildMatchPattern", "GitWildMatchPatternError"]
