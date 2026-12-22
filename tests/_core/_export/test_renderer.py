"""Tests for ``epy_reports._core._export._renderer``."""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import plotly.graph_objects as go
import pytest
from epy_export.epy_suite_connect import expand_plotly
from PySide6.QtWidgets import QApplication

from epy_reports import figure_to_markdown
from epy_reports._core import _i18n
from epy_reports._core._export import _renderer as renderer
from epy_reports._core._export._renderer import (
    CSL_STYLES,
    DEFAULT_CSL_STYLE,
    DEFAULT_PAGE_SIZE,
    PAGE_SIZES,
    _citation_options,
    _effective_lang,
    _resolve_crossrefs,
    _resolve_csl,
    build_equation_list_html,
    build_figure_list_html,
    build_table_list_html,
    build_toc_html,
    collect_headings,
    collect_index_entries,
    export_docx,
    inject_page_numbers,
    normalize_page_size,
    page_size_dimensions,
    render_markdown,
)
from epy_reports.epy_suite_connect._adapters.docs_bridge import docx_reference

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def resolve(source: str, lang: str = "en") -> str:
    return _resolve_crossrefs(source, lang=lang)


# ---------------------------------------------------------------------------
# Single figure: caption prefix + reference replacement
# ---------------------------------------------------------------------------


def test_single_figure_caption_and_ref():
    src = (
        "![Capacity curve](cap.png){#fig-capacity}\n\n"
        "See @fig-capacity for details.\n"
    )
    out = resolve(src)
    assert "Figure 1: Capacity curve" in out
    assert "[Figure 1](#fig-capacity)" in out
    assert "@fig-capacity" not in out


# ---------------------------------------------------------------------------
# Independent counters: fig and tbl both start at 1
# ---------------------------------------------------------------------------


def test_independent_counters():
    src = (
        "![A fig](a.png){#fig-alpha}\n\n"
        ": A table {#tbl-beta}\n\n"
        "Ref @fig-alpha and @tbl-beta.\n"
    )
    out = resolve(src)
    assert "[Figure 1](#fig-alpha)" in out
    assert "[Table 1](#tbl-beta)" in out


# ---------------------------------------------------------------------------
# Two figures — numbered in document order
# ---------------------------------------------------------------------------


def test_two_figures_ordered():
    src = (
        "![First](a.png){#fig-one}\n\n"
        "![Second](b.png){#fig-two}\n\n"
        "@fig-one then @fig-two.\n"
    )
    out = resolve(src)
    assert "Figure 1: First" in out
    assert "Figure 2: Second" in out
    assert "[Figure 1](#fig-one)" in out
    assert "[Figure 2](#fig-two)" in out


# ---------------------------------------------------------------------------
# Spanish localisation
# ---------------------------------------------------------------------------


def test_spanish_lang():
    src = (
        "![Gráfica](g.png){#fig-g}\n\n"
        ": Resultados {#tbl-r}\n\n"
        "$$\nE=mc^2\n$$ {#eq-e}\n\n"
        "## Intro {#sec-intro}\n\n"
        "@fig-g, @tbl-r, @eq-e, @sec-intro.\n"
    )
    out = resolve(src, lang="es")
    assert "Figura 1" in out
    assert "Tabla 1" in out
    assert "Ecuación 1" in out
    assert "[Sección 1](#sec-intro)" in out


# ---------------------------------------------------------------------------
# Language resolution: front matter wins; the app language is the fallback
# (regression: numbering stayed English in preview/exports when the document
# declared no lang: even though the whole UI ran in Spanish).
# ---------------------------------------------------------------------------


def test_effective_lang_front_matter_wins():
    _i18n.set_language("es")
    try:
        assert _effective_lang({"lang": "en"}) == "en"
    finally:
        _i18n.set_language("en")


def test_effective_lang_falls_back_to_app_language():
    _i18n.set_language("es")
    try:
        assert _effective_lang({}) == "es"
    finally:
        _i18n.set_language("en")


def test_effective_lang_defaults_to_english():
    assert _effective_lang({}) == "en"


def test_render_markdown_numbering_follows_app_language():
    src = "![Grafica](g.png){#fig-g}\n\nVer @fig-g.\n"
    _i18n.set_language("es")
    try:
        html = render_markdown(src)
    finally:
        _i18n.set_language("en")
    assert "Figura 1" in html
    assert "Figure 1" not in html


def test_render_markdown_front_matter_lang_overrides_app():
    src = (
        "---\nlang: en\n---\n\n"
        "![Cap](g.png){#fig-g}\n\nSee @fig-g.\n"
    )
    _i18n.set_language("es")
    try:
        html = render_markdown(src)
    finally:
        _i18n.set_language("en")
    assert "Figure 1" in html


# ---------------------------------------------------------------------------
# Real citation @navarro2020 must NOT be touched
# ---------------------------------------------------------------------------


def test_real_citation_untouched():
    src = (
        "![Fig](f.png){#fig-f}\n\n"
        "See @navarro2020 and @fig-f.\n"
    )
    out = resolve(src)
    assert "@navarro2020" in out
    assert "[Figure 1](#fig-f)" in out


# ---------------------------------------------------------------------------
# Unknown label — left raw
# ---------------------------------------------------------------------------


def test_unknown_ref_left_raw():
    src = "Refer to @fig-missing for the diagram.\n"
    out = resolve(src)
    assert "@fig-missing" in out


# ---------------------------------------------------------------------------
# Content inside fenced code block is NOT transformed
# ---------------------------------------------------------------------------


def test_fenced_code_block_untouched():
    src = (
        "![Cap](img.png){#fig-real}\n\n"
        "```\n"
        "@fig-real should not be replaced\n"
        "![Alt](x.png){#fig-inside}\n"
        "```\n\n"
        "@fig-real outside.\n"
    )
    out = resolve(src)
    # Inside the fence — must stay verbatim.
    assert "@fig-real should not be replaced" in out
    assert "![Alt](x.png){#fig-inside}" in out
    # Outside the fence — must be replaced.
    assert "[Figure 1](#fig-real)" in out


# ---------------------------------------------------------------------------
# Inline code span is NOT transformed
# ---------------------------------------------------------------------------


def test_inline_code_span_untouched():
    src = (
        "![Cap](img.png){#fig-ic}\n\n"
        "Use `@fig-ic` as a literal, but see @fig-ic in prose.\n"
    )
    out = resolve(src)
    assert "`@fig-ic`" in out
    assert "[Figure 1](#fig-ic)" in out


