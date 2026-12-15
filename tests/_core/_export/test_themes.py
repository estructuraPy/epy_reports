"""Tests for ``epy_reports._core._export._themes``."""

from __future__ import annotations

import pytest

from epy_reports._core._export import _themes as themes
from epy_reports.epy_suite_connect._adapters import docs_bridge


def test_first_id_is_a_registered_theme():
    """The start-up choice is a theme of the catalogue, not a literal."""
    assert themes.first_id() in themes.THEMES
    assert themes.first_id() == next(iter(themes.THEMES))


def test_first_id_of_an_empty_catalogue_raises(monkeypatch):
    """No identity published means no start-up choice: say so."""
    monkeypatch.setattr(themes, "THEMES", {})
    with pytest.raises(themes.ThemeNotFoundError, match="empty"):
        themes.first_id()


def test_get_known_theme():
    """Looking up a known id returns that theme."""
    theme_id = themes.first_id()
    assert themes.get(theme_id).id == theme_id


@pytest.mark.parametrize("missing", ["does-not-exist", "", None])
def test_get_unknown_raises_naming_the_id_and_the_catalogue(missing):
    """An unknown id raises a named error; it never picks another theme."""
    with pytest.raises(themes.ThemeNotFoundError) as caught:
        themes.get(missing)
    assert repr(missing) in str(caught.value)
    assert themes.first_id() in str(caught.value)


def test_the_error_is_a_key_error():
    """Callers that caught the dictionary's own error keep working."""
    assert issubclass(themes.ThemeNotFoundError, KeyError)


def test_reload_keeps_the_catalogue_in_place():
    """Reloading rescans the themes and mutates the same dict."""
    reloaded = themes.reload()
    assert themes.first_id() in reloaded
    assert reloaded is themes.THEMES  # mutated in place

def test_with_format_standard_page_is_the_theme_itself():
    """The standard page adds no composition."""
    theme = themes.get("corporate")
    assert themes.with_format(theme, docs_bridge.STANDARD_FORMAT) is theme


def test_with_format_appends_the_composition_in_the_identity_palette():
    """A composed format extends the identity's structure."""
    theme = themes.get("creative")
    out = themes.with_format(theme, "magazine")
    assert out.structure.startswith(theme.structure)
    assert "column-count" in out.structure
    assert out.id == theme.id
