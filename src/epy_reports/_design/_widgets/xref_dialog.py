"""Cross-reference picker used by the editor's ``Insert @ref`` action."""

from __future__ import annotations

from epy_export.epy_suite_connect import CrossRefDialog as _CrossRefDialog
from epy_export.epy_suite_connect import kind_plural

from epy_reports._core import _translations as i18n

__all__ = ["CrossRefDialog", "kind_plural"]


class CrossRefDialog(_CrossRefDialog):
    """List Quarto labels and return the one selected by the user."""

    i18n = i18n
