"""Entry points the ``epy_suite_connect`` door publishes lazily.

The door re-exports ``__getattr__`` from here, so ``from
epy_reports.epy_suite_connect import Report`` works without importing the
report class (and the heavy modules behind it) when the door is imported.
"""

from __future__ import annotations

import importlib
from typing import Any

__all__ = ["__getattr__"]

_LAZY = {"Report": "epy_reports.report"}


def __getattr__(name: str) -> Any:  # noqa: ANN401 - a lazy door serves classes of every kind
    """Resolve a published entry point on first access.

    The result is typed ``Any`` so a caller's ``Report(...)`` and
    ``.to_pdf(...)`` are not refused as calls on ``object``.
    """
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module has no attribute {name!r}")
    return getattr(importlib.import_module(module), name)
