"""Theme catalogue assembled from the epy_docs layouts (``.epyson``).

Every theme — for both the Qt chrome and the rendered preview — is
derived from an identity read from its owner (``epy_docs``) so that
``epy_reports`` offers exactly the identities the document pipeline does.

Public API:

* :data:`THEMES` — ``dict[id, Theme]`` keyed by ``layout_name``.
* :func:`first_id` — the first identity ePy Docs publishes, where a first
  launch starts when nothing is stored.
* :func:`get` — look up a theme by id; an unknown id raises.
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


class ThemeNotFoundError(KeyError):
    """Raised when a theme id names nothing in the catalogue."""


THEMES: dict[str, Theme] = load_all_themes()


def reload() -> dict[str, Theme]:
    """Re-scan bundled + user themes and refresh :data:`THEMES` in place.

    Mutates the existing ``THEMES`` dict (rather than rebinding it) so any
    module that imported it keeps a live reference. Returns it.
    """
    THEMES.clear()
    THEMES.update(load_all_themes())
    return THEMES


def first_id() -> str:
    """Return the first theme id of the catalogue (ePy Docs order).

    Raises:
        ThemeNotFoundError: When the catalogue is empty.
    """
    for theme_id in THEMES:
        return theme_id
    raise ThemeNotFoundError("the theme catalogue is empty")


def get(theme_id: str) -> Theme:
    """Return the theme registered under ``theme_id``.

    Raises:
        ThemeNotFoundError: Naming the id and the ids that exist.
    """
    if theme_id not in THEMES:
        raise ThemeNotFoundError(
            f"unknown theme {theme_id!r}; the catalogue has {list(THEMES)}"
        )
    return THEMES[theme_id]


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
    "THEMES",
    "Theme",
    "ThemeNotFoundError",
    "apply_palette",
    "build_epyson",
    "delete_user_theme",
    "first_id",
    "get",
    "with_format",
    "qss_for",
    "reload",
    "save_user_theme",
    "user_theme_ids",
    "user_themes_dir",
]
