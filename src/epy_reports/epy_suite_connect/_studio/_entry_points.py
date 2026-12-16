"""Entry points the ``epy_suite_connect`` door publishes lazily.

The door re-exports ``__getattr__`` from here, so ``from
epy_reports.epy_suite_connect import Report`` works without importing the
report class (and the heavy modules behind it) when the door is imported.
"""

from __future__ import annotations

import importlib

__all__ = ["__getattr__"]

_LAZY = {"Report": "epy_reports.report"}


def __getattr__(name: str) -> object:
    """Resolve a published entry point on first access."""
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module has no attribute {name!r}")
    return getattr(importlib.import_module(module), name)