# ---------------------------------------------------------------------------
# Equation: \tag{N} injected, reference resolved
# ---------------------------------------------------------------------------


def test_equation_tag_and_ref():
    src = (
        "$$\n"
        "E = mc^2\n"
        "$$ {#eq-einstein}\n\n"
        "From @eq-einstein we get energy.\n"
    )
    out = resolve(src)
    assert r"\tag{1}" in out
    assert "[Equation 1](#eq-einstein)" in out
    assert "@eq-einstein" not in out


def test_equation_no_double_tag():
    """A line already containing \\tag{ is left unchanged."""
    src = (
        "$$\n"
        r"E = mc^2 \tag{1}"
        "\n$$ {#eq-e2}\n\n"
        "@eq-e2.\n"
    )
    out = resolve(src)
    # \tag{1} already present — must not become \tag{1} \tag{1}
    assert out.count(r"\tag{") == 1


def test_equation_emits_anchor_span():
    """The closing line must emit a bracketed-span anchor.

    Without it the label leaks as visible prose and prose references
    like [Equation 1](#eq-x) target a non-existent element.
    """
    src = (
        "$$\nE = mc^2\n$$ {#eq-einstein}\n\n"
        "@eq-einstein.\n"
    )
    out = resolve(src)
    assert "[]{#eq-einstein}" in out


def test_render_markdown_equation_anchor_exists():
    """End-to-end: the rendered HTML must contain id=\"eq-x\"."""
    src = (
        "---\ntitle: Test\n---\n\n"
        "$$\nE = mc^2\n$$ {#eq-einstein}\n\n"
        "From @eq-einstein the energy follows.\n"
    )
    html = render_markdown(src)
    assert 'id="eq-einstein"' in html
    assert "{#eq-einstein}" not in html
    assert '<a href="#eq-einstein">Equation 1</a>' in html


# ---------------------------------------------------------------------------
# Reference BEFORE its definition still resolves (PASS A scans all first)
# ---------------------------------------------------------------------------


def test_ref_before_definition():
    src = (
        "See @fig-late for details.\n\n"
        "![Late figure](late.png){#fig-late}\n"
    )
    out = resolve(src)
    assert "[Figure 1](#fig-late)" in out
    assert "@fig-late" not in out


# ---------------------------------------------------------------------------
# Idempotent-ish: already-prefixed caption not double-prefixed
# ---------------------------------------------------------------------------


def test_no_double_prefix():
    src = (
        "![Figure 1: Already done](f.png){#fig-done}\n\n"
        "@fig-done.\n"
    )
    # First call — caption already has the prefix; should not add another.
    out = resolve(src)
    # Must not produce "Figure 1: Figure 1:" or similar.
    assert "Figure 1: Figure 1:" not in out


# ---------------------------------------------------------------------------
# Section reference
# ---------------------------------------------------------------------------


def test_section_ref():
    src = (
        "## Introduction {#sec-intro}\n\n"
        "As discussed in @sec-intro.\n"
    )
    out = resolve(src)
    assert "[Section 1](#sec-intro)" in out
    assert "@sec-intro" not in out


# ---------------------------------------------------------------------------
# Integration: render_markdown produces HTML with "Figure 1", no raw ref
# ---------------------------------------------------------------------------


def test_render_markdown_integration():
    """The real engine must resolve the cross-reference."""
    src = (
        "---\n"
        "title: Test\n"
        "---\n\n"
        "![A test figure](noexist.png){#fig-test}\n\n"
        "See @fig-test above.\n"
    )
    html = render_markdown(src)
    assert "Figure 1" in html
    assert "@fig-test" not in html


# ---------------------------------------------------------------------------
# Standalone colon figure caption (`: CAP {#fig-x}`) — the non-image figure
# form used by interactive plotly fences and raw-HTML figures.
# ---------------------------------------------------------------------------


def test_colon_figure_caption_numbered_with_anchor():
    src = (
        "```{.plotly fallback=figs/a.png}\n{}\n```\n\n"
        ": Wind force per floor. {#fig-wind}\n\n"
        "See @fig-wind.\n"
    )
    out = resolve(src)
    assert "*Figure 1: Wind force per floor.* []{#fig-wind}" in out
    assert "[Figure 1](#fig-wind)" in out


def test_colon_figure_and_image_share_numbering():
    src = (
        "![First](a.png){#fig-a}\n\n"
        ": Second, interactive. {#fig-b}\n\n"
        "@fig-a and @fig-b.\n"
    )
    out = resolve(src)
    assert "Figure 1: First" in out
    assert "*Figure 2: Second, interactive.*" in out
    assert "[Figure 2](#fig-b)" in out


# ---------------------------------------------------------------------------
# Orphan figure attrs in prose scrub to invisible anchors (the
# "{#fig-x} leaked into the caption" defect).
# ---------------------------------------------------------------------------


def test_orphan_fig_attr_becomes_anchor():
    src = (
        "**Figure.** Hand-written caption paragraph. {#fig-orphan}\n\n"
        "See @fig-orphan.\n"
    )
    out = resolve(src)
    assert "[]{#fig-orphan}" in out
    assert "caption paragraph. {#fig-orphan}" not in out
    assert "[Figure 1](#fig-orphan)" in out


def test_image_attached_fig_attr_not_scrubbed():
    src = "![Cap](p.png){#fig-keep}\n"
    out = resolve(src)
    assert "){#fig-keep}" in out


def test_table_caption_attr_becomes_anchor():
    src = ": A table caption {#tbl-t}\n"
    out = resolve(src)
    assert "Table 1: A table caption []{#tbl-t}" in out
    assert "caption {#tbl-t}" not in out


# ---------------------------------------------------------------------------
# Definition-site guards: what if the numbering pass and the per-kind
# caption-rewrite regexes ever disagreed about a label? Every one of the
# five definition-site closures (_prefix_fig, _prefix_figline, _tag_eq,
# _scrub_orphan_fig, _prefix_tbl) checks `numbers.get(label)` itself and
# leaves the line untouched when it comes back None. No single
# well-formed document can trigger this today -- _XREF_DEF_RE and the
# five caption regexes agree on the same label shapes -- but the guards
# are real code with a real contract (a definition line is left exactly
# as written rather than crashing with a KeyError on `words[kind]`), so
# monkeypatching _number_labels to "forget everything" exercises all
# five deterministically.
# ---------------------------------------------------------------------------


