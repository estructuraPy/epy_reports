"""Tests for ``epy_reports._core._utils._design``."""

from __future__ import annotations

import pytest
from epy_export.epy_suite_connect import ThemeDeclarationError

from epy_reports._core._exporters import _themes as themes
from epy_reports._core._exporters._themes_base import Theme
from epy_reports._core._utils._design import (
    DESIGN_BLOCK_LABELS,
    DESIGN_BLOCKS,
    DISCLOSURE_KINDS,
    DISCLOSURE_PRESETS,
    DesignBlockError,
    design_block,
    design_css,
    disclosure_block,
    document_css,
)

_SELECTORS = (
    ".lead",
    ".badge",
    ".card",
    ".cards",
    ".stat",
    ".stats",
    ".timeline",
    ".agenda",
    ".verdict",
    ".checklist",
    ".disclosure",
)


def test_every_block_has_label_skeleton_and_token():
    assert len(DESIGN_BLOCKS) == 10
    for kind in DESIGN_BLOCKS:
        assert kind in DESIGN_BLOCK_LABELS
        skeleton, token = design_block(kind)
        assert skeleton.strip()
        assert token
        assert token in skeleton


def test_an_unknown_design_block_is_refused_by_name():
    with pytest.raises(DesignBlockError, match="does-not-exist"):
        design_block("does-not-exist")


def test_design_css_defines_component_selectors():
    theme = themes.get(themes.first_id())
    css = design_css(theme, scope="")
    for selector in _SELECTORS:
        assert selector in css


def test_design_css_scope_prefix_applied():
    theme = themes.get(themes.first_id())
    css = design_css(theme, scope=".reveal ")
    assert ".reveal .stat" in css


def test_document_css_wraps_components_with_root_vars():
    theme = themes.get(themes.first_id())
    css = document_css(theme)
    assert "--epy-primary" in css
    assert ".stat" in css


def test_stat_block_is_a_big_number_with_label():
    skeleton, _ = design_block("stat")
    assert "{.stat}" in skeleton
    assert "{.stat-label}" in skeleton
    assert "**42**" in skeleton


def test_disclosure_presets_render_a_disclosure_block():
    assert set(DISCLOSURE_KINDS) == set(DISCLOSURE_PRESETS)
    assert {"ai", "integrity"} <= set(DISCLOSURE_PRESETS)
    for kind in DISCLOSURE_KINDS:
        label, text = DISCLOSURE_PRESETS[kind]
        assert label and text
        skeleton, token = disclosure_block(kind)
        assert "{.disclosure}" in skeleton
        assert token in skeleton
    with pytest.raises(DesignBlockError, match="nope"):
        disclosure_block("nope")


_THEME = Theme(
    id="t",
    display_name="T",
    qt_palette={},
    css_vars={
        "bg": "#ffffff",
        "fg": "#222222",
        "heading-color": "#003366",
        "link": "#2a76dd",
        "border": "#d0d0d0",
        "bg-soft": "#f3f3f3",
        "font-family-headings": "Georgia",
        "callout-tip-border": "#1a7f37",
        "callout-tip-bg": "#dafbe1",
        "callout-caution-border": "#d1242f",
        "callout-caution-bg": "#ffebe9",
        "callout-warning-border": "#bf8700",
        "callout-warning-bg": "#fff8c5",
    },
)


def test_design_css_uses_theme_colors():
    """The accent/border colours come from the theme css_vars."""
    css = design_css(_THEME)
    assert "#2a76dd" in css  # primary / link
    assert "#d0d0d0" in css  # border


def test_design_css_scope_prefix_applies_to_component_selectors():
    """A scope prefix is applied to every component selector."""
    css = design_css(_THEME, scope=".reveal ")
    assert ".reveal .card {" in css
    assert ".reveal .badge {" in css


def test_design_css_no_scope_bare_selectors():
    """An empty scope leaves bare selectors."""
    css = design_css(_THEME, scope="")
    assert "\n.card {" in css


def test_design_css_refuses_a_theme_that_declares_no_background():
    """A theme that leaves out a value the components need is refused."""
    bare = Theme("b", "B", {}, {})
    with pytest.raises(ThemeDeclarationError, match="'b'.*'bg'"):
        design_css(bare)


def test_document_css_includes_epy_aliases():
    """The document CSS exposes the ``--epy-*`` alias block."""
    css = document_css(_THEME)
    assert "--epy-primary: var(--link);" in css
    assert "--epy-border: var(--border);" in css


def test_document_css_includes_root_vars():
    """The document CSS embeds the theme's :root variables."""
    css = document_css(_THEME)
    assert "--bg: #ffffff;" in css
    assert ".card {" in css


# ---------------------------------------------------------------------------
# verdict / checklist / status pills
# ---------------------------------------------------------------------------


def test_document_css_includes_status_aliases():
    """The document CSS exposes --epy-pass/-fail/-warn aliased to callouts."""
    css = document_css(_THEME)
    assert "--epy-pass: var(--callout-tip-border);" in css
    assert "--epy-fail: var(--callout-caution-border);" in css
    assert "--epy-warn: var(--callout-warning-border);" in css


def test_design_css_defines_badge_status_pills():
    """.badge.pass/.fail/.warn override the base badge background."""
    css = design_css(_THEME)
    assert ".badge.pass {" in css
    assert ".badge.fail {" in css
    assert ".badge.warn {" in css


def test_design_css_defines_verdict_banner():
    """.verdict and its .pass/.fail/.warn variants are defined."""
    css = design_css(_THEME)
    assert ".verdict {" in css
    assert ".verdict.pass {" in css
    assert ".verdict.fail {" in css
    assert ".verdict.warn {" in css


def test_design_css_defines_checklist_task_list():
    """.checklist styles the Pandoc task-list markup."""
    css = design_css(_THEME)
    assert ".checklist li {" in css
    assert 'input[type="checkbox"]' in css


def test_design_css_verdict_checklist_scope_prefix_applied():
    """The scope prefix reaches the verdict/checklist selectors too."""
    css = design_css(_THEME, scope=".reveal ")
    assert ".reveal .verdict {" in css
    assert ".reveal .checklist li {" in css
