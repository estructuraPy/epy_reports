"""Build :class:`Theme` objects from the identities ``epy_docs`` owns.

The identities (palette, fonts, type scale, heading, table and callout
structure) are read through
:mod:`epy_reports.epy_suite_connect._adapters.docs_bridge`; no copy of a
layout lives in this library. Each identity becomes one ``Theme`` so the
GUI offers the *same* identities the document pipeline uses. Themes the
user saves from the theme editor live in a writable folder and are built
from their own, smaller payload.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from epy_export.epy_suite_connect import (
    CSS_WEIGHTS,
    UserTheme,
    UserThemeCatalogue,
    chrome_blend,
    identity_colours,
    identity_css,
    identity_theme_vars,
    merge_user_themes,
    themed_qss,
    user_theme_vars,
)

from epy_reports._core._exporters._themes_base import Theme
from epy_reports.epy_suite_connect._adapters import docs_bridge

if TYPE_CHECKING:
    # Import-time only: keeps this module Qt-free at runtime (Regla —
    # headless render_markdown must never pull PySide6) while still typing
    # apply_palette()'s parameter for static checkers.
    from PySide6.QtWidgets import QApplication


# ---------------------------------------------------------------- utils

# Heading-ramp blend weights for h1..h6, applied by :func:`_heading_ramp`.
_HEADING_RAMP_STEPS: tuple[float, ...] = (0.0, 0.12, 0.24, 0.34, 0.44, 0.5)


def _heading_ramp(header_color: str, muted_color: str) -> dict[str, str]:
    """Return graduated ``h1-color``..``h6-color`` CSS variables.

    Each level mixes ``header_color`` further toward ``muted_color`` (via
    `chrome_blend`), so the heading hierarchy reads as one coordinated ramp
    — h1 the boldest, h6 the quietest — instead of six flat, identically
    colored levels. Any theme can still override individual ``h*-color``
    entries by placing them directly in its computed ``css_vars``.
    """
    return {
        f"h{i + 1}-color": chrome_blend(header_color, muted_color, t)
        for i, t in enumerate(_HEADING_RAMP_STEPS)
    }


# ---------------------------------------------------------------- load


def _identity_heading_vars(
    css_vars: dict[str, str], layout: Any
) -> dict[str, str]:
    """Add the heading colours and the h5/h6 levels an identity declares."""
    c = identity_colours(layout)
    heads = layout["headings"]
    css_vars["caption-color"] = c["ink_muted"]
    for level in ("h1", "h2", "h3", "h4"):
        css_vars[f"{level}-color"] = c[heads[level]["color"]]
    for level in ("h5", "h6"):
        css_vars[f"{level}-size"] = css_vars["h4-size"]
        css_vars[f"{level}-weight"] = css_vars["h4-weight"]
        css_vars[f"{level}-color"] = css_vars["h4-color"]
    return css_vars


def theme_from_identity(identity: docs_bridge.LayoutIdentity) -> Theme:
    """Build a :class:`Theme` from one identity read from its owner."""
    built = identity_theme_vars(identity.layout, identity.fonts, CSS_WEIGHTS)
    return Theme(
        id=identity.layout_id,
        display_name=identity.layout_id.replace("-", " ").title(),
        qt_palette=built.qt_palette,
        css_vars=_identity_heading_vars(built.css_vars, identity.layout),
        structure=identity_css(identity.layout_id),
    )


def _user_heading_vars(
    css_vars: dict[str, str], palette: dict[str, str], heading: str
) -> dict[str, str]:
    """Add the caption colour, the stripe blend and the heading ramp."""
    muted = palette["muted"]
    css_vars["caption-color"] = muted
    css_vars["bg-stripe"] = chrome_blend(
        palette["surface"], palette["surface_alt"], 0.5
    )
    css_vars.update(_heading_ramp(heading, muted))
    return css_vars


def theme_from_user(user: UserTheme, identity: Theme) -> Theme:
    """Build a :class:`Theme` from a stored user theme.

    A user theme is the identity it carries plus its own colours and,
    when it stores them, its own fonts, type scale and callouts. Whatever
    it does not store stays the identity's.

    Args:
        user: The stored theme, as the export door reads it.
        identity: The :class:`Theme` of the identity ``user`` carries.

    Returns:
        The theme, with the user's id and display name.
    """
    built = user_theme_vars(
        user.palette, user.typography, user.callouts, identity.css_vars
    )
    return Theme(
        id=user.id,
        display_name=user.name,
        qt_palette=built.qt_palette,
        css_vars=_user_heading_vars(
            built.css_vars, user.palette, built.css_vars["heading-color"]
        ),
    )


# ----------------------------------------------- user (custom) themes

_CATALOGUE = UserThemeCatalogue(
    app_name="epy_reports", layouts=docs_bridge.list_layouts
)


def user_themes_dir() -> Path:
    """Return the writable directory holding user-generated themes.

    Lives under ``QStandardPaths.AppConfigLocation`` so custom themes
    persist across sessions and are writable even from the frozen build
    (the bundled ``_config/_layouts`` are read-only). ``load_all_themes``
    calls this at MODULE IMPORT time (``themes.py``'s ``THEMES =
    load_all_themes()``), so it must survive a broken or absent Qt runtime:
    the shared catalogue falls back to the operating system's own
    configuration folder when PySide6 cannot be imported (headless
    ``render_markdown``).
    """
    return _CATALOGUE.directory()


def read_user_themes() -> dict[str, UserTheme]:
    """Return every readable stored user theme, by id."""
    return _CATALOGUE.read_all(user_themes_dir())


def user_theme_ids() -> set[str]:
    """Return the ids of themes that live in the user directory."""
    return set(read_user_themes())


def save_user_theme(
    name: str,
    colors: dict[str, str],
    *,
    theme_id: str | None,
    document_layout: str,
    typography: dict[str, Any] | None,
    callouts: dict[str, dict[str, str]] | None,
) -> str:
    """Persist one user theme and return its id.

    Raises:
        ThemeError: Naming what is wrong, when the name is empty, the id is
            an identity of ePy Docs, or the door refuses a value.
        OSError: When the folder cannot be written.
    """
    return _CATALOGUE.save(
        user_themes_dir(),
        name,
        colors,
        theme_id=theme_id,
        document_layout=document_layout,
        typography=typography,
        callouts=callouts,
    )


def delete_user_theme(theme_id: str) -> None:
    """Delete a user theme by id (no-op if it does not exist)."""
    _CATALOGUE.delete(user_themes_dir(), theme_id)


# ------------------------------------------------------- catalogue


def load_all_themes() -> dict[str, Theme]:
    """Return every theme, keyed by id (the identities + user themes)."""
    identities = {
        layout_id: theme_from_identity(docs_bridge.load_identity(layout_id))
        for layout_id in docs_bridge.list_layouts()
    }
    return merge_user_themes(identities, read_user_themes(), theme_from_user)


# ----------------------------------------------------- application


def apply_palette(app: QApplication, theme: Theme) -> None:
    """Apply ``theme.qt_palette`` to the running Qt application."""
    from epy_export.epy_suite_connect import (  # noqa: PLC0415 - deferred: keeps this module Qt-free for headless render_markdown
        apply_qt_palette,
    )

    apply_qt_palette(app, theme.qt_palette)


def qss_for(theme: Theme) -> str:
    """Build a Qt stylesheet that covers widgets beyond ``QPalette``.

    Derives subtle tonal variants from the theme palette so each zone
    (toolbar, statusbar, menus, tabs, scrollbars) has a visibly distinct
    but harmonious tone.

    Raises:
        ThemeDeclarationError: Naming the theme and the palette role or
            variable, when the theme leaves one out.
    """
    return themed_qss(theme.id, theme.qt_palette, theme.css_vars)