def test_definition_site_guards_when_numbering_disagrees(monkeypatch):
    from epy_reports._core._export import _renderer as renderer

    monkeypatch.setattr(renderer, "_number_labels", lambda source: {})
    src = (
        "![Cap](img.png){#fig-a}\n\n"
        ": A figure caption. {#fig-b}\n\n"
        "**Figure.** orphan caption text. {#fig-c}\n\n"
        ": A table caption. {#tbl-d}\n\n"
        "$$\nE=mc^2\n$$ {#eq-e}\n"
    )
    out = resolve(src)
    assert "![Cap](img.png){#fig-a}" in out
    assert ": A figure caption. {#fig-b}" in out
    assert "orphan caption text. {#fig-c}" in out
    assert ": A table caption. {#tbl-d}" in out
    assert r"\tag{" not in out
    assert "$$ {#eq-e}" in out


def test_unlabeled_equation_block_toggles_state_closed():
    """A $$...$$ block with no {#eq-x} label still closes in_eq_block.

    Most equations in a real document carry no cross-ref label at all;
    a LATER labeled equation must still number correctly, proving the
    unlabeled block's state did not leak forward.
    """
    src = (
        "$$\nx = y\n$$\n\n"
        "$$\nE = mc^2\n$$ {#eq-e}\n\n"
        "@eq-e.\n"
    )
    out = resolve(src)
    assert r"\tag{1}" in out
    assert "[Equation 1](#eq-e)" in out


def test_default_resolves_to_ieee():
    path = _resolve_csl(None, None)
    assert path is not None
    assert path.name == "csl_ieee.csl"


def test_empty_string_resolves_to_ieee():
    path = _resolve_csl("", None)
    assert path is not None
    assert path.name == "csl_ieee.csl"


@pytest.mark.parametrize("key,expected", [
    ("ieee", "csl_ieee.csl"),
    ("apa", "csl_apa.csl"),
    ("chicago", "csl_chicago_author_date.csl"),
])
def test_short_names_resolve_to_bundled(key, expected):
    path = _resolve_csl(key, None)
    assert path is not None
    assert path.name == expected


def test_short_name_is_case_insensitive():
    assert _resolve_csl("IEEE", None) == _resolve_csl("ieee", None)
    assert _resolve_csl("Apa", None) == _resolve_csl("apa", None)


def test_unknown_short_name_falls_through_to_path():
    # Not a known key and not an existing path → None (caller skips --csl)
    assert _resolve_csl("unknown-style", None) is None


def test_custom_path_resolves_when_present(tmp_path: Path):
    custom = tmp_path / "custom.csl"
    custom.write_text("<style/>", encoding="utf-8")
    path = _resolve_csl(str(custom), tmp_path)
    assert path is not None
    assert path.resolve() == custom.resolve()


def test_relative_path_resolves_against_base_dir(tmp_path: Path):
    custom = tmp_path / "local.csl"
    custom.write_text("<style/>", encoding="utf-8")
    path = _resolve_csl("local.csl", tmp_path)
    assert path is not None
    assert path.name == "local.csl"


def test_base_styles_registered():
    # The CSL catalog grows over time (ASCE, Vancouver, Nature, ...); the
    # three base styles must always stay registered.
    assert {"ieee", "apa", "chicago"} <= set(CSL_STYLES)


def test_default_is_ieee():
    assert DEFAULT_CSL_STYLE == "ieee"


def test_citation_options_inject_the_default_style(tmp_path: Path):
    bib = tmp_path / "refs.bib"
    bib.write_text("@misc{a, title={t}}\n", encoding="utf-8")
    bibliography, csl = _citation_options(
        {"bibliography": "refs.bib"}, tmp_path
    )
    assert bibliography == bib.resolve() or bibliography == bib
    assert csl == "ieee", "the default IEEE style must be injected"


def test_citation_options_respect_yaml_csl(tmp_path: Path):
    bib = tmp_path / "refs.bib"
    bib.write_text("@misc{a, title={t}}\n", encoding="utf-8")
    _, csl = _citation_options(
        {"bibliography": "refs.bib", "csl": "apa"}, tmp_path
    )
    assert csl == "apa"
    _, csl = _citation_options(
        {"bibliography": "refs.bib", "csl": "chicago"}, tmp_path
    )
    assert csl == "chicago-author-date"


def test_citation_options_pass_a_custom_csl_as_a_path(tmp_path: Path):
    bib = tmp_path / "refs.bib"
    bib.write_text("@misc{a, title={t}}\n", encoding="utf-8")
    custom = tmp_path / "house.csl"
    custom.write_text("<style/>", encoding="utf-8")
    _, csl = _citation_options(
        {"bibliography": "refs.bib", "csl": "house.csl"}, tmp_path
    )
    assert csl == custom.resolve() or csl == custom


def test_citation_options_unresolved_csl_uses_the_engine_default(
    tmp_path: Path,
):
    bib = tmp_path / "refs.bib"
    bib.write_text("@misc{a, title={t}}\n", encoding="utf-8")
    bibliography, csl = _citation_options(
        {"bibliography": "refs.bib", "csl": "no-such-style"}, tmp_path
    )
    assert bibliography is not None
    assert csl is None


def test_no_bibliography_no_options(tmp_path: Path):
    assert _citation_options({}, tmp_path) == (None, None)


def test_figure_numbering_and_caption():
    src = (
        "![First fig](a.png){#fig-one}\n\n"
        "![Second fig](b.png){#fig-two}\n"
    )
    entries = collect_index_entries(src)
    assert entries["fig"] == [
        (1, "First fig", "fig-one"),
        (2, "Second fig", "fig-two"),
    ]


def test_table_and_equation_numbering():
    src = (
        ": A table {#tbl-a}\n\n"
        ": Another table {#tbl-b}\n\n"
        "$$\nE=mc^2\n$$ {#eq-e}\n"
    )
    entries = collect_index_entries(src)
    assert entries["tbl"] == [
        (1, "A table", "tbl-a"),
        (2, "Another table", "tbl-b"),
    ]
    assert entries["eq"] == [(1, "eq-e")]


def test_labels_inside_code_are_ignored():
    src = (
        "![Real](r.png){#fig-real}\n\n"
        "```\n"
        "![Fake](f.png){#fig-fake}\n"
        ": Fake table {#tbl-fake}\n"
        "```\n"
    )
    entries = collect_index_entries(src)
    assert entries["fig"] == [(1, "Real", "fig-real")]
    assert entries["tbl"] == []


def test_caption_prefix_stripped():
    """A caption already prefixed by the resolver is shown bare."""
    src = "![Figure 1: My cap](a.png){#fig-x}\n"
    entries = collect_index_entries(src)
    assert entries["fig"] == [(1, "My cap", "fig-x")]


