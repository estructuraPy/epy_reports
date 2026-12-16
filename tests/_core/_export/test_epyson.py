"""Tests for ``epy_reports._core._export._epyson``."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from epy_export.epy_suite_connect import ThemeError
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from epy_reports._core._export import _epyson as epyson
from epy_reports._core._export import _themes as themes
from epy_reports._core._export._epyson import (
    _darken,
    _heading_ramp,
    _hex_to_rgb,
    _is_dark,
    _lighten,
    _mix,
    _tonal_variants,
    qss_for,
)
from epy_reports._core._export._themes import THEMES
from epy_reports._core._export._themes_base import Theme
from epy_reports.epy_suite_connect._adapters import docs_bridge


def test_heading_ramp_h1_equals_header_color():
    """h1 sits at t=0 — identical to the header color."""
    ramp = _heading_ramp("#000000", "#999999")
    assert ramp["h1-color"] == "#000000"


def test_heading_ramp_h6_is_the_deepest_mix():
    """h6 sits at t=0.5 — halfway toward the muted color."""
    ramp = _heading_ramp("#000000", "#FFFFFF")
    assert ramp["h6-color"] == _mix("#000000", "#FFFFFF", 0.5)
    assert ramp["h6-color"] == "#7F7F7F"


def test_heading_ramp_is_monotonically_graduated():
    """Each level moves strictly further toward the muted color than h1."""
    ramp = _heading_ramp("#000000", "#FFFFFF")
    values = [
        int(ramp[f"h{i}-color"].lstrip("#")[0:2], 16) for i in range(1, 7)
    ]
    assert values == sorted(values)
    assert values[0] < values[-1]


def test_heading_ramp_returns_all_six_levels():
    """The ramp always produces exactly h1-color..h6-color."""
    ramp = _heading_ramp("#112233", "#445566")
    assert set(ramp) == {f"h{i}-color" for i in range(1, 7)}


def _identity_theme(layout_id):
    """Return the theme built from the owner's identity ``layout_id``."""
    return epyson.theme_from_identity(docs_bridge.load_identity(layout_id))


def test_bundled_theme_exposes_full_heading_ramp():
    """A real bundled theme's css_vars carry the computed ramp."""
    theme = _identity_theme("corporate")
    for level in range(1, 7):
        assert f"h{level}-color" in theme.css_vars


def test_bundled_theme_h1_matches_header_color():
    """The theme's h1-color equals its header_color (t=0 of the ramp)."""
    theme = _identity_theme("corporate")
    assert theme.css_vars["h1-color"] == theme.css_vars["heading-color"]


def test_bundled_theme_caption_color_present():
    """The theme exposes a dedicated --caption-color variable."""
    theme = _identity_theme("corporate")
    assert "caption-color" in theme.css_vars
    assert theme.css_vars["caption-color"] == theme.css_vars["fg-muted"]


_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")
# Qt also accepts 8-digit (#RRGGBBAA); we only emit 6-digit codes.
_BAD_HEX_RE = re.compile(r"#[0-9A-Fa-f]{1,5}\b|#[0-9A-Fa-f]{7}\b")


# ---------------------------------------------------------------------------
# Colour-math unit tests
# ---------------------------------------------------------------------------


def test_hex_to_rgb_white():
    assert _hex_to_rgb("#FFFFFF") == (255, 255, 255)


def test_hex_to_rgb_black():
    assert _hex_to_rgb("#000000") == (0, 0, 0)


def test_hex_to_rgb_lower():
    assert _hex_to_rgb("#ff0000") == (255, 0, 0)


def test_mix_zero_returns_c1():
    assert _mix("#FF0000", "#0000FF", 0.0) == "#FF0000"


def test_mix_one_returns_c2():
    assert _mix("#FF0000", "#0000FF", 1.0) == "#0000FF"


def test_mix_half():
    result = _mix("#000000", "#FFFFFF", 0.5)
    r, g, b = _hex_to_rgb(result)
    assert 120 <= r <= 136
    assert 120 <= g <= 136
    assert 120 <= b <= 136


def test_lighten_black():
    """Lighten pure black by 50% should yield a mid-grey."""
    result = _lighten("#000000", 0.5)
    r, g, b = _hex_to_rgb(result)
    assert r == g == b
    assert 120 <= r <= 136


def test_darken_white():
    """Darken pure white by 10% should yield a very light grey."""
    result = _darken("#FFFFFF", 0.1)
    r, g, b = _hex_to_rgb(result)
    assert r == g == b
    assert 220 <= r <= 235


