from __future__ import annotations

from typing import Any

from . import patterns
from .gitignore import GitIgnoreSpec
from .pathspec import PathSpec
from .pattern import Pattern, RegexPattern
from .util import RecursivePathError, iter_tree, lookup_pattern, match_files

__version__: str
__author__: str
__license__: str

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

def __getattr__(name: str) -> Any: ...
