"""Tests for ``epy_reports._core._export._themes``."""

from __future__ import annotations

from epy_reports._core._export import _themes as themes


def test_default_theme_is_registered():
    """The default theme id exists in the catalogue."""
    assert themes.DEFAULT_THEME_ID in themes.THEMES


def test_get_known_theme():
    """Looking up a known id returns that theme."""
    theme = themes.get(themes.DEFAULT_THEME_ID)
    assert theme.id == themes.DEFAULT_THEME_ID


def test_get_unknown_falls_back_to_default():
    """An unknown id falls back to the default theme."""
    theme = themes.get("does-not-exist")
    assert theme.id == themes.DEFAULT_THEME_ID


def test_get_none_falls_back_to_default():
    """``None`` falls back to the default theme."""
    assert themes.get(None).id == themes.DEFAULT_THEME_ID


def test_get_falls_back_to_any_registered_theme_when_default_missing(
    monkeypatch,
):
    """No requested id and no default present still returns a real theme.

    Exercises the third fallback rung: the catalogue has entries, but
    neither the requested id nor ``DEFAULT_THEME_ID`` is one of them.
    """
    survivor = themes.THEMES[themes.DEFAULT_THEME_ID]
    monkeypatch.setattr(themes, "THEMES", {"survivor": survivor})
    assert themes.get("does-not-exist") is survivor


def test_get_returns_hardcoded_fallback_when_catalogue_is_empty(monkeypatch):
    """An empty catalogue still returns a usable (colourless) Theme.

    This is the last-resort branch so the GUI can boot even if every
    layout file under ``_config/_assets/themes`` is missing or corrupt.
    """
    monkeypatch.setattr(themes, "THEMES", {})
    theme = themes.get("anything")
    assert theme.id == "fallback"
    assert theme.display_name == "Fallback"
    assert theme.qt_palette == {}
    assert theme.css_vars == {}


def test_reload_keeps_default_present():
    """Reloading rescans and preserves the default theme."""
    reloaded = themes.reload()
    assert themes.DEFAULT_THEME_ID in reloaded
    assert reloaded is themes.THEMES  # mutated in place


def test_with_format_standard_page_is_the_theme_itself():
    """The standard page adds no composition."""
    theme = themes.get("corporate")
    assert themes.with_format(theme, "standard") is theme


def test_with_format_appends_the_composition_in_the_identity_palette():
    """A composed format extends the identity's structure."""
    theme = themes.get("creative")
    out = themes.with_format(theme, "magazine")
    assert out.structure.startswith(theme.structure)
    assert "column-count" in out.structure
    assert out.id == theme.id