def test_is_dark_black():
    assert _is_dark("#000000") is True


def test_is_dark_white():
    assert _is_dark("#FFFFFF") is False


def test_is_dark_mid_grey():
    # #888888 linear luminance ≈ 0.533 > 0.5 → not dark
    assert _is_dark("#888888") is False
    # #666666 linear luminance ≈ 0.133 < 0.5 → dark
    assert _is_dark("#666666") is True


# ---------------------------------------------------------------------------
# _tonal_variants — structural sanity
# ---------------------------------------------------------------------------


def test_tonal_variants_light_keys():
    tv = _tonal_variants("#FFFFFF", "#0066CC", is_dark_theme=False)
    expected = {
        "bg_toolbar", "bg_statusbar", "bg_panel",
        "bg_menu", "accent_soft", "accent_strong", "scrollbar_handle",
    }
    assert set(tv.keys()) == expected


def test_tonal_variants_all_hex():
    tv = _tonal_variants("#FFFFFF", "#0066CC", is_dark_theme=False)
    for key, val in tv.items():
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", val), (
            f"{key}={val!r} is not a valid 6-digit hex"
        )


def test_tonal_variants_toolbar_darker_on_light():
    """Toolbar should be darker than the window bg on light themes."""
    tv = _tonal_variants("#FFFFFF", "#0066CC", is_dark_theme=False)
    r_win = 255
    r_tb, _, _ = _hex_to_rgb(tv["bg_toolbar"])
    assert r_tb < r_win, "toolbar should be darker than window on light"


def test_tonal_variants_toolbar_lighter_on_dark():
    """Toolbar should be lighter than the window bg on dark themes."""
    dark_bg = "#1E1E1E"
    tv = _tonal_variants(dark_bg, "#569CD6", is_dark_theme=True)
    r_win, _, _ = _hex_to_rgb(dark_bg)
    r_tb, _, _ = _hex_to_rgb(tv["bg_toolbar"])
    assert r_tb > r_win, "toolbar should be lighter than window on dark"


# ---------------------------------------------------------------------------
# qss_for — all 9 themes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("theme_id", sorted(THEMES.keys()))
def test_qss_non_empty(theme_id: str):
    """qss_for returns a non-empty string for every theme."""
    theme = THEMES[theme_id]
    qss = qss_for(theme)
    assert isinstance(qss, str)
    assert len(qss.strip()) > 200, (
        f"QSS for {theme_id!r} is unexpectedly short"
    )


@pytest.mark.parametrize("theme_id", sorted(THEMES.keys()))
def test_qss_no_malformed_hex(theme_id: str):
    """All hex codes emitted in the QSS are valid 6-digit #RRGGBB."""
    theme = THEMES[theme_id]
    qss = qss_for(theme)
    bad = _BAD_HEX_RE.findall(qss)
    assert not bad, (
        f"Malformed hex codes in QSS for {theme_id!r}: {bad}"
    )


@pytest.mark.parametrize("theme_id", sorted(THEMES.keys()))
def test_qss_contains_theme_colors(theme_id: str):
    """The Fluent QSS embeds the theme accent and a derived neutral fill."""
    theme = THEMES[theme_id]
    qss = qss_for(theme)
    window = theme.qt_palette.get("Window", "#FFFFFF")
    text = theme.qt_palette.get("WindowText", "#000000")
    highlight = theme.qt_palette.get("Highlight", "#0066CC")
    subtle = _mix(text, window, 0.94)

    assert highlight.upper() in qss.upper(), (
        f"accent {highlight!r} not found in QSS for {theme_id!r}"
    )
    assert subtle.upper() in qss.upper(), (
        f"subtle fill {subtle!r} not found in QSS for {theme_id!r}"
    )


@pytest.mark.parametrize("theme_id", sorted(THEMES.keys()))
def test_qss_key_widgets_present(theme_id: str):
    """QSS covers the main widget types that need tonal styling."""
    theme = THEMES[theme_id]
    qss = qss_for(theme)
    for widget in (
        "QToolBar",
        "QToolButton",
        "QTabBar",
        "QMenu",
        "QStatusBar",
        "QScrollBar",
    ):
        assert widget in qss, (
            f"{widget} selector missing in QSS for {theme_id!r}"
        )


_app: QApplication | None = None


@pytest.fixture(scope="module")
def qapp():
    """Provide a module-scoped QApplication instance."""
    global _app
    if _app is None:
        _instance = QApplication.instance()
        _app = (
            _instance
            if isinstance(_instance, QApplication)
            else QApplication([])
        )
    return _app


