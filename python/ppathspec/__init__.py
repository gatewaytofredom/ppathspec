"""Fast gitignore-style file path pattern matching for Python."""

from __future__ import annotations

import warnings
from typing import Any

from . import patterns
from .gitignore import GitIgnoreSpec
from .pathspec import PathSpec
from .pattern import Pattern, RegexPattern
from .util import RecursivePathError, iter_tree, lookup_pattern, match_files

__version__ = "0.1.0"
__author__ = "gateway12"
__license__ = "MIT"

__all__ = [
    "GitIgnoreSpec",
    "PathSpec",
    "Pattern",
    "RecursivePathError",
    "RegexPattern",
    "__author__",
    "__license__",
    "__version__",
    "iter_tree",
    "lookup_pattern",
    "match_files",
    "patterns",
]


def __getattr__(name: str) -> Any:
    if name == "RecursionError":
        warnings.warn(
            "ppathspec.util.RecursionError is deprecated, use RecursivePathError instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return RecursivePathError
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
