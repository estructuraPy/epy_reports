"""Theme catalogue assembled from the epy_docs layouts (``.epyson``).

Every theme — for both the Qt chrome and the rendered preview — is
derived from an identity read from its owner (``epy_docs``) so that
``epy_reports`` offers exactly the identities the document pipeline does.

Public API:

* :data:`THEMES` — ``dict[id, Theme]`` keyed by ``layout_name``.
* :data:`DEFAULT_THEME_ID` — fallback theme used on first launch.
* :func:`get` — look up a theme by id with a safe fallback.
* :func:`apply_palette` — repaint the Qt application using a theme.
* :func:`qss_for` — build a Qt stylesheet for a theme so widgets
  beyond what ``QPalette`` reaches still follow the visual identity.
"""

from __future__ import annotations

import dataclasses

from epy_reports._core._export._epyson import (
    apply_palette,
    build_epyson,
    delete_user_theme,
    identity_colors,
    load_all_themes,
    qss_for,
    save_user_theme,
    user_theme_ids,
    user_themes_dir,
)
from epy_reports._core._export._identity import format_css
from epy_reports._core._export._themes_base import Theme
from epy_reports.epy_suite_connect._adapters import docs_bridge

DEFAULT_THEME_ID = "corporate"

THEMES: dict[str, Theme] = load_all_themes()


def reload() -> dict[str, Theme]:
    """Re-scan bundled + user themes and refresh :data:`THEMES` in place.

    Mutates the existing ``THEMES`` dict (rather than rebinding it) so any
    module that imported it keeps a live reference. Returns it.
    """
    THEMES.clear()
    THEMES.update(load_all_themes())
    return THEMES


def get(theme_id: str | None) -> Theme:
    """Return the theme for ``theme_id`` with a safe fallback.

    The fallback order is: requested id → :data:`DEFAULT_THEME_ID` →
    any registered theme. The function never raises so the GUI can
    boot even if every layout file is corrupt.
    """
    if theme_id and theme_id in THEMES:
        return THEMES[theme_id]
    if DEFAULT_THEME_ID in THEMES:
        return THEMES[DEFAULT_THEME_ID]
    if THEMES:
        return next(iter(THEMES.values()))
    # Last resort: an empty theme. Lets the app boot without colours.
    return Theme(
        id="fallback",
        display_name="Fallback",
        qt_palette={},
        css_vars={},
    )


def with_format(theme: Theme, format_id: str) -> Theme:
    """Return ``theme`` laid out in the page format ``format_id``.

    The standard page adds nothing. A composed format (``magazine``,
    ``comic``, ``letter``, ``memo``, ``quotation``) is read from its
    owner and its composition is appended to the identity's structure,
    in the identity's own palette.

    Raises:
        KeyError: When ``theme`` is a user theme, which has no identity
            palette to compose a page format in.
    """
    if format_id == docs_bridge.STANDARD_FORMAT:
        return theme
    layout = docs_bridge.load_identity(theme.id).layout
    profile = docs_bridge.load_page_format(format_id)
    css = format_css(profile, identity_colors(layout))
    return dataclasses.replace(theme, structure=theme.structure + css)


__all__ = [
    "DEFAULT_THEME_ID",
    "THEMES",
    "Theme",
    "apply_palette",
    "build_epyson",
    "delete_user_theme",
    "get",
    "with_format",
    "qss_for",
    "reload",
    "save_user_theme",
    "user_theme_ids",
    "user_themes_dir",
]