def test_explicit_heading_id_kept():
    src = "## Intro {#sec-intro}\n\n### Detail\n"
    headings = collect_headings(src)
    assert headings[0] == (2, "Intro", "sec-intro")
    # Bare heading gets a generated id.
    assert headings[1][0] == 3
    assert headings[1][1] == "Detail"
    assert headings[1][2].startswith("toc-h-")


def test_headings_inside_code_ignored():
    src = "# Title\n\n```\n# Not a heading\n```\n"
    headings = collect_headings(src)
    assert len(headings) == 1
    assert headings[0][1] == "Title"


def test_render_markdown_toc_and_lof():
    src = (
        "---\ntitle: T\n---\n\n"
        "[[toc]]\n\n"
        "[[lof]]\n\n"
        "# Section A\n\n"
        "![A figure](a.png){#fig-a}\n\n"
        "See @fig-a.\n"
    )
    html = render_markdown(src)
    assert '<nav class="toc">' in html
    assert '<nav class="list-of-figures">' in html
    # TOC link resolves to the injected heading id.
    assert 'href="#toc-h-1"' in html
    # Figure list links to the figure label.
    assert 'href="#fig-a"' in html
    assert "Figure 1" in html
    # No leftover raw markers.
    assert "[[toc]]" not in html
    assert "[[lof]]" not in html


def test_render_markdown_empty_marker_collapses():
    """A list marker with no entries renders to nothing, not an error."""
    src = "---\ntitle: T\n---\n\n[[loe]]\n\nNo equations here.\n"
    html = render_markdown(src)
    assert '<nav class="list-of-equations">' not in html
    assert "[[loe]]" not in html


def test_pagebreak_marker_renders_div():
    src = (
        "---\ntitle: T\n---\n\n"
        "First page.\n\n"
        "[[pagebreak]]\n\n"
        "Second page.\n"
    )
    html = render_markdown(src)
    assert '<div class="page-break"></div>' in html
    assert "[[pagebreak]]" not in html


def test_pagebreak_case_insensitive_and_spaced():
    src = "---\ntitle: T\n---\n\n[[ PageBreak ]]\n"
    html = render_markdown(src)
    assert '<div class="page-break"></div>' in html


def test_pagebreak_inside_code_block_untouched():
    src = (
        "---\ntitle: T\n---\n\n"
        "```\n[[pagebreak]]\n```\n"
    )
    html = render_markdown(src)
    # The literal marker survives inside the code block.
    assert "[[pagebreak]]" in html


_SRC = "# Title\n\nBody paragraph.\n"


def test_paged_marks_body_and_wraps_content():
    """``paged=True`` yields a paged body and a content wrapper.

    The body also always carries a page-size class (default Letter).
    """
    html = render_markdown(_SRC, paged=True)
    assert '<body class="paged size-letter">' in html
    assert '<main class="doc-content">' in html


def test_default_is_not_paged_but_still_wrapped():
    """The default render is not paged but keeps the wrapper.

    The page-size class is always emitted, so the default body is
    ``<body class="size-letter">`` (no ``paged``).
    """
    html = render_markdown(_SRC)
    assert "paged" not in html.split("<body", 1)[1].split(">", 1)[0]
    assert '<body class="size-letter">' in html
    assert '<main class="doc-content">' in html


def test_paged_false_explicit_matches_default():
    """An explicit ``paged=False`` behaves like the default."""
    html = render_markdown(_SRC, paged=False)
    assert "paged" not in html.split("<body", 1)[1].split(">", 1)[0]
    assert '<body class="size-letter">' in html
    assert '<main class="doc-content">' in html


_app: QApplication | None = None


@pytest.fixture(scope="module")
def qapp():
    """A QApplication is needed for QSvgRenderer/QImage/QPainter -- this
    file's other tests are pure string logic with no Qt fixture of their
    own, so it is not guaranteed one already exists when these run."""
    global _app
    if _app is None:
        _instance = QApplication.instance()
        _app = (
            _instance
            if isinstance(_instance, QApplication)
            else QApplication([])
        )
    return _app


# ---------------------------------------------------------------------------
# render_markdown emits the size class on the body
# ---------------------------------------------------------------------------

def test_paged_letter_emits_size_class():
    """``page_size='letter'`` yields ``paged size-letter`` body class."""
    html = render_markdown(_SRC, paged=True, page_size="letter")
    assert '<body class="paged size-letter">' in html


def test_paged_a4_emits_size_class():
    """``page_size='a4'`` yields a ``size-a4`` body class."""
    html = render_markdown(_SRC, paged=True, page_size="a4")
    assert '<body class="paged size-a4">' in html


def test_paged_unknown_falls_back_to_letter():
    """An unknown page size normalizes to ``size-letter``."""
    html = render_markdown(_SRC, paged=True, page_size="tabloid")
    assert '<body class="paged size-letter">' in html


def test_default_page_size_is_letter():
    """Missing ``page_size`` defaults to ``size-letter``."""
    html = render_markdown(_SRC, paged=True)
    assert '<body class="paged size-letter">' in html


def test_size_class_emitted_even_when_not_paged():
    """The size class is always present, even without paged mode."""
    html = render_markdown(_SRC, page_size="legal")
    assert '<body class="size-legal">' in html
    assert "paged" not in html.split("<body", 1)[1].split(">", 1)[0]


# ---------------------------------------------------------------------------
# normalizer / dimension lookup
# ---------------------------------------------------------------------------

def test_normalize_defaults_to_letter():
    """Missing / empty values normalize to the Letter default."""
    assert normalize_page_size(None) == "letter"
    assert normalize_page_size("") == "letter"
    assert DEFAULT_PAGE_SIZE == "letter"


def test_normalize_is_case_insensitive():
    """Case and surrounding whitespace are ignored."""
    assert normalize_page_size("  A4 ") == "a4"
    assert normalize_page_size("LEGAL") == "legal"


def test_normalize_junk_falls_back_to_letter():
    """Unknown values fall back to Letter."""
    assert normalize_page_size("tabloid") == "letter"


