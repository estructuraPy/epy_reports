"""Tests for ``epy_reports._core._exporters._themes_base``."""

from __future__ import annotations

from epy_reports._core._exporters._themes_base import Theme


def test_to_css_emits_root_block():
    """Non-empty css_vars serialise to a ``:root`` block."""
    theme = Theme("x", "X", {}, {"bg": "#fff", "fg": "#000"})
    css = theme.to_css()
    assert css.startswith(":root {")
    assert "--bg: #fff;" in css
    assert css.rstrip().endswith("}")


def test_to_css_empty_is_blank():
    """No css_vars yields an empty string."""
    assert Theme("x", "X", {}, {}).to_css() == ""