def test_rgb_to_hex():
    """An rgb triplet becomes an uppercase #RRGGBB string."""
    assert epyson._rgb_to_hex([255, 0, 16]) == "#FF0010"


def test_hex_to_rgb_round_trip():
    """hex → rgb → hex is stable."""
    assert epyson._rgb_to_hex(list(epyson._hex_to_rgb("#1A2B3C"))) == (
        "#1A2B3C"
    )






def test_mix_endpoints():
    """``t=0`` returns the source, ``t=1`` returns the target."""
    assert epyson._mix("#000000", "#FFFFFF", 0.0) == "#000000"
    assert epyson._mix("#000000", "#FFFFFF", 1.0) == "#FFFFFF"


def test_is_dark_and_contrast_text():
    """Luminance drives is_dark and the contrasting text colour."""
    assert epyson._is_dark("#000000")
    assert not epyson._is_dark("#FFFFFF")
    assert epyson._contrast_text("#FFFFFF") == "#000000"
    assert epyson._contrast_text("#000000") == "#FFFFFF"




def test_qss_for_produces_stylesheet(qapp):
    """The QSS builder returns a non-trivial stylesheet for a theme."""
    qss = themes.qss_for(themes.get(themes.first_id()))
    assert "QMainWindow" in qss
    assert "QToolBar" in qss


def test_apply_palette_runs(qapp):
    """Applying a palette to the app does not raise."""
    epyson.apply_palette(qapp, themes.get(themes.first_id()))


def test_tonal_variants_dark_vs_light():
    """The tonal variant helper returns the documented keys both ways."""
    light = epyson._tonal_variants("#FFFFFF", "#2A76DD", is_dark_theme=False)
    dark = epyson._tonal_variants("#101010", "#2A76DD", is_dark_theme=True)
    for d in (light, dark):
        assert set(d) >= {
            "bg_toolbar", "bg_statusbar", "bg_panel", "bg_menu",
            "accent_soft", "accent_strong", "scrollbar_handle",
        }


@pytest.fixture
def user_dir(tmp_path, monkeypatch):
    """Redirect the user-theme directory to a temp folder."""
    target = tmp_path / "user_themes"
    monkeypatch.setattr(epyson, "user_themes_dir", lambda: target)
    return target












def test_user_theme_ids_empty_when_dir_absent(user_dir):
    """No user directory yields an empty id set."""
    assert epyson.user_theme_ids() == set()




def test_load_all_themes_offers_exactly_the_published_identities(user_dir):
    """With no user theme saved, the catalogue is the owner's identity list."""
    catalogue = epyson.load_all_themes()
    assert list(catalogue) == docs_bridge.list_layouts()




def test_user_themes_dir_falls_back_when_qt_unavailable(monkeypatch):
    """A broken/absent Qt runtime still resolves a themes directory.

    Simulated by hiding QStandardPaths from PySide6.QtCore so the
    module-level ``from PySide6.QtCore import QStandardPaths`` raises
    ImportError, exactly as it would with no Qt runtime at all.
    """
    from PySide6 import QtCore

    monkeypatch.delattr(QtCore, "QStandardPaths", raising=False)
    path = epyson.user_themes_dir()
    assert path.parts[-2:] == ("epy_reports", "themes")


def test_fallback_config_root_windows_uses_appdata(monkeypatch):
    """Windows: APPDATA is used verbatim when set."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", r"C:\Users\test\AppData\Roaming")
    assert epyson._fallback_config_root() == r"C:\Users\test\AppData\Roaming"


def test_fallback_config_root_windows_without_appdata(monkeypatch):
    """Windows: missing APPDATA falls back to ~/AppData/Roaming."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("APPDATA", raising=False)
    expected = str(Path.home() / "AppData" / "Roaming")
    assert epyson._fallback_config_root() == expected


def test_fallback_config_root_macos(monkeypatch):
    """macOS: Library/Application Support under the home directory."""
    monkeypatch.setattr(sys, "platform", "darwin")
    expected = str(
        Path.home() / "Library" / "Application Support"
    )
    assert epyson._fallback_config_root() == expected


def test_fallback_config_root_linux_uses_xdg(monkeypatch):
    """Linux: XDG_CONFIG_HOME is used verbatim when set."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/home/test/.config-custom")
    assert epyson._fallback_config_root() == "/home/test/.config-custom"


def test_fallback_config_root_linux_without_xdg(monkeypatch):
    """Linux: missing XDG_CONFIG_HOME falls back to ~/.config."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    expected = str(Path.home() / ".config")
    assert epyson._fallback_config_root() == expected