def test_dimension_lookup():
    """Each key maps to its correct ``(width_mm, height_mm)``."""
    assert page_size_dimensions("letter") == (215.9, 279.4)
    assert page_size_dimensions("a4") == (210.0, 297.0)
    assert page_size_dimensions("legal") == (215.9, 355.6)
    assert page_size_dimensions("junk") == PAGE_SIZES["letter"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SAMPLE_MD = (
    "# Test document\n\n"
    "Some **bold** text and a table:\n\n"
    "| Column A | Column B |\n"
    "| --- | --- |\n"
    "| 1 | 2 |\n"
)


def _capture_docx(
    md: str,
    ref: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Run export_docx with a recording engine and return its arguments."""
    captured: list[dict[str, Any]] = []

    def fake_convert(source, target, **options):
        captured.append({"source": source, "target": target, **options})

    with patch.object(renderer, "markdown_to_docx", fake_convert), patch(
        "epy_reports._core._export._docx_page.apply_page_size",
    ):
        export_docx(
            md,
            Path("/fake/out.docx"),
            base_dir=base_dir,
            reference_doc=ref,
        )

    assert len(captured) == 1
    return captured[0]


# ---------------------------------------------------------------------------
# Unit tests — reference_doc wiring
# ---------------------------------------------------------------------------


def test_reference_doc_passed_when_file_exists(tmp_path: Path):
    """The reference document is handed to the engine when it exists."""
    ref = tmp_path / "template.docx"
    ref.write_bytes(b"PK\x03\x04")  # minimal non-empty file

    assert _capture_docx(SAMPLE_MD, ref)["reference_doc"] == ref


def test_reference_doc_omitted_when_none():
    """No reference document is passed when reference_doc is None."""
    assert _capture_docx(SAMPLE_MD, None)["reference_doc"] is None


def test_reference_doc_omitted_when_file_missing(tmp_path: Path):
    """No reference document is passed when the path does not exist."""
    ghost = tmp_path / "nonexistent.docx"
    assert _capture_docx(SAMPLE_MD, ghost)["reference_doc"] is None


def test_front_matter_reaches_the_document_properties():
    """title/subtitle/author/date become the engine's metadata."""
    options = _capture_docx(
        "---\ntitle: T\nsubtitle: S\nauthor: A\ndate: D\n---\n\nBody.\n"
    )
    assert options["metadata"] == {
        "title": "T", "subtitle": "S", "author": "A", "date": "D",
    }
    assert "---" not in options["source"]


def test_numbered_equations_reach_word_without_a_literal_tag(
    tmp_path: Path,
):
    """A real export turns ``\\tag`` into clean Word math."""
    out = tmp_path / "eq.docx"
    export_docx("$$x = 1$$ {#eq-a}\n\nSee @eq-a.\n", out)
    with zipfile.ZipFile(out) as package:
        body = package.read("word/document.xml").decode("utf-8")
    assert "<m:oMath" in body
    assert "\\tag" not in body


# ---------------------------------------------------------------------------
# Plotly fences — stripped to a fallback image or a note before conversion.
# ---------------------------------------------------------------------------


def _capture_source(md: str) -> str:
    """Run export_docx with a recording engine and return the source text."""
    return str(_capture_docx(md)["source"])


def test_export_docx_strips_plotly_fence_to_fallback_image():
    """A plotly fence with fallback= becomes a plain image first."""
    md = (
        "# Report\n\n"
        "```{.plotly fallback=figs/drift.png}\n"
        '{"data": [], "layout": {}}\n'
        "```\n"
    )
    source = _capture_source(md)
    assert "![](figs/drift.png)" in source
    assert "epy-plotly" not in source
    assert "```{.plotly" not in source


def test_export_docx_strips_plotly_fence_without_fallback_to_note():
    """A fallback-less plotly fence becomes a note paragraph first."""
    md = "# Report\n\n```plotly\n" '{"data": [], "layout": {}}\n' "```\n"
    source = _capture_source(md)
    assert "Interactive figure" in source
    assert "epy-plotly" not in source


# ---------------------------------------------------------------------------
# Integration test — real conversion with the corporate template
# ---------------------------------------------------------------------------


def test_real_export_corporate_template(tmp_path: Path):
    """The real engine + corporate reference keeps the theme styles."""
    # The reference_docx templates are committed package data, so a
    # missing one is a packaging defect that must fail here, not be
    # skipped past.
    ref_path = docx_reference("corporate")
    assert ref_path is not None
    out = tmp_path / "out_corporate.docx"
    export_docx(SAMPLE_MD, out, reference_doc=ref_path)

    assert out.exists(), "Output .docx was not created"
    # The clean, theme-styled reference embeds the named styles but no logo
    # image (the old ANM-branded template bloated the file past 50 KB with an
    # embedded PNG). A styled export still lands well above the no-reference
    # baseline; assert the reference's styles actually came through.
    size = out.stat().st_size
    assert size > 12_000, (
        f"Output .docx is only {size} bytes — expected the reference "
        "template's styles to be embedded"
    )
    with zipfile.ZipFile(out) as zf:
        styles = zf.read("word/styles.xml").decode("utf-8", "ignore")
    assert "heading 1" in styles.lower(), (
        "reference heading styles were not embedded"
    )


def test_real_export_no_reference(tmp_path: Path):
    """A real export without reference_doc still works."""
    out = tmp_path / "out_plain.docx"
    export_docx(SAMPLE_MD, out)
    assert out.exists()
    assert out.stat().st_size > 1_000


# ---------------------------------------------------------------------------
# inject_page_numbers
# ---------------------------------------------------------------------------


def test_inject_page_numbers_fills_a_known_anchor():
    html = '<span class="page-num" data-ref="fig-a"></span>'
    out = inject_page_numbers(html, {"fig-a": 5})
    assert out == '<span class="page-num" data-ref="fig-a">5</span>'


def test_inject_page_numbers_leaves_unknown_anchor_untouched():
    """A placeholder whose anchor never made it into the PDF is left as-is."""
    html = '<span class="page-num" data-ref="fig-ghost"></span>'
    out = inject_page_numbers(html, {"fig-a": 5})
    assert out == html


def test_inject_page_numbers_applies_offset():
    """The offset (front-matter page count) is subtracted from the page."""
    html = '<span class="page-num" data-ref="fig-a"></span>'
    out = inject_page_numbers(html, {"fig-a": 5}, offset=2)
    assert '>3<' in out


# ---------------------------------------------------------------------------
# _resolve_csl: the owner of the styles must be reachable
# ---------------------------------------------------------------------------


def test_resolve_csl_refuses_by_name_when_epy_docs_is_unreachable(monkeypatch):
    """A short name needs ePy Docs; without it the call refuses."""
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    def _absent(module: str, *, why: str) -> object:
        raise docs_bridge.BridgeUnavailableError(f"{why} needs {module}")

    monkeypatch.setattr(docs_bridge, "load_backend", _absent)
    with pytest.raises(docs_bridge.BridgeUnavailableError, match="epy_docs"):
        renderer._resolve_csl("ieee", None)


# ---------------------------------------------------------------------------
# _citation_options: a declared bibliography that is not on disk
# ---------------------------------------------------------------------------


def test_citation_options_missing_file_returns_nothing(tmp_path):
    assert renderer._citation_options(
        {"bibliography": "missing.bib"}, tmp_path
    ) == (None, None)


# ---------------------------------------------------------------------------
# _expand_quarto_callouts: titled vs. bare callout rewriting
# ---------------------------------------------------------------------------


def test_expand_quarto_callouts_with_title():
    src = '::: {.callout-note title="Heads up"}\nBody.\n:::\n'
    out = renderer._expand_quarto_callouts(src)
    assert '.callout .callout-note .callout-titled' in out
    assert '::: {.callout-title}' in out
    assert "Heads up" in out


def test_expand_quarto_callouts_without_title():
    src = "::: {.callout-note}\nBody.\n:::\n"
    out = renderer._expand_quarto_callouts(src)
    assert out.splitlines()[0] == "::: {.callout .callout-note}"
    assert "callout-titled" not in out


# ---------------------------------------------------------------------------
# _wrap_wide_tables
# ---------------------------------------------------------------------------


def test_wrap_wide_tables_wraps_a_table():
    body = "<p>Intro</p><table><tr><td>1</td></tr></table><p>End</p>"
    out = renderer._wrap_wide_tables(body)
    assert '<div class="table-wrap"><table>' in out
    assert "</table></div>" in out


def test_wrap_wide_tables_is_idempotent():
    """A table already inside a .table-wrap is not wrapped a second time."""
    body = '<div class="table-wrap"><table><tr><td>1</td></tr></table></div>'
    out = renderer._wrap_wide_tables(body)
    assert out == body
    assert out.count("table-wrap") == 1


# ---------------------------------------------------------------------------
# build_equation_list_html: non-empty entries
# ---------------------------------------------------------------------------


def test_build_equation_list_html_renders_entries():
    html = build_equation_list_html([(1, "eq-a"), (2, "eq-b")])
    assert '<nav class="list-of-equations">' in html
    assert 'href="#eq-a"' in html
    assert "Equation 1" in html
    assert 'href="#eq-b"' in html
    assert "Equation 2" in html


def test_render_markdown_loe_with_entries():
    """End-to-end: [[loe]] with a real labeled equation renders a list."""
    src = (
        "---\ntitle: T\n---\n\n"
        "[[loe]]\n\n"
        "$$\nE=mc^2\n$$ {#eq-e}\n\n"
        "See @eq-e.\n"
    )
    html = renderer.render_markdown(src)
    assert '<nav class="list-of-equations">' in html
    assert 'href="#eq-e"' in html


# ---------------------------------------------------------------------------
# collect_index_entries: duplicate labels and the standalone fig caption
# ---------------------------------------------------------------------------


def test_duplicate_figure_label_counted_once():
    src = (
        "![First](a.png){#fig-dup}\n\n"
        "![Reused label](b.png){#fig-dup}\n"
    )
    entries = collect_index_entries(src)
    assert entries["fig"] == [(1, "First", "fig-dup")]


def test_duplicate_equation_label_counted_once():
    src = (
        "$$\nx=1\n$$ {#eq-dup}\n\n"
        "$$\ny=2\n$$ {#eq-dup}\n"
    )
    entries = collect_index_entries(src)
    assert entries["eq"] == [(1, "eq-dup")]


def test_standalone_figure_caption_line_collected():
    """A `: CAP {#fig-x}` figure (not a markdown image) is indexed too."""
    src = "```{.plotly}\n{}\n```\n\n: Interactive plot. {#fig-plot}\n"
    entries = collect_index_entries(src)
    assert entries["fig"] == [(1, "Interactive plot.", "fig-plot")]


def test_standalone_figure_caption_line_duplicate_is_skipped():
    """The same fig label already seen via an image is not indexed twice."""
    src = (
        "![Cap](a.png){#fig-a}\n\n"
        ": Second write of the same label. {#fig-a}\n"
    )
    entries = collect_index_entries(src)
    assert entries["fig"] == [(1, "Cap", "fig-a")]


# ---------------------------------------------------------------------------
# collect_headings: existing attrs merged with the generated id
# ---------------------------------------------------------------------------


def test_bare_heading_with_existing_class_gets_id_merged_in():
    src = "## Appendix {.unnumbered}\n"
    headings = collect_headings(src)
    assert len(headings) == 1
    level, text, anchor = headings[0]
    assert level == 2
    assert text == "Appendix"
    assert anchor.startswith("toc-h-")
    # The generated id and the existing class survive together in the
    # rewritten source (inject_heading_ids drives the same scan).
    injected = renderer.inject_heading_ids(src)
    assert ".unnumbered" in injected
    assert f"#{anchor}" in injected
    assert injected.count("{") == 1  # merged into ONE attribute block


# ---------------------------------------------------------------------------
# build_toc_html / build_figure_list_html / build_table_list_html: empty
# ---------------------------------------------------------------------------


def test_build_toc_html_empty_when_no_headings():
    assert build_toc_html([]) == ""


def test_build_figure_list_html_empty_when_no_entries():
    assert build_figure_list_html([]) == ""


def test_build_table_list_html_empty_when_no_entries():
    assert build_table_list_html([]) == ""


def test_render_markdown_empty_lof_collapses():
    """Same "collapses to nothing" contract as [[loe]], for [[lof]]."""
    src = "---\ntitle: T\n---\n\n[[lof]]\n\nNo figures here.\n"
    html = renderer.render_markdown(src)
    assert '<nav class="list-of-figures">' not in html
    assert "[[lof]]" not in html


# ---------------------------------------------------------------------------
# _strip_index_markers (DOCX export: markers must not leak as literal text)
# ---------------------------------------------------------------------------


def test_strip_index_markers_removes_markers_outside_fence():
    src = "Intro.\n\n[[toc]]\n\n[[lof]]\n\n[[lot]]\n\n[[loe]]\n\nBody.\n"
    out = renderer._strip_index_markers(src)
    assert "[[toc]]" not in out
    assert "[[lof]]" not in out
    assert "[[lot]]" not in out
    assert "[[loe]]" not in out
    assert "Intro." in out
    assert "Body." in out


def test_strip_index_markers_preserves_markers_inside_a_fence():
    src = "```\n[[toc]]\n```\n"
    out = renderer._strip_index_markers(src)
    assert "[[toc]]" in out


# ---------------------------------------------------------------------------
# _expand_page_breaks: section-roman / section-arabic markers
# ---------------------------------------------------------------------------


def test_expand_page_breaks_roman_section_anchor():
    src = "Body.\n\n[[section-roman]]\n\nFront matter continues.\n"
    out = renderer._expand_page_breaks(src)
    assert 'id="epy-section-roman-1"' in out
    assert 'class="page-break"' in out
    assert "[[section-roman]]" not in out


def test_expand_page_breaks_arabic_section_anchor():
    src = "Cover.\n\n[[section-arabic]]\n\nMain body.\n"
    out = renderer._expand_page_breaks(src)
    assert 'id="epy-section-arabic-1"' in out


def test_expand_page_breaks_numbers_multiple_sections_in_order():
    src = (
        "[[section-roman]]\n\nFront.\n\n"
        "[[section-arabic]]\n\nBody.\n\n"
        "[[section-arabic]]\n\nAppendix.\n"
    )
    out = renderer._expand_page_breaks(src)
    assert 'id="epy-section-roman-1"' in out
    assert 'id="epy-section-arabic-2"' in out
    assert 'id="epy-section-arabic-3"' in out


# ---------------------------------------------------------------------------
# _rasterize_svgs_for_docx
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _rasterized_dirs_are_removed(monkeypatch):
    """Remove every directory a direct ``_rasterize_svgs_for_docx`` call makes.

    The function hands its temp directory to the caller (``export_docx``
    removes it in a ``finally``); a test that calls it directly is that
    caller and removes the directory once the test is done.
    """
    made: list[Path] = []
    real = renderer._rasterize_svgs_for_docx

    def tracked(source, base_dir):
        out, tmp_dir = real(source, base_dir)
        if tmp_dir is not None:
            made.append(tmp_dir)
        return out, tmp_dir

    monkeypatch.setattr(renderer, "_rasterize_svgs_for_docx", tracked)
    yield
    for folder in made:
        shutil.rmtree(folder, ignore_errors=True)


_SMALL_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">'
    '<rect width="40" height="20" fill="red"/></svg>'
)


def test_rasterize_svgs_no_base_dir_is_a_noop(qapp):
    source = "![Cap](diagram.svg)\n"
    out_source, tmp_dir = renderer._rasterize_svgs_for_docx(source, None)
    assert out_source == source
    assert tmp_dir is None


def test_rasterize_svgs_no_images_is_a_noop(qapp, tmp_path):
    source = "Plain text, no images at all.\n"
    out_source, tmp_dir = renderer._rasterize_svgs_for_docx(source, tmp_path)
    assert out_source == source
    assert tmp_dir is None


def test_rasterize_svgs_converts_a_real_svg(qapp, tmp_path):
    """This test recorded a defect and now records its fix.

    ``_rasterize_svgs_for_docx`` (renderer/__init__.py:1257) calls
    ``image.save(str(png_path), b"PNG")`` with the format as ``bytes``.
    On the installed PySide6 (6.11.1) this raises::

        ValueError: 'PySide6.QtGui.QImage.save' called with wrong
        argument values: ... Found signature: QImage.save(fileName: str,
        /, format: bytes | bytearray | memoryview | None = None, ...)

    i.e. the runtime binding rejects the very types its own reported
    signature advertises. Verified directly: ``image.save(path, "PNG")``
    (a plain ``str``) and ``image.save(path)`` (format inferred from the
    extension) both succeed; ``b"PNG"`` and ``bytearray(b"PNG")`` both
    raise the same ValueError.

    Because ``ValueError`` is inside this function's own
    ``except (OSError, RuntimeError, ValueError): return match.group(0)``,
    the failure is swallowed silently: every SVG reference in a report
    is left as a raw ``.svg`` path instead of a rasterized PNG, and the
    Word writer, which embeds only raster images, would then refuse it.
    The fix (a plain ``str`` format) is asserted below.
    """
    (tmp_path / "diagram.svg").write_text(_SMALL_SVG, encoding="utf-8")
    source = "![Cap](diagram.svg)\n"
    out_source, tmp_dir = renderer._rasterize_svgs_for_docx(source, tmp_path)
    assert tmp_dir is not None
    assert ".svg" not in out_source, (
        "the reference still points at the SVG, which Word cannot embed"
    )
    assert list(tmp_dir.glob("*.png")), "nothing was rasterised"


def test_rasterize_svgs_success_path_once_the_save_bug_is_worked_around(
    qapp, tmp_path, monkeypatch
):
    """Proves the REST of the success path (rewritten reference, PNG on
    disk) is correct, independent of the QImage.save(bytes) defect above.

    Works around the exact failing boundary (QImage.save rejecting a
    bytes format arg on this PySide6) by coercing it to str, the same
    fix line 1257 itself would need -- everything else in the function
    is exercised unmodified.
    """
    from PySide6.QtGui import QImage

    real_save = QImage.save

    def patched_save(self, filename, fmt=None, quality=-1):
        if isinstance(fmt, (bytes, bytearray)):
            fmt = fmt.decode("ascii")
        return cast(Any, real_save)(self, filename, fmt, quality)

    monkeypatch.setattr(QImage, "save", patched_save)

    (tmp_path / "diagram.svg").write_text(_SMALL_SVG, encoding="utf-8")
    source = "![Cap](diagram.svg)\n"
    out_source, tmp_dir = renderer._rasterize_svgs_for_docx(source, tmp_path)
    assert tmp_dir is not None
    assert ".svg" not in out_source
    assert "diagram.png" in out_source
    png_files = list(tmp_dir.glob("*.png"))
    assert len(png_files) == 1
    assert png_files[0].stat().st_size > 0


def test_rasterize_svgs_missing_file_leaves_reference_unchanged(
    qapp, tmp_path
):
    """An svg reference that does not resolve to a real file on disk is
    left exactly as written (the Word writer then names it)."""
    source = "![Cap](does-not-exist.svg)\n"
    out_source, tmp_dir = renderer._rasterize_svgs_for_docx(source, tmp_path)
    assert out_source == source
    assert tmp_dir is not None  # still created, just left empty


def test_rasterize_svgs_malformed_svg_is_absorbed(qapp, tmp_path):
    """A file with an .svg extension that is not valid SVG/XML does not
    crash the export; the reference is left unchanged."""
    (tmp_path / "broken.svg").write_bytes(b"not actually an svg file")
    source = "![Cap](broken.svg)\n"
    out_source, tmp_dir = renderer._rasterize_svgs_for_docx(source, tmp_path)
    assert tmp_dir is not None
    # Either it degrades gracefully (reference kept) or it renders an
    # (empty) placeholder image -- either way it must not raise, and if
    # it kept the original reference the .svg extension is still there.
    assert isinstance(out_source, str)


# ---------------------------------------------------------------------------
# export_docx: resource-path args + svg/diagram temp-dir cleanup
# ---------------------------------------------------------------------------


def test_export_docx_passes_the_base_dir_for_images(qapp, tmp_path):
    options = _capture_docx(
        "# Report\n\nBody.\n", base_dir=tmp_path
    )
    assert options["base_dir"] == tmp_path


def test_export_docx_renders_diagrams_and_cleans_up_temp_dirs(
    qapp, tmp_path
):
    """A source with both an SVG image and a diagram fence rasterises the
    SVG, draws the diagram, and removes both temp dirs afterwards (the
    `finally` cleanup)."""
    (tmp_path / "diagram.svg").write_text(_SMALL_SVG, encoding="utf-8")
    source = (
        "# Report\n\n"
        "![Diagram](diagram.svg)\n\n"
        "```mermaid\nflowchart LR\nA-->B\n```\n"
    )
    recorded_tmp_dirs: list[Path] = []

    def fake_expand_images(source, language, folder):
        recorded_tmp_dirs.append(folder)
        (folder / "diagram_1.png").write_bytes(b"png")
        return source

    with patch.object(
        renderer, "expand_owner_diagram_images", fake_expand_images
    ):
        options = _capture_docx(source, base_dir=tmp_path)

    assert len(recorded_tmp_dirs) == 1
    # Both the SVG rasterisation temp dir and the diagram temp dir must be
    # gone after export_docx returns (the finally: shutil.rmtree calls).
    assert not recorded_tmp_dirs[0].exists()
    png = re.search(r"\]\(([^)]+\.png)\)", options["source"])
    assert png is not None, "the SVG was not rewritten to a PNG"
    assert not Path(png.group(1)).parent.exists()


def test_export_docx_drops_the_diagram_folder_when_nothing_was_drawn(
    tmp_path,
):
    """No diagram fence leaves no image, and the folder goes with it."""
    made: list[Path] = []

    def fake_expand_images(source, language, folder):
        made.append(folder)
        return source

    with patch.object(
        renderer, "expand_owner_diagram_images", fake_expand_images
    ):
        _capture_docx("# Report\n\nBody.\n")

    assert len(made) == 1
    assert not made[0].exists()


def test_export_docx_names_a_diagram_its_owner_refuses_and_cleans_up(
    tmp_path,
):
    """A refused diagram stops the export and leaves no folder behind."""
    from epy_export.epy_suite_connect import DiagramError

    made: list[Path] = []

    def refuse(source, language, folder):
        made.append(folder)
        raise DiagramError("mermaid diagram at line 3: fits several kinds")

    source = "# R\n\n```mermaid\ngraph TD\n```\n"
    with (
        patch.object(renderer, "expand_owner_diagram_images", refuse),
        pytest.raises(DiagramError, match="line 3"),
    ):
        export_docx(source, tmp_path / "o.docx")

    assert not made[0].exists()


def test_malformed_svg_leaves_the_reference_unchanged(monkeypatch, tmp_path):
    from PySide6 import QtSvg

    svg = tmp_path / "figure.svg"
    svg.write_text("<svg/>", encoding="utf-8")
    source = "![figure](figure.svg)\n"

    class _Boom:
        def __init__(self, path):
            raise RuntimeError("cannot parse svg")

    monkeypatch.setattr(QtSvg, "QSvgRenderer", _Boom)

    out, tmp_dir = renderer._rasterize_svgs_for_docx(source, tmp_path)

    assert out == source  # reference left untouched
    assert tmp_dir is not None  # the temp dir was still created


def test_figure_to_markdown_real_fig_expands_to_an_interactive_div():
    """A real Plotly figure round-trips through the shared plotly expander."""
    fig = go.Figure(go.Scatter(y=[1, 2, 3]))
    out = expand_plotly(figure_to_markdown(fig))
    assert 'class="epy-plotly"' in out
    assert "scatter" in out.lower()


def test_strip_code_spans_at_both_ends_leaves_no_empty_text():
    assert renderer._strip_code_spans("`a` b `c`") == [
        ("`a`", True),
        (" b ", False),
        ("`c`", True),
    ]


def test_a_repeated_colon_figure_caption_is_indexed_once():
    src = (
        "```{.plotly fallback=figs/a.png}\n{}\n```\n\n"
        ": Wind force. {#fig-w}\n\n"
        ": Wind force. {#fig-w}\n"
    )
    entries = collect_index_entries(src)
    assert [e[2] for e in entries["fig"]] == ["fig-w"]


def test_a_repeated_table_caption_is_indexed_once():
    src = ": A table {#tbl-a}\n\n: A table {#tbl-a}\n"
    entries = collect_index_entries(src)
    assert [e[2] for e in entries["tbl"]] == ["tbl-a"]


# ---------------------------------------------------------------------------
# append_annex_section: the section title follows the language
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lang", "title"),
    [("es", "Anexos"), ("en", "Annexes"), ("fr", "Annexes"), ("", "Annexes")],
)
def test_append_annex_section_titles_by_language(lang, title):
    out = renderer.append_annex_section("Body.", lang)
    assert out.endswith(f"# {title}\n")


def test_the_document_stylesheet_keeps_short_blocks_and_equations_in_place():
    from importlib import resources

    css = (
        resources.files("epy_reports._config._templates")
        .joinpath("style.css")
        .read_text(encoding="utf-8")
    )
    assert "text-align-last: start" in css  # no stretched one-line blocks
    assert 'mjx-container[display="true"]' in css  # equations stay centred
    assert "break-inside: avoid" in css  # a callout or a figure is kept whole


def test_a_table_breaks_across_pages_and_a_cell_never_cuts_a_code_word():
    from importlib import resources

    css = (
        resources.files("epy_reports._config._templates")
        .joinpath("style.css")
        .read_text(encoding="utf-8")
    )
    assert ".table-wrap {\n    break-inside: auto;" in css
    assert "thead { display: table-header-group; }" in css
    assert "thead {\n    break-after: avoid;" in css
    assert "overflow-wrap: anywhere;\n        word-break: normal" not in css
    assert "table td code {\n        overflow-wrap: normal;" in css
