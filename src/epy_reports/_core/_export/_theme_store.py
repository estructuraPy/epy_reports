"""Where epy_reports keeps its themes, as the shared theme menu asks it.

``epy_export``'s ``ThemeController`` and ``ThemeEditorDialog`` read and
write themes only through a ``ThemeStore``. This one offers the identities
ePy Docs publishes and the custom themes saved in this application's own
folder (:func:`epy_reports._core._export._epyson.user_themes_dir`), so the
shared menu and editor replace the editor this library used to carry. It
imports no Qt.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from epy_export.epy_suite_connect import UserTheme, theme_palette

from epy_reports._core._export import _themes as themes


class ReportsThemeStore:
    """The ``ThemeStore`` of this application.

    It also owns the defaults beyond the theme (the door's
    ``DefaultsOwner``): the page format in force is remembered together
    with the theme by the one "set as default" entry of the theme menu.
    """

    def __init__(self, page_format: Callable[[], str]) -> None:
        """Hold the way to ask which page format is in force.

        Args:
            page_format: Returns the id of the page format in force.
        """
        self._page_format = page_format

    def extra_defaults(self) -> dict[str, str]:
        """Return the settings key of the default page format and its value."""
        return {"page_format_default": self._page_format()}

    def ids(self) -> list[str]:
        """Return the identities, then the custom themes."""
        return list(themes.THEMES)

    def fallback_id(self) -> str:
        """Return the first identity ePy Docs publishes."""
        return themes.first_id()

    def display_name(self, theme_id: str) -> str:
        """Return the visible name of ``theme_id``."""
        return themes.get(theme_id).display_name

    def palette(self, theme_id: str) -> dict[str, str]:
        """Return the eight colours of ``theme_id``."""
        stored = self.stored(theme_id)
        if stored is not None:
            return dict(stored.palette)
        return dict(theme_palette(theme_id))

    def document_layout(self, theme_id: str) -> str:
        """Return the identity ``theme_id`` carries.

        An identity carries itself; a custom theme the one it was saved on.
        """
        stored = self.stored(theme_id)
        return theme_id if stored is None else stored.document_layout

    def is_custom(self, theme_id: str) -> bool:
        """Return whether ``theme_id`` is a custom theme."""
        return theme_id in themes.user_theme_ids()

    def custom_ids(self) -> list[str]:
        """Return the custom theme ids, sorted."""
        return sorted(themes.user_theme_ids())

    def stored(self, theme_id: str) -> UserTheme | None:
        """Return the stored custom theme, or ``None`` for an identity."""
        return themes.read_user_themes().get(theme_id)

    def save(
        self,
        name: str,
        colors: dict[str, str],
        *,
        theme_id: str | None,
        document_layout: str,
        typography: dict[str, Any] | None,
        callouts: dict[str, dict[str, str]] | None,
    ) -> str:
        """Persist one custom theme, reload the catalogue, return its id."""
        saved = themes.save_user_theme(
            name,
            colors,
            theme_id=theme_id,
            document_layout=document_layout,
            typography=typography,
            callouts=callouts,
        )
        themes.reload()
        return saved

    def delete(self, theme_id: str) -> None:
        """Delete one custom theme and reload the catalogue."""
        themes.delete_user_theme(theme_id)
        themes.reload()