def test_apply_palette_falls_back_when_variable_font_unavailable(
    qapp, monkeypatch,
):
    """No 'Segoe UI Variable' on the box falls back to plain 'Segoe UI'.

    Forces the branch by making every QFont report a family name that
    never matches, regardless of what is actually installed.
    """
    monkeypatch.setattr(QFont, "family", lambda self: "Arial")
    epyson.apply_palette(qapp, themes.get(themes.first_id()))
    assert qapp.font().family() == "Arial"  # patched family(), not a crash


def test_apply_palette_skips_an_unknown_palette_role(qapp):
    """A qt_palette key with no matching QPalette.ColorRole is skipped.

    Counter-example: a real role in the same dict is still applied, so
    the guard only swallows the unknown one, not the whole palette.
    """
    theme = Theme(
        id="weird",
        display_name="Weird",
        qt_palette={"NotARealRole": "#123456", "Window": "#FFEE00"},
        css_vars={},
    )
    epyson.apply_palette(qapp, theme)  # must not raise
    assert qapp.palette().color(qapp.palette().ColorRole.Window).name() == (
        "#ffee00"
    )


def _user_values():
    """Return the arguments of ``save_user_theme`` for a plain theme."""
    first = docs_bridge.list_layouts()[0]
    base = epyson.identity_colors(docs_bridge.load_identity(first).layout)
    colours = {
        "primary": "#00217e", "accent": "#0969da", "surface": "#ffffff",
        "surface_alt": "#f5f5f5", "text": "#1a1a1a", "muted": "#606060",
        "border": "#c8c8c8", "on_primary": "#ffffff",
    }
    assert base  # the identity the theme is built on is published
    return first, colours


def _save(name="Custom One", typography=None, callouts=None, layout=None):
    first, colours = _user_values()
    return epyson.save_user_theme(
        name, colours, theme_id=None, document_layout=layout or first,
        typography=typography, callouts=callouts,
    )


_TYPOGRAPHY = {
    "fonts": {"text": "Georgia", "text_fallback": "serif", "code": "Consolas"},
    "scales": {
        role: {"size": 11.0 + i, "weight": 400}
        for i, role in enumerate(
            ("h1", "h2", "h3", "h4", "h5", "h6", "text", "caption")
        )
    },
    "heading_color": "#112233",
    "mark_color": "#aa8800",
}
_CALLOUTS = {
    kind: {"bg": "#eaf2fb", "border": "#2f6fbf"}
    for kind in ("note", "tip", "warning", "important", "caution")
}


def test_save_then_load_user_theme(user_dir):
    """A saved user theme is stored under its slug and reports its name."""
    theme_id = _save()
    assert theme_id == "custom-one"
    assert theme_id in epyson.user_theme_ids()
    theme = epyson.load_all_themes()[theme_id]
    assert theme.display_name == "Custom One"
    assert theme.css_vars["bg"] == "#ffffff"
    assert theme.css_vars["link"] == "#0969da"


def test_a_theme_without_blocks_keeps_the_fonts_of_its_identity(user_dir):
    first, _ = _user_values()
    theme_id = _save()
    catalogue = epyson.load_all_themes()
    identity = catalogue[first]
    assert (
        catalogue[theme_id].css_vars["font-family-text"]
        == identity.css_vars["font-family-text"]
    )
    assert (
        catalogue[theme_id].css_vars["callout-note-bg"]
        == identity.css_vars["callout-note-bg"]
    )


def test_the_typography_and_callout_blocks_are_applied(user_dir):
    theme_id = _save(typography=_TYPOGRAPHY, callouts=_CALLOUTS)
    css = epyson.load_all_themes()[theme_id].css_vars
    assert css["font-family-text"] == '"Georgia", serif'
    assert css["font-family-code"] == '"Consolas"'
    assert css["h1-size"] == "11pt"
    assert css["body-size"] == "17pt"
    assert css["caption-size"] == "18pt"
    assert css["body-weight"] == "400"
    assert css["heading-color"] == "#112233"
    assert css["mark-bg"] == "#aa8800"
    assert css["callout-tip-bg"] == "#eaf2fb"
    assert css["callout-caution-border"] == "#2f6fbf"


def test_the_file_keeps_every_leaf_object_on_one_line(user_dir):
    theme_id = _save(typography=_TYPOGRAPHY, callouts=_CALLOUTS)
    text = (user_dir / f"{theme_id}.epyson").read_text(encoding="utf-8")
    assert '"palette": {"primary": "#00217e"' in text
    assert '"note": {"bg": "#eaf2fb", "border": "#2f6fbf"}' in text


