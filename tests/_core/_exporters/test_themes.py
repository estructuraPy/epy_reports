"""Tests for ``epy_reports._core._exporters._themes``."""

from __future__ import annotations

import dataclasses

import pytest
from epy_export.epy_suite_connect import (
    AppearanceError,
    format_ids,
    identity_css,
    identity_ids,
)

from epy_reports._core._exporters import _themes as themes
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


@pytest.mark.parametrize("identity", identity_ids())
def test_every_identity_theme_carries_the_door_stylesheet(identity):
    """An identity's structure is what ``epy_export`` composes for it."""
    assert themes.get(identity).structure == identity_css(identity)


@pytest.mark.parametrize("format_id", [
    f for f in format_ids() if f != docs_bridge.STANDARD_FORMAT
])
def test_with_format_is_the_door_composition_of_identity_and_format(format_id):
    """A composed format replaces the structure with the door's sheet."""
    theme = themes.get("creative")
    out = themes.with_format(theme, format_id)
    assert out.structure == identity_css("creative", format_id)
    assert out.structure != theme.structure
    assert "@page" in out.structure
    assert out.id == theme.id
    assert out.css_vars == theme.css_vars


def test_with_format_magazine_lays_the_body_out_in_columns():
    """The magazine composition reaches the stylesheet."""
    out = themes.with_format(themes.get("creative"), "magazine")
    assert "column-count" in out.structure


def test_with_format_unknown_format_raises_naming_the_catalogue():
    """An id epy_docs does not publish is refused, not guessed."""
    with pytest.raises(AppearanceError, match="unknown format 'nope'"):
        themes.with_format(themes.get("creative"), "nope")


def test_with_format_refuses_a_theme_that_is_no_identity():
    """A custom theme has no identity to compose a format in."""
    custom = dataclasses.replace(themes.get("creative"), id="my-own-theme")
    with pytest.raises(AppearanceError, match="unknown identity"):
        themes.with_format(custom, "magazine")
