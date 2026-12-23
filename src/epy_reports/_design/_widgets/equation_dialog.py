"""Modal dialog for inserting a display equation with a reference ID."""

from __future__ import annotations

from epy_export.epy_suite_connect import EquationDialog as _EquationDialog

from epy_reports._core import _translations as i18n
from epy_reports.epy_suite_connect._adapters.docs_bridge import (
    symbol_categories,
)

__all__ = ["EquationDialog"]


class EquationDialog(_EquationDialog):
    """Ask the user for LaTeX body and a short reference ID."""

    i18n = i18n
    symbol_categories = staticmethod(symbol_categories)
