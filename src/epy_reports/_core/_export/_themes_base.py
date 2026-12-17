"""Theme dataclass shared between the theme catalogue and its loader."""

from __future__ import annotations

from dataclasses import dataclass

from epy_export.epy_suite_connect import css_root_block


@dataclass(frozen=True)
class Theme:
    """A named visual theme covering both the Qt chrome and the HTML.

    Attributes:
        id: Stable identifier persisted in ``QSettings``.
        display_name: Label shown in the Theme menu.
        qt_palette: ``QPalette.ColorRole`` name → hex color.
        css_vars: ``--name`` (without dashes) → CSS value.
        structure: Identity structure as CSS rules (font faces, heading
            treatment, table style, callout style, page format).
    """

    id: str
    display_name: str
    qt_palette: dict[str, str]
    css_vars: dict[str, str]
    structure: str = ""

    def to_css(self) -> str:
        """Serialise ``css_vars`` as a ``:root { … }`` block."""
        return css_root_block(self.css_vars)
