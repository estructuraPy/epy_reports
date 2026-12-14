"""Tests for ``epy_reports._core._export._template``."""

from __future__ import annotations

import base64
import json
from importlib import resources
from pathlib import Path

import pytest

from epy_reports._core._export._renderer import render_markdown
from epy_reports._core._export._template import (
    _DIAGRAM_PKG,
    DEFAULT_PAGE_MARGIN,
    _cover_page_block,
    _embed_local_images,
    _front_matter_block,
    _load_base_css,
    _load_diagram_script,
    _load_mathjax_script,
    _load_plotly_script,
    _watermark_css,
    build_html_document,
    is_truthy,
    read_page_margin,
)

_ANCHOR_MARKER = "epyAnchor"


def test_preview_with_base_ships_anchor_interceptor(tmp_path):
    html = build_html_document(
        body="<p><a href='#sec-x'>jump</a></p>",
        base_dir=tmp_path,
        title="T",
    )
    assert "<base href=" in html
    assert _ANCHOR_MARKER in html


def test_embedded_export_has_no_base_and_no_interceptor(tmp_path):
    html = build_html_document(
        body="<p><a href='#sec-x'>jump</a></p>",
        base_dir=tmp_path,
        title="T",
        embed_images=True,
    )
    assert "<base href=" not in html
    assert _ANCHOR_MARKER not in html


def test_no_base_dir_means_no_interceptor():
    html = build_html_document(
        body="<p>x</p>", base_dir=None, title="T"
    )
    assert "<base href=" not in html
    assert _ANCHOR_MARKER not in html


def test_interceptor_records_scroll_for_back_navigation(tmp_path):
    """The script pushes history state so Back restores the position."""
    html = build_html_document(
        body="<p>x</p>", base_dir=tmp_path, title="T"
    )
    assert "history.pushState" in html
    assert "epyScroll" in html
    assert "popstate" in html


def test_render_markdown_preview_path_carries_interceptor(tmp_path):
    """End-to-end: the preview HTML (base_dir set) ships the fix."""
    html = render_markdown(
        "## Intro {#sec-intro}\n\nSee @sec-intro.\n", base_dir=tmp_path
    )
    assert _ANCHOR_MARKER in html


def test_cover_page_with_logo():
    src = (
        "---\n"
        "title: My Report\n"
        "subtitle: A study\n"
        "author: ANM\n"
        "cover: true\n"
        "logo: figures/logo.png\n"
        "---\n\n"
        "Body text.\n"
    )
    html = render_markdown(src)
    assert '<section class="cover-page">' in html
    assert 'class="cover-logo"' in html
    assert 'src="figures/logo.png"' in html
    assert "A study" in html
    # Cover page is followed by a page break.
    assert '<div class="page-break"></div>' in html


def test_no_cover_keeps_doc_meta():
    src = "---\ntitle: Plain\nauthor: ANM\n---\n\nBody.\n"
    html = render_markdown(src)
    assert '<section class="cover-page">' not in html
    assert 'class="doc-meta"' in html


def test_cover_false_is_falsy():
    src = "---\ntitle: Plain\ncover: false\n---\n\nBody.\n"
    html = render_markdown(src)
    assert '<section class="cover-page">' not in html


def test_is_truthy_values():
    for value in ("true", "Yes", "1", "ON", " true "):
        assert is_truthy(value)
    for value in ("false", "no", "0", "", None):
        assert not is_truthy(value)


# ---------------------------------------------------------------------------
# XSS escaping — metadata values must not allow raw HTML injection.
# ---------------------------------------------------------------------------

_XSS_PAYLOAD = '<script>alert("xss")</script>'
_XSS_ESCAPED = "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;"
# html.escape encodes ' as &#x27; and " as &quot; in element content.
_XSS_ESCAPED_QUOTE = '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;'


