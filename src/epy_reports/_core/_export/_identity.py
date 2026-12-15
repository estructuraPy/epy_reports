"""Identity structure as CSS: faces, headings, tables, callouts, page format.

The owner of the identities (``epy_docs``) publishes a layout whose
STRUCTURE is as much data as its colours: how a heading is ruled, how a
table is lined and which font it is set in, how a callout is drawn, and
which composition a page format lays the body out in. This module only
translates that data into CSS; it carries no palette, no font and no
decoration of its own, and an unknown value raises a named error instead
of being guessed.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from epy_reports.epy_suite_connect._adapters.docs_bridge import FontFiles

__all__ = ["IdentityStructureError", "format_css", "structure_css"]

#: CSS vocabulary for the catalogue's face names and weight names.
_FACE_STYLES = {
    "regular": (400, "normal"),
    "bold": (700, "normal"),
    "italic": (400, "italic"),
    "bold_italic": (700, "italic"),
}
_WEIGHTS = {"regular": 400, "bold": 700}
_EMBEDDED_ROLES = ("heading", "body", "table", "code")
_LEVELS = ("h1", "h2", "h3", "h4")
_CALLOUT_KINDS = ("note", "tip", "warning", "important", "caution")
_CALLOUT_STYLES = ("box", "bar", "label")
_TABLE_RULES = ("booktabs", "horizontal", "grid")
_COMPOSITIONS = ("flow", "panels", "form")


class IdentityStructureError(ValueError):
    """An identity or page format declares a value this translation lacks."""


def _choice(value: Any, allowed: tuple[str, ...], where: str) -> str:
    """Return ``value`` when it is one of ``allowed``, else raise."""
    if value not in allowed:
        raise IdentityStructureError(
            f"{where}: expected one of {list(allowed)}, got {value!r}"
        )
    return str(value)


def _decl(selector: str, declarations: list[str]) -> str:
    """Return one CSS rule."""
    return f"{selector} {{ {'; '.join(declarations)}; }}"


def _face_rules(fonts: Mapping[str, FontFiles]) -> list[str]:
    """Return one ``@font-face`` per embedded face, each file once."""
    seen: set[tuple[str, str]] = set()
    rules: list[str] = []
    for role in _EMBEDDED_ROLES:
        font = fonts[role]
        for name, path in font.faces.items():
            key = (font.family, name)
            if key in seen:
                continue
            seen.add(key)
            weight, style = _FACE_STYLES[
                _choice(name, tuple(_FACE_STYLES), f"fonts.{role}.faces")
            ]
            rules.append(
                "@font-face { "
                f'font-family: "{font.family}"; '
                f'src: url("{path.as_uri()}"); '
                f"font-weight: {weight}; font-style: {style}; }}"
            )
    return rules


def _heading_rules(
    headings: Mapping[str, Any], colors: Mapping[str, str]
) -> list[str]:
    """Return the heading treatment: colour, weight, slant, align, rule."""
    rules: list[str] = []
    for index, level in enumerate(_LEVELS):
        spec = headings[level]
        decls = [
            "font-family: var(--font-family-headings)",
            f"color: {colors[spec['color']]}",
            f"font-weight: {_WEIGHTS[spec['weight']]}",
            f"font-style: {spec['style']}",
            f"text-align: {spec['align']}",
        ]
        pt = float(spec["rule_pt"])
        rule_color = colors[spec["rule_color"]]
        kind = _choice(
            spec["rule"],
            ("none", "below", "above", "double_below"),
            f"headings.{level}.rule",
        )
        if kind == "below":
            decls += [f"border-bottom: {pt:g}pt solid {rule_color}"]
        elif kind == "above":
            decls += [f"border-top: {pt:g}pt solid {rule_color}"]
        elif kind == "double_below":
            decls += [f"border-bottom: {pt * 3:g}pt double {rule_color}"]
        if kind != "none":
            decls += ["padding-bottom: 0.15em"]
        selector = f"h{index + 1}" if level != "h4" else "h4, h5, h6"
        rules.append(_decl(selector, decls))
        if spec["run_in"]:
            rules.append(
                _decl(selector, ["display: inline", "margin-right: 0.5em"])
            )
            rules.append(_decl(f"{selector} + p", ["display: inline"]))
    return rules


def _pen(spec: Any, colors: Mapping[str, str]) -> str:
    """Return a CSS border value for one pen (``none`` or a stroke)."""
    if spec == "none":
        return "none"
    pt, second = float(spec["pt"]), float(spec["second_pt"])
    color = colors[spec["color"]]
    if second:
        return f"{pt + 2 * second:g}pt double {color}"
    return f"{pt:g}pt solid {color}"


def _pens(
    tables: Mapping[str, Any], colors: Mapping[str, str]
) -> dict[str, str]:
    """Return the top/head/inner/bottom pens of a table style.

    An identity that declares ``ruling`` names every pen; otherwise the
    pens come from its ``rule_pt`` in the table-rule colour.
    """
    if "ruling" in tables:
        declared = tables["ruling"]["pens"]
        return {
            name: _pen(declared[name], colors)
            for name in ("top", "head", "inner", "bottom")
        }
    pt = tables["rule_pt"]
    ink = colors["table_rule"]
    outer = f"{float(pt['outer']):g}pt solid {ink}"
    inner = f"{float(pt['inner']):g}pt solid {ink}"
    head = float(pt["head"])
    return {
        "top": outer,
        "bottom": outer,
        "inner": inner,
        "head": f"{head:g}pt solid {ink}" if head else inner,
    }


def _table_rules(
    tables: Mapping[str, Any], colors: Mapping[str, str]
) -> list[str]:
    """Return the table style: rules, header, stripe, padding, font."""
    mode = _choice(tables["rules"], _TABLE_RULES, "tables.rules")
    head_style = _choice(
        tables["head_style"], ("fill", "rule"), "tables.head_style"
    )
    pens = _pens(tables, colors)
    pad = tables["cell_pad_pt"]
    rules = [
        _decl(
            "table, th, td",
            [
                "font-family: var(--font-family-table)",
                "color: " + colors["table_ink"],
            ],
        ),
        _decl(
            "table",
            [
                "border-collapse: collapse",
                f"border-top: {pens['top']}",
                f"border-bottom: {pens['bottom']}",
            ],
        ),
        _decl(
            "th, td",
            [f"padding: {float(pad['y']):g}pt {float(pad['x']):g}pt"],
        ),
    ]
    if mode == "grid":
        rules.append(_decl("th, td", [f"border: {pens['inner']}"]))
    else:
        rules.append(
            _decl("tbody tr + tr td", [f"border-top: {pens['inner']}"])
        )
    head = [
        f"font-weight: {_WEIGHTS[tables['head_weight']]}",
        f"border-bottom: {pens['head']}",
    ]
    if head_style == "fill":
        head += [
            f"background: {colors['table_head_fill']}",
            f"color: {colors['table_head_ink']}",
        ]
    rules.append(_decl("thead th", head))
    if tables["stripe"]:
        rules.append(
            _decl(
                "tbody tr:nth-child(even) td",
                [f"background: {colors['table_stripe']}"],
            )
        )
    return rules


def _callout_rules(callouts: Mapping[str, Any]) -> list[str]:
    """Return the callout drawing: box, bar or label, per kind."""
    style = _choice(callouts["style"], _CALLOUT_STYLES, "callouts.style")
    radius = float(callouts["radius_pt"])
    bar = float(callouts["bar_pt"])
    rules = [_decl(".callout", [f"border-radius: {radius:g}pt"])]
    for kind in _CALLOUT_KINDS:
        border = f"var(--callout-{kind}-border)"
        bg = f"var(--callout-{kind}-bg)"
        if style == "box":
            decls = [f"border: 1px solid {border}", f"background: {bg}"]
        elif style == "bar":
            decls = [
                "border: none",
                f"border-left: {bar:g}pt solid {border}",
                f"background: {bg}",
            ]
        else:
            decls = ["border: none", "background: none"]
        rules.append(_decl(f".callout.callout-{kind}", decls))
        rules.append(
            _decl(
                f".callout.callout-{kind} .callout-title",
                [f"color: {border}"],
            )
        )
    return rules


def structure_css(
    layout: Mapping[str, Any],
    fonts: Mapping[str, FontFiles],
    colors: Mapping[str, str],
) -> str:
    """Translate the structure of one identity into CSS rules.

    Args:
        layout: The identity as ``epy_docs`` publishes it.
        fonts: Its resolved font files by role.
        colors: Its palette as ``#RRGGBB`` by name (``series`` excluded).

    Returns:
        Font faces, heading treatment, table style and callout style.

    Raises:
        IdentityStructureError: Naming the key, when a value is one this
            translation does not know.
    """
    rules = [
        *_face_rules(fonts),
        *_heading_rules(layout["headings"], colors),
        *_table_rules(layout["tables"], colors),
        *_callout_rules(layout["callouts"]),
    ]
    return "\n".join(rules) + "\n"


def format_css(
    profile: Mapping[str, Any], colors: Mapping[str, str]
) -> str:
    """Translate one composed page format into CSS rules.

    Args:
        profile: The document profile as ``epy_docs`` publishes it.
        colors: The active identity's palette as ``#RRGGBB`` by name.

    Returns:
        Page margins plus the composition's body layout: columns, drop
        cap and pull quote (``flow``), bordered panels (``panels``) or
        the form's plain block flow (``form``).

    Raises:
        IdentityStructureError: When the composition mode is unknown.
    """
    comp = profile["composition"]
    mode = _choice(comp["mode"], _COMPOSITIONS, "composition.mode")
    margins = profile["page"]["margins_mm"]
    rules = [
        "@page { margin: "
        f"{margins['top']:g}mm {margins['outer']:g}mm "
        f"{margins['bottom']:g}mm {margins['inner']:g}mm; }}"
    ]
    if mode == "flow":
        section = comp["grid"]["sections"][0]
        rules.append(
            _decl(
                "body",
                [
                    f"column-count: {int(section['columns'])}",
                    f"column-gap: {float(section['gutter_mm']):g}mm",
                    f"column-rule: {float(section['rule_pt']):g}pt solid "
                    f"{colors[comp['grid']['rule_color']]}",
                ],
            )
        )
        rules.append(_decl("h1, h2", ["column-span: all"]))
        cap = comp["drop_cap"]
        rules.append(
            _decl(
                "h2 + p::first-letter",
                [
                    "float: left",
                    f"font-size: {int(cap['lines']) * 1.2:g}em",
                    "line-height: 0.8",
                    f"color: {colors[cap['color']]}",
                    "font-family: var(--font-family-headings)",
                    f"padding-right: {float(cap['gap_mm']):g}mm",
                ],
            )
        )
        quote = comp["pull_quote"]
        rules.append(
            _decl(
                "blockquote",
                [
                    "font-family: var(--font-family-headings)",
                    f"font-size: {float(quote['size_pt']):g}pt",
                    f"line-height: {float(quote['leading']):g}",
                    f"color: {colors[quote['color']]}",
                    f"border-top: {float(quote['rule_pt']):g}pt solid "
                    f"{colors[quote['rule_color']]}",
                    f"margin-left: {float(quote['indent_mm']):g}mm",
                ],
            )
        )
    elif mode == "panels":
        border = comp["border"]
        ink = colors[border["color"]]
        shadow = float(border["shadow_mm"])
        rules.append(
            _decl(
                "p, figure, pre",
                [
                    f"border: {float(border['pt']):g}pt solid {ink}",
                    f"background: {colors[border['fill']]}",
                    f"padding: {float(border['inset_mm']):g}mm",
                    f"box-shadow: {shadow:g}mm {shadow:g}mm 0 {ink}",
                    f"margin-bottom: {float(comp['row_gap_mm']):g}mm",
                ],
            )
        )
        narration = comp["narration"]
        rules.append(
            _decl(
                "blockquote",
                [
                    f"background: {colors[narration['fill']]}",
                    f"color: {colors[narration['ink']]}",
                    f"border: {float(narration['rule_pt']):g}pt solid "
                    f"{colors[narration['ink']]}",
                    f"padding: {float(narration['pad_mm']):g}mm",
                    f"font-size: {float(narration['size_pt']):g}pt",
                ],
            )
        )
    return "\n".join(rules) + "\n"
