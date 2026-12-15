"""Tests for ``epy_reports._core._export._identity``."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from epy_reports._core._export import _epyson as epyson
from epy_reports._core._export import _identity as ident
from epy_reports.epy_suite_connect._adapters import docs_bridge


def _structure(layout_id):
    """Return (identity, colours, structure CSS) of an owner identity."""
    identity = docs_bridge.load_identity(layout_id)
    colors = epyson.identity_colors(identity.layout)
    return identity, colors, ident.structure_css(
        identity.layout, identity.fonts, colors
    )


def _plain(value: Any) -> Any:
    """Deep-copy a frozen mapping into plain dicts and lists."""
    if hasattr(value, "items"):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def test_every_identity_carries_faces_headings_tables_and_callouts():
    """No identity is a colour change only: its structure is emitted."""
    for layout_id in docs_bridge.list_layouts():
        _, _, css = _structure(layout_id)
        assert "@font-face" in css
        assert "h1 {" in css
        assert "thead th" in css
        assert ".callout.callout-note" in css


def test_identities_differ_in_structure_not_only_in_colour():
    """Corporate rules its h1; creative does not; classic grids its cells."""
    corporate = _structure("corporate")[2]
    creative = _structure("creative")[2]
    assert "border-bottom: 1.5pt solid" in corporate.split("h1 {")[1][:400]
    assert "border-bottom" not in creative.split("h1 {")[1].split("}")[0]
    assert corporate != creative
    assert "border-left" in corporate  # bar callouts
    assert "border: 1px solid var(--callout-note-border)" in creative


def test_handwritten_tables_use_the_table_font_of_the_identity():
    """Tables are set in the identity's own table role, a variable of it."""
    identity, _, css = _structure("handwritten")
    theme = epyson.theme_from_identity(identity)
    family = identity.fonts["table"].family
    assert theme.css_vars["font-family-table"] == f'"{family}"'
    assert "font-family: var(--font-family-table)" in css
    assert "handwriting" in identity.fonts["table"].faces["regular"].name


def test_pens_rule_the_tables_of_identities_that_declare_them():
    """Creative declares pens: its table outer rule is the pen's, 2 pt."""
    css = _structure("creative")[2]
    assert "border-top: 2pt solid" in css


def test_grid_rules_line_every_cell_and_booktabs_only_rows():
    """The table rule mode selects cell borders or row separators."""
    grid = _structure("technical")
    assert grid[0].layout["tables"]["rules"] == "grid"
    assert "th, td { border:" in grid[2]
    assert "tbody tr + tr td" in _structure("corporate")[2]


def test_rule_head_style_draws_no_head_fill_and_no_stripe():
    """Academic's ``rule`` head is ruled with its own pen, unfilled."""
    identity, colors, css = _structure("academic")
    assert "background: " + colors["table_head_fill"] not in css
    assert "nth-child(even)" not in css
    assert "thead th { font-weight: 700; border-bottom: 0.5pt solid" in css


def test_an_unknown_table_rule_or_head_style_raises():
    """Unknown table rule modes and head styles are refused by name."""
    identity, colors, _ = _structure("corporate")
    for key, value in (("rules", "dotted"), ("head_style", "glow")):
        layout = _plain(identity.layout)
        layout["tables"][key] = value
        with pytest.raises(ident.IdentityStructureError, match=key):
            ident.structure_css(layout, identity.fonts, colors)


def test_heading_rule_variants_and_run_in():
    """above, double_below and run-in headings each translate."""
    identity, colors, _ = _structure("corporate")
    layout = _plain(identity.layout)
    layout["headings"]["h1"].update(rule="above", run_in=True)
    layout["headings"]["h2"].update(rule="double_below", rule_pt=1.0)
    css = ident.structure_css(layout, identity.fonts, colors)
    assert "border-top: 1.5pt solid" in css
    assert "border-bottom: 3pt double" in css
    assert "h1 + p { display: inline; }" in css


def test_label_callouts_have_no_box():
    """A ``label`` callout drops the border and the background."""
    identity, colors, _ = _structure("technical")
    css = ident.structure_css(identity.layout, identity.fonts, colors)
    assert "border: none; background: none" in css


def test_an_unknown_value_raises_a_named_error():
    """Unknown rule, style or face names raise, never get guessed."""
    identity, colors, _ = _structure("corporate")
    layout = _plain(identity.layout)
    layout["headings"]["h1"]["rule"] = "wavy"
    with pytest.raises(ident.IdentityStructureError, match="headings.h1.rule"):
        ident.structure_css(layout, identity.fonts, colors)
    layout = _plain(identity.layout)
    layout["callouts"]["style"] = "cloud"
    with pytest.raises(ident.IdentityStructureError, match="callouts.style"):
        ident.structure_css(layout, identity.fonts, colors)
    odd = copy.deepcopy(dict(identity.fonts))
    odd["body"] = docs_bridge.FontFiles("X", {"oblique": Path("x.ttf")})
    with pytest.raises(ident.IdentityStructureError, match="faces"):
        ident.structure_css(identity.layout, odd, colors)


def test_a_face_shared_by_two_roles_is_declared_once(tmp_path):
    """Roles that share a family and style emit a single @font-face."""
    identity, colors, css = _structure("corporate")
    shared = {
        role: docs_bridge.FontFiles(
            "Same", {"regular": tmp_path / "same.ttf"}
        )
        for role in identity.fonts
    }
    out = ident.structure_css(identity.layout, shared, colors)
    assert out.count("@font-face") == 1
    assert css.count("@font-face") >= 1


def _format(format_id):
    """Return the CSS of one composed page format in the creative palette."""
    layout = docs_bridge.load_identity("creative").layout
    colors = epyson.identity_colors(layout)
    return ident.format_css(docs_bridge.load_page_format(format_id), colors)


def test_magazine_flows_in_columns_with_drop_cap_and_pull_quote():
    """The flow composition sets columns, drop cap and pull quote."""
    css = _format("magazine")
    assert "@page { margin: 20mm 16mm 24mm 16mm; }" in css
    assert "column-count: 2" in css
    assert "float: left" in css
    assert "blockquote" in css


def test_comic_sets_panels_with_hard_shadows_and_narration():
    """The panels composition borders blocks and shades narration."""
    css = _format("comic")
    assert "box-shadow: 1.6mm 1.6mm 0" in css
    assert "blockquote" in css
    assert "column-count" not in css


@pytest.mark.parametrize("format_id", ["letter", "memo", "quotation"])
def test_form_formats_set_only_the_page_margins(format_id):
    """The form composition adds margins and nothing else."""
    css = _format(format_id)
    assert css.startswith("@page { margin:")
    assert css.count("{") == 1


def test_an_unknown_composition_mode_raises():
    """A mode other than flow, panels or form is refused by name."""
    profile = _plain(docs_bridge.load_page_format("memo"))
    profile["composition"]["mode"] = "collage"
    with pytest.raises(ident.IdentityStructureError, match="composition.mode"):
        ident.format_css(profile, {})