def test_front_matter_block_escapes_title():
    out = _front_matter_block({"title": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_front_matter_block_escapes_author():
    out = _front_matter_block({"author": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_front_matter_block_escapes_date():
    out = _front_matter_block({"date": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_cover_page_block_escapes_title():
    out = _cover_page_block({"title": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_cover_page_block_escapes_subtitle():
    out = _cover_page_block({"subtitle": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_cover_page_block_escapes_author():
    out = _cover_page_block({"author": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_cover_page_block_escapes_date():
    out = _cover_page_block({"date": _XSS_PAYLOAD})
    assert _XSS_PAYLOAD not in out
    assert "<script>" not in out


def test_cover_page_block_escapes_logo_src():
    """Logo src attribute — injected double-quote must be encoded.

    The ``"`` in the logo path is escaped to ``&quot;`` so it cannot
    break out of the attribute value and inject new attributes.
    """
    malicious_logo = '" onerror="alert(1)"'
    out = _cover_page_block({"logo": malicious_logo})
    # The raw (unescaped) payload must not appear verbatim.
    assert malicious_logo not in out
    # The ``"`` that would break the attribute must be encoded.
    assert "&quot;" in out or "&#x22;" in out


def test_render_markdown_escapes_xss_in_front_matter():
    """End-to-end: XSS in YAML front matter must be escaped in output."""
    src = (
        "---\n"
        f'title: {_XSS_PAYLOAD}\n'
        f'author: {_XSS_PAYLOAD}\n'
        "---\n\n"
        "Body.\n"
    )
    out = render_markdown(src)
    assert "<script>alert" not in out


# ---------------------------------------------------------------------------
# Asset caching — repeated calls must return the same object (lru_cache).
# ---------------------------------------------------------------------------

def test_load_base_css_is_cached():
    """_load_base_css returns the same str object on repeated calls."""
    first = _load_base_css()
    second = _load_base_css()
    assert first is second
    assert len(first) > 0


def test_load_mathjax_script_is_cached():
    """_load_mathjax_script returns the same str object on repeated calls."""
    first = _load_mathjax_script()
    second = _load_mathjax_script()
    assert first is second
    assert "<script>" in first


def test_load_plotly_script_is_cached():
    """_load_plotly_script returns the same str object on repeated calls."""
    first = _load_plotly_script()
    second = _load_plotly_script()
    assert first is second
    assert "<script>" in first


# ---------------------------------------------------------------------------
# build_html_document — plotly gate injection (only when plotly=True).
# ---------------------------------------------------------------------------


def test_build_html_document_omits_plotly_bundle_by_default():
    """No plotly figure in the document -> no bundle is injected.

    The gate *check* (``window._plotly_done !== false``) is always
    present in the wait conditions — like the pre-existing
    ``_diagrams_done`` gate — so a document with no figures at all is
    still treated as ready; only the bundle and the ``= false``
    assignment are conditional on ``plotly=True``.
    """
    html = build_html_document("<p>Body</p>", None, "Test")
    assert "_epy_init_plotly" not in html
    assert "window._plotly_done = false;" not in html


def test_build_html_document_injects_plotly_bundle_when_flagged():
    """plotly=True injects the bundle after the diagram block."""
    html = build_html_document("<p>Body</p>", None, "Test", plotly=True)
    assert "_epy_init_plotly" in html
    assert "window._plotly_done = false;" in html
    diagram_idx = html.find("_epy_init_mermaid")
    plotly_idx = html.find("_epy_init_plotly")
    # Order doesn't matter when no diagrams are present (index is -1);
    # when both are present, plotly comes after the diagram block.
    if diagram_idx != -1:
        assert diagram_idx < plotly_idx


def test_pagedjs_runner_gates_on_plotly_done():
    """The Paged.js runner and preview-restore hook wait for plotly too."""
    html = build_html_document(
        "<p>Body</p>", None, "Test", for_export=True, plotly=True
    )
    assert "window._plotly_done !== false" in html


# Smallest valid PNG (1x1 transparent pixel).
_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def _write_fig(tmp_path: Path) -> Path:
    figs = tmp_path / "figs"
    figs.mkdir()
    (figs / "beam.png").write_bytes(_PNG_BYTES)
    return tmp_path


class TestEmbedLocalImages:
    def test_relative_src_becomes_data_uri(self, tmp_path):
        base = _write_fig(tmp_path)
        out = _embed_local_images('<img src="figs/beam.png" alt="b" />', base)
        assert 'src="data:image/png;base64,' in out
        assert "figs/beam.png" not in out

    def test_remote_and_data_sources_untouched(self, tmp_path):
        for src in ("https://x.test/a.png", "http://x.test/a.png",
                    "//x.test/a.png", "data:image/png;base64,AAAA"):
            frag = f'<img src="{src}" />'
            assert _embed_local_images(frag, tmp_path) == frag

    def test_missing_file_left_as_is(self, tmp_path):
        frag = '<img src="figs/nope.png" />'
        assert _embed_local_images(frag, tmp_path) == frag

    def test_relative_src_without_base_dir_left_as_is(self):
        frag = '<img src="figs/beam.png" />'
        assert _embed_local_images(frag, None) == frag

    def test_absolute_src_resolves_without_base_dir(self, tmp_path):
        base = _write_fig(tmp_path)
        frag = f'<img src="{(base / "figs" / "beam.png").as_posix()}" />'
        assert 'data:image/png;base64,' in _embed_local_images(frag, None)

    def test_file_uri_src_is_stripped_to_a_plain_path(self, tmp_path):
        """A ``file:///`` URI is converted to a plain absolute path first.

        A Windows/portable exporter may hand back an ``<img>`` reference
        written as a ``file:///`` URI rather than a bare filesystem path;
        it must resolve the same way a plain absolute path does.
        """
        base = _write_fig(tmp_path)
        abs_path = (base / "figs" / "beam.png").as_posix()
        frag = f'<img src="file:///{abs_path.lstrip("/")}" />'
        out = _embed_local_images(frag, None)
        assert 'src="data:image/png;base64,' in out
        assert "file:///" not in out


class TestRenderMarkdownEmbedImages:
    def test_embed_inlines_images_and_drops_base(self, tmp_path):
        base = _write_fig(tmp_path)
        html = render_markdown(
            "![Beam](figs/beam.png)", base_dir=base, embed_images=True
        )
        assert 'src="data:image/png;base64,' in html
        assert "<base " not in html

    def test_default_keeps_base_and_relative_src(self, tmp_path):
        base = _write_fig(tmp_path)
        html = render_markdown("![Beam](figs/beam.png)", base_dir=base)
        assert 'src="figs/beam.png"' in html
        assert "<base " in html


_SRC = "# Title\n\nBody paragraph.\n"


def test_read_page_margin_default():
    assert read_page_margin({}) == DEFAULT_PAGE_MARGIN
    assert read_page_margin({"margin": ""}) == DEFAULT_PAGE_MARGIN


def test_read_page_margin_units_and_bare_number():
    assert read_page_margin({"margin": "40mm"}) == "40mm"
    assert read_page_margin({"margin": "1in"}) == "1in"
    assert read_page_margin({"margin": "2.5cm"}) == "2.5cm"
    assert read_page_margin({"margin": "30"}) == "30mm"


def test_read_page_margin_rejects_junk():
    # Anything that is not a plain CSS length falls back to the default,
    # so the value is always safe to inline without escaping.
    assert read_page_margin({"margin": "huge"}) == DEFAULT_PAGE_MARGIN
    assert (
        read_page_margin({"margin": "10mm; color:red"})
        == DEFAULT_PAGE_MARGIN
    )


def test_preview_emits_page_margin_var():
    html = render_markdown(_SRC, paged=True, page_size="letter")
    assert "--page-margin: 25mm;" in html


def test_custom_margin_flows_to_preview_var():
    src = "---\nmargin: 40mm\n---\n\n# Title\n\nBody.\n"
    html = render_markdown(src, paged=True)
    assert "--page-margin: 40mm;" in html


def test_export_at_page_rule_uses_margin():
    src = "---\nmargin: 40mm\n---\n\n# Title\n\nBody.\n"
    html = render_markdown(src, for_export=True)
    assert "margin: 40mm;" in html  # the @page rule
    assert "--page-margin: 40mm;" in html


_PLOTLY_MARKER = "GL_BUDGET"


def test_preview_ships_the_lazy_shim(tmp_path):
    html = build_html_document(body="<p>x</p>", base_dir=tmp_path, title="T")
    assert _PLOTLY_MARKER in html


def test_html_export_ships_the_lazy_shim(tmp_path):
    html = build_html_document(
        body="<p>x</p>", base_dir=tmp_path, title="T", continuous=True,
        embed_images=True,
    )
    assert _PLOTLY_MARKER in html


def test_pdf_export_stays_eager(tmp_path):
    html = build_html_document(
        body="<p>x</p>", base_dir=tmp_path, title="T", for_export=True,
    )
    assert _PLOTLY_MARKER not in html


def test_shim_is_not_gated_on_the_fence_detector(tmp_path):
    """A pandoc body can carry raw plotly.py fragments (their own inlined
    bundle) that the ``plotly`` fence flag never sees -- the shim must ship
    regardless, and it must precede the body so the ``window.Plotly`` setter
    trap exists before any fragment assigns it."""
    html = build_html_document(
        body="<div class='plotly-graph-div'></div>", base_dir=tmp_path,
        title="T", plotly=False,
    )
    assert _PLOTLY_MARKER in html
    assert html.index(_PLOTLY_MARKER) < html.index("plotly-graph-div")


def test_shim_precedes_the_head_bundle_when_fences_exist(tmp_path):
    html = build_html_document(
        body="<p>x</p>", base_dir=tmp_path, title="T", plotly=True,
    )
    assert html.index(_PLOTLY_MARKER) < html.index("_epy_init_plotly")


def test_heading_ramp_variables_defined_with_defaults():
    """Every h1-h6 color variable has a :root fallback."""
    css = _load_base_css()
    for level in range(1, 7):
        assert f"--h{level}-color:" in css
        assert f"var(--h{level}-color" in css


def test_caption_color_variable_defined():
    """--caption-color exists and figure captions use it, italicized."""
    css = _load_base_css()
    assert "--caption-color:" in css
    assert "color: var(--caption-color);" in css
    assert "font-style: italic;" in css


def test_table_header_has_accent_border():
    """The table header row gets a heading-rule accent underline."""
    css = _load_base_css()
    assert "border-bottom: 2px solid var(--heading-rule);" in css


def test_table_zebra_and_tabular_nums():
    """Zebra striping and tabular-nums are both present on tables."""
    css = _load_base_css()
    assert (
        "table tr:nth-child(even) td { background: var(--bg-stripe); }" in css
    )
    assert "font-variant-numeric: tabular-nums;" in css


def test_table_wrap_scrolls_horizontally():
    """.table-wrap allows a wide table to scroll instead of overflowing."""
    css = _load_base_css()
    assert ".table-wrap {" in css
    assert "overflow-x: auto;" in css


def test_callout_radius_is_eight():
    """Callouts use an 8px border radius."""
    css = _load_base_css()
    assert "border-radius: 8px;" in css


def test_cover_has_accent_bar():
    """The cover title carries an accent bar beneath it."""
    css = _load_base_css()
    assert "section.cover-page .cover-title::after" in css
    assert "background: var(--link);" in css


def test_toc_sticky_sidebar_scoped_to_wide_screens():
    """The sticky TOC rail only applies on screen at >=1200px."""
    css = _load_base_css()
    assert "@media screen and (min-width: 1200px)" in css
    assert "nav.toc:first-of-type" in css
    assert "position: fixed;" in css


def test_small_screen_breakpoint_present():
    """A max-width: 640px breakpoint tunes typography and spacing down."""
    css = _load_base_css()
    assert "@media (max-width: 640px)" in css


def test_epy_plotly_avoids_page_break():
    """.epy-plotly figures never split across a page break."""
    css = _load_base_css()
    assert ".epy-plotly {" in css
    assert "page-break-inside: avoid;" in css


# ---------------------------------------------------------------------------
# _watermark_css
# ---------------------------------------------------------------------------


def test_watermark_css_empty_when_no_watermark_metadata():
    """No ``watermark`` key (or a blank one) emits no CSS at all."""
    assert _watermark_css({}) == ""
    assert _watermark_css({"watermark": "   "}) == ""


def test_watermark_css_paints_screen_only_background():
    """A non-empty watermark emits a screen-scoped ::after rule."""
    css = _watermark_css({"watermark": "DRAFT"})
    assert "@media screen" in css
    assert 'url("DRAFT")' in css
    assert "opacity: 0.08" in css
    assert "filter: grayscale(1)" in css


def test_watermark_css_escapes_html_in_the_value():
    """A watermark value with quotes/angle brackets is HTML-escaped.

    The value is interpolated directly into a CSS ``url(...)`` inside an
    HTML ``<style>`` block, so an unescaped ``"`` would break out of the
    CSS string.
    """
    css = _watermark_css({"watermark": 'CONFIDENTIAL"<b>'})
    assert "&quot;" in css
    assert "&lt;b&gt;" in css
    assert '"<b>' not in css


@pytest.mark.parametrize("engine", sorted(_DIAGRAM_PKG))
def test_diagram_engine_scripts_come_from_the_declared_vendor_files(engine):
    """Each engine inlines one script tag per file its table declares."""
    script = _load_diagram_script(engine)
    assert script.count("<script>") == len(_DIAGRAM_PKG[engine])
    for package, name in _DIAGRAM_PKG[engine]:
        assert package == "epy_reports._config._vendor"
        catalog = json.loads(
            resources.files(package)
            .joinpath("vendor_libraries.epyson")
            .read_text(encoding="utf-8")
        )
        assert name in catalog["files"]


def test_mathjax_bundle_is_the_declared_vendor_file():
    """The MathJax bundle is inlined from the ``_vendor`` catalog."""
    catalog = json.loads(
        resources.files("epy_reports._config._vendor")
        .joinpath("vendor_libraries.epyson")
        .read_text(encoding="utf-8")
    )
    assert "tex-svg-full.js" in catalog["files"]
    assert "MathJax" in _load_mathjax_script()
