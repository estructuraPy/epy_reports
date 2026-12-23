"""Tests for ``epy_reports._core._exporters._theme_store``."""

from __future__ import annotations

import pytest
from epy_export.epy_suite_connect import ThemeError

from epy_reports._core._exporters import _epyson as epyson
from epy_reports._core._exporters import _themes as themes
from epy_reports._core._exporters._theme_store import ReportsThemeStore
from epy_reports.epy_suite_connect._adapters import docs_bridge

_COLOURS = {
    "primary": "#00217e", "accent": "#0969da", "surface": "#ffffff",
    "surface_alt": "#f5f5f5", "text": "#1a1a1a", "muted": "#606060",
    "border": "#c8c8c8", "on_primary": "#ffffff",
}


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A store over an empty custom-theme folder; the catalogue is restored."""
    monkeypatch.setattr(epyson, "user_themes_dir", lambda: tmp_path / "t")
    themes.reload()
    yield ReportsThemeStore(lambda: "letter")
    monkeypatch.undo()
    themes.reload()


def _first() -> str:
    return docs_bridge.list_layouts()[0]


def _save(store, name="Mine", **blocks):
    return store.save(
        name, _COLOURS, theme_id=None, document_layout=_first(),
        typography=blocks.get("typography"), callouts=blocks.get("callouts"),
    )


def test_the_store_offers_the_identities_of_the_owner(store):
    assert store.ids() == docs_bridge.list_layouts()
    assert store.fallback_id() == _first()
    assert store.custom_ids() == []


def test_an_identity_is_no_custom_theme_and_carries_itself(store):
    first = _first()
    assert not store.is_custom(first)
    assert store.stored(first) is None
    assert store.document_layout(first) == first
    assert store.display_name(first) == themes.get(first).display_name


def test_an_identity_palette_is_its_eight_colours(store):
    palette = store.palette(_first())
    assert set(palette) == set(_COLOURS)


def test_a_saved_theme_is_custom_stored_and_listed_after_the_identities(store):
    theme_id = _save(store)
    assert theme_id == "mine"
    assert store.ids() == [*docs_bridge.list_layouts(), "mine"]
    assert store.custom_ids() == ["mine"]
    assert store.is_custom("mine")
    stored = store.stored("mine")
    assert stored is not None
    assert stored.name == "Mine"
    assert store.palette("mine") == _COLOURS
    assert store.document_layout("mine") == _first()
    assert store.display_name("mine") == "Mine"


def test_the_blocks_of_a_theme_are_stored(store):
    typography = {
        "fonts": {"text": "Georgia", "code": "Consolas"},
        "scales": {
            role: {"size": 12.0, "weight": 400}
            for role in (
                "h1", "h2", "h3", "h4", "h5", "h6", "text", "caption"
            )
        },
    }
    callouts = {
        kind: {"bg": "#eaf2fb", "border": "#2f6fbf"}
        for kind in ("note", "tip", "warning", "important", "caution")
    }
    _save(store, typography=typography, callouts=callouts)
    stored = store.stored("mine")
    assert stored is not None
    assert stored.typography is not None
    assert stored.typography["fonts"]["text"] == "Georgia"
    assert stored.callouts == callouts


def test_a_refused_save_raises_by_name_and_changes_nothing(store):
    with pytest.raises(ThemeError, match="identity"):
        store.save(
            _first(), _COLOURS, theme_id=None, document_layout=_first(),
            typography=None, callouts=None,
        )
    assert store.custom_ids() == []


def test_a_deleted_theme_leaves_the_catalogue(store):
    _save(store)
    store.delete("mine")
    assert store.custom_ids() == []
    assert "mine" not in store.ids()


def test_the_store_owns_the_default_page_format(store):
    """The one default entry also remembers the page format in force."""
    from epy_export.epy_suite_connect import DefaultsOwner

    assert isinstance(store, DefaultsOwner)
    assert store.extra_defaults() == {"page_format_default": "letter"}
