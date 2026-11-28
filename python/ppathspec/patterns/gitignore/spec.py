"""GitIgnoreSpecPattern implementation."""

from __future__ import annotations

from ...util import register_pattern
from .base import _GitIgnoreBasePattern


class GitIgnoreSpecPattern(_GitIgnoreBasePattern):
    """Compiled gitignore pattern."""

    __slots__ = ()


register_pattern("gitignore", GitIgnoreSpecPattern)