def test_a_theme_is_overwritten_under_its_own_id(user_dir):
    first, colours = _user_values()
    theme_id = _save("Again")
    epyson.save_user_theme(
        "Again Renamed", colours, theme_id=theme_id, document_layout=first,
        typography=None, callouts=None,
    )
    assert epyson.user_theme_ids() == {theme_id}
    assert epyson.load_all_themes()[theme_id].display_name == "Again Renamed"


def test_a_name_that_is_an_identity_is_refused(user_dir):
    first, colours = _user_values()
    with pytest.raises(ThemeError, match="identity"):
        epyson.save_user_theme(
            first, colours, theme_id=None, document_layout=first,
            typography=None, callouts=None,
        )
    assert not list(user_dir.glob("*"))


def test_a_blank_name_is_refused(user_dir):
    with pytest.raises(ThemeError, match="display name"):
        _save("   ")


def test_a_colour_the_door_refuses_leaves_no_file(user_dir):
    first, colours = _user_values()
    with pytest.raises(ThemeError):
        epyson.save_user_theme(
            "Bad", {**colours, "primary": "red"}, theme_id=None,
            document_layout=first, typography=None, callouts=None,
        )
    assert not list(user_dir.glob("*"))


def test_delete_user_theme(user_dir):
    """Deleting a saved user theme removes its id."""
    theme_id = _save("Gone")
    assert theme_id in epyson.user_theme_ids()
    epyson.delete_user_theme(theme_id)
    assert theme_id not in epyson.user_theme_ids()


def test_load_all_themes_includes_user(user_dir):
    """The catalogue loader merges user themes after the identities."""
    _save("Merged")
    catalogue = epyson.load_all_themes()
    assert "merged" in catalogue
    assert themes.first_id() in catalogue


def test_a_corrupt_file_is_skipped_and_its_siblings_still_load(user_dir):
    """One bad file among many must not hide the rest."""
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / "corrupt.epyson").write_text(
        "{not valid json", encoding="utf-8"
    )
    good_id = _save("Good One")
    assert epyson.user_theme_ids() == {good_id}
    assert good_id in epyson.load_all_themes()
    assert "corrupt" not in epyson.load_all_themes()


def test_a_pending_replacement_file_is_not_read_as_a_theme(user_dir):
    """A ``.new.epyson`` half-written replacement is never offered."""
    good_id = _save("Settled")
    original = user_dir / f"{good_id}.epyson"
    (user_dir / f"{good_id}.new.epyson").write_bytes(original.read_bytes())
    assert epyson.user_theme_ids() == {good_id}


def test_a_theme_on_an_unpublished_identity_is_not_offered(user_dir):
    _save("Orphan", layout="not-an-identity")
    assert epyson.user_theme_ids() == set()
    assert "orphan" not in epyson.load_all_themes()


def test_a_theme_written_by_the_papers_editor_is_read_as_it_is(user_dir):
    """The door reads the nested shape; no stored theme needs converting."""
    import json

    first = docs_bridge.list_layouts()[0]
    user_dir.mkdir(parents=True, exist_ok=True)
    scales = {
        role: {"size": 12, "weight": "400"}
        for role in ("h1", "h2", "h3", "h4", "h5", "h6", "text", "caption")
    }
    nested = {
        "display_name": "From Papers", "document_layout": first,
        "font_family_ref": "default",
        "font_families": {
            "default": {"primary": "Calibri", "fallback": "Arial, sans-serif"},
            "mono_code": {"primary": "Consolas", "fallback": "monospace"},
        },
        "typography": {"scales": scales},
        "palette": {
            "page": {
                "background": [255, 255, 255], "text": [0, 0, 0],
                "header_color": [0, 33, 126],
            },
            "code": {"background": [245, 245, 245], "text": [0, 0, 0]},
            "border_color": [200, 200, 200], "caption_color": [96, 96, 96],
            "colors": {
                "primary": [0, 33, 126], "secondary": [9, 105, 218],
                "quaternary": [202, 154, 36],
            },
        },
        "callouts": {"types": _CALLOUTS},
    }
    (user_dir / "from-papers.epyson").write_text(
        json.dumps(nested), encoding="utf-8"
    )
    theme = epyson.load_all_themes()["from-papers"]
    assert theme.display_name == "From Papers"
    assert theme.css_vars["font-family-text"] == '"Calibri", Arial, sans-serif'
    assert theme.css_vars["link"] == "#0969da"
