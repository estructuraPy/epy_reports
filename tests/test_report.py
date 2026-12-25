"""Tests for ``epy_reports.report``."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import patch

import pytest
from epy_export.epy_suite_connect import BackendUnavailableError

import epy_reports as er
from epy_reports import Report

SAMPLE_MD = "# Title\n\nSome **bold** body text.\n"


# ---------------------------------------------------------------------------
# _theme / _theme_css
# ---------------------------------------------------------------------------


def test_theme_resolves_the_requested_theme_object():
    """_theme() returns the Theme registered under theme_id."""
    from epy_reports._core._exporters import _themes as themes

    report = Report(SAMPLE_MD, theme="minimal")
    assert report._theme().id == "minimal"
    assert report._theme() is themes.get("minimal")


def test_an_unknown_theme_id_raises_when_the_theme_is_resolved():
    """An unregistered theme id is an error, not another theme."""
    from epy_reports._core._exporters import _themes as themes

    report = Report(SAMPLE_MD, theme="not-a-real-theme")
    with pytest.raises(themes.ThemeNotFoundError):
        report._theme()


def test_theme_css_returns_document_css_for_the_theme():
    """_theme_css() matches _core._design.document_css(theme)."""
    from epy_reports._core._utils._design import document_css

    report = Report(SAMPLE_MD, theme="corporate")
    assert report._theme_css() == document_css(report._theme())


# ---------------------------------------------------------------------------
# to_html
# ---------------------------------------------------------------------------


def test_to_html_writes_a_self_contained_document(tmp_path: Path):
    """to_html renders real markdown and writes it to the given path."""
    out = tmp_path / "out.html"
    report = Report(SAMPLE_MD, base_dir=tmp_path, theme="corporate")
    result = report.to_html(out)
    assert result == out
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "<!doctype html>" in text
    assert "<h1" in text
    assert "Title" in text


def test_to_html_continuous_true_is_the_default(tmp_path: Path):
    """Default continuous=True hides page-break structure (web reading)."""
    out = tmp_path / "continuous.html"
    report = Report(SAMPLE_MD, base_dir=tmp_path)
    report.to_html(out)
    text = out.read_text(encoding="utf-8")
    assert ".page-break { display: none !important; }" in text


def test_to_html_continuous_false_keeps_page_structure(tmp_path: Path):
    """continuous=False threads through render_markdown's paged-preview path.

    Counter-example to the default above: turning continuous off must
    actually change the rendered document, not just accept the flag.
    """
    out = tmp_path / "paged.html"
    report = Report(SAMPLE_MD, base_dir=tmp_path)
    report.to_html(out, continuous=False)
    text = out.read_text(encoding="utf-8")
    assert ".page-break { display: none !important; }" not in text


# ---------------------------------------------------------------------------
# _reference_doc
# ---------------------------------------------------------------------------


def test_reference_doc_resolves_the_owners_template_for_a_theme():
    """A real theme id resolves to the Word reference ePy Docs publishes."""
    report = Report(SAMPLE_MD, theme="corporate")
    ref = report._reference_doc()
    assert ref is not None
    assert ref.is_file()
    assert ref.name == "docx_corporate.docx"


def test_reference_doc_returns_none_for_a_theme_the_owner_does_not_declare():
    """A theme id with no ``docx_<theme>`` asset returns None."""
    report = Report(SAMPLE_MD, theme="not-a-real-theme")
    assert report._reference_doc() is None


def test_reference_doc_refuses_when_epy_docs_is_unreachable(monkeypatch):
    """No fallback: without the owner the template cannot be resolved."""
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    def _absent(module: str, *, why: str) -> object:
        raise BackendUnavailableError(f"{why} needs {module}")

    monkeypatch.setattr(docs_bridge, "load_backend", _absent)
    report = Report(SAMPLE_MD, theme="corporate")
    with pytest.raises(BackendUnavailableError):
        report._reference_doc()


# ---------------------------------------------------------------------------
# to_docx
# ---------------------------------------------------------------------------


def test_to_docx_writes_a_real_word_document(tmp_path: Path):
    """to_docx runs a real conversion with the theme reference doc."""
    out = tmp_path / "out.docx"
    report = Report(SAMPLE_MD, base_dir=tmp_path, theme="corporate")
    result = report.to_docx(out)
    assert result == out
    assert out.exists()
    assert out.stat().st_size > 1_000


# ---------------------------------------------------------------------------
# to_pdf
# ---------------------------------------------------------------------------


# The fields the corporate report profile's header and footer read.
PDF_FIELDS = {
    "project_code": "ESP-001",
    "short_title": "Memoria",
    "brand": "B",
    "chapter": "C",
    "revision": "R",
    "date": "D",
    "client": "K",
    "version": "V",
    "author": "A",
}


def test_to_pdf_forwards_source_theme_and_page_chrome(tmp_path: Path):
    """to_pdf calls render_report_pdf with the report's state and chrome."""
    out = tmp_path / "out.pdf"
    report = Report(SAMPLE_MD, base_dir=tmp_path, theme="corporate")

    with patch(
        "epy_reports._core._exporters._export_pdf.render_report_pdf"
    ) as fake_render:
        result = report.to_pdf(
            out, language="es", fields=PDF_FIELDS, timeout_ms=1234
        )

    assert result == out
    fake_render.assert_called_once()
    _args, kwargs = fake_render.call_args
    assert _args[0] == SAMPLE_MD
    assert _args[1] == out
    assert kwargs["base_dir"] == tmp_path
    assert kwargs["theme_css"] == report._theme_css()
    assert kwargs["page_bg"] == report._theme().css_vars.get("bg", "")
    assert kwargs["timeout_ms"] == 1234
    assert kwargs["language"] == "es"
    assert kwargs["page_data"]["sheet_mm"] == (215.9, 279.4)
    chrome = kwargs["page_chrome"]
    assert "@page" in chrome and "ESP-001" in chrome


def test_to_pdf_default_timeout_is_sixty_seconds(tmp_path: Path):
    """The documented default timeout (60000ms) is actually passed through."""
    report = Report(SAMPLE_MD, base_dir=tmp_path, theme="corporate")

    with patch(
        "epy_reports._core._exporters._export_pdf.render_report_pdf"
    ) as fake_render:
        report.to_pdf(tmp_path / "o.pdf", language="en", fields=PDF_FIELDS)

    assert fake_render.call_args.kwargs["timeout_ms"] == 60000


def test_to_pdf_refuses_a_missing_field_by_name_before_rendering(
    tmp_path: Path,
):
    """A header token without its field stops the PDF; nothing renders."""
    report = Report(SAMPLE_MD, base_dir=tmp_path, theme="corporate")
    fields = {k: v for k, v in PDF_FIELDS.items() if k != "project_code"}

    with (
        patch(
            "epy_reports._core._exporters._export_pdf.render_report_pdf"
        ) as fake_render,
        pytest.raises(Exception, match="project_code"),
    ):
        report.to_pdf(tmp_path / "o.pdf", language="es", fields=fields)

    fake_render.assert_not_called()


def test_to_pdf_refuses_a_language_the_owner_does_not_publish(tmp_path: Path):
    """No default language: an unknown one is refused, nothing renders."""
    report = Report(SAMPLE_MD, base_dir=tmp_path, theme="corporate")

    with (
        patch(
            "epy_reports._core._exporters._export_pdf.render_report_pdf"
        ) as fake_render,
        pytest.raises(Exception, match="fr"),
    ):
        report.to_pdf(tmp_path / "o.pdf", language="fr", fields=PDF_FIELDS)

    fake_render.assert_not_called()


# ---------------------------------------------------------------------------
# Importability
# ---------------------------------------------------------------------------


class TestImportability:
    def test_package_importable(self):
        assert er is not None

    def test_report_importable(self):
        from epy_reports import Report

        assert isinstance(Report, type)

    def test_lazy_renderer_module_is_public(self):
        # Sibling libraries patch the renderer's seams; the census forbids
        # reaching epy_reports._core._exporters._renderer directly, so the
        # module is published as a lazy attribute of the package.
        from epy_reports._core._exporters import _renderer as renderer

        assert er.renderer is renderer


# ---------------------------------------------------------------------------
# Version
# ---------------------------------------------------------------------------


class TestVersion:
    def test_version_attribute_exists(self):
        assert hasattr(er, "__version__")

    def test_version_is_string(self):
        assert isinstance(er.__version__, str)

    def test_version_semver_format(self):
        parts = er.__version__.split(".")
        assert len(parts) == 3, f"Expected 3 version parts, got {parts}"

    def test_version_parts_are_numeric(self):
        for part in er.__version__.split("."):
            assert re.match(r"^\d+", part), (
                f"Non-numeric version part: {part!r}"
            )


# ---------------------------------------------------------------------------
# __all__ contract
# ---------------------------------------------------------------------------


class TestAllContract:
    # figure_to_markdown joined the public API in cb1e48f (interactive
    # Plotly figure embedding for report sources).
    # get_theme, document_css and render_markdown joined it so that other
    # libraries stop rendering themed HTML through _core.themes,
    # _core._design and _core.renderer. They resolve through the module
    # __getattr__ -- test_all_symbols_importable below is what proves the
    # lazy path actually returns them.
    _EXPECTED = [
        "Report",
        "__version__",
        "document_css",
        "figure_to_markdown",
        "get_theme",
        "render_markdown",
    ]

    def test_all_exists(self):
        assert hasattr(er, "__all__")

    def test_all_matches_declared_contract(self):
        assert sorted(er.__all__) == sorted(self._EXPECTED)

    def test_all_symbols_importable(self):
        for name in er.__all__:
            assert hasattr(er, name), (
                f"__all__ member {name!r} not found on module"
            )


# ---------------------------------------------------------------------------
# Report facade
# ---------------------------------------------------------------------------


class TestReportMethods:
    _REQUIRED_METHODS = ["to_html", "to_docx", "to_pdf"]
    _REQUIRED_CLASSMETHODS = ["from_file"]

    def test_required_methods_present(self):
        from epy_reports import Report

        for method in self._REQUIRED_METHODS:
            assert hasattr(Report, method), f"Report missing: {method!r}"

    def test_required_methods_callable(self):
        from epy_reports import Report

        for method in self._REQUIRED_METHODS:
            assert callable(getattr(Report, method)), (
                f"{method!r} is not callable"
            )

    def test_required_classmethods_present(self):
        from epy_reports import Report

        for method in self._REQUIRED_CLASSMETHODS:
            assert callable(getattr(Report, method)), (
                f"Report.{method!r} is not callable"
            )


class TestReportInit:
    def test_the_theme_left_out_is_the_first_published_identity(self):
        from epy_reports import Report
        from epy_reports._core._exporters import _themes as themes

        r = Report("# Title\n\nBody")
        assert r.theme_id == themes.first_id()

    def test_custom_theme_stored(self):
        from epy_reports import Report

        r = Report("# Title\n\nBody", theme="minimal")
        assert r.theme_id == "minimal"

    def test_source_stored(self):
        from epy_reports import Report

        r = Report("# Title\n\nBody")
        assert r.source == "# Title\n\nBody"

    def test_from_file_reads_content(self, tmp_path):
        from epy_reports import Report

        md_file = tmp_path / "sample.md"
        md_file.write_text("# Title\n\nBody", encoding="utf-8")
        r = Report.from_file(md_file)
        assert r.source == "# Title\n\nBody"
        assert r.base_dir == md_file.parent


def test_page_format_composes_the_identity_structure_and_reaches_the_css():
    """A composed page format is part of the document CSS of the report."""
    plain = Report(SAMPLE_MD, theme="creative")
    mag = Report(SAMPLE_MD, theme="creative", page_format="magazine")
    assert plain.page_format == "report"
    assert "column-count" not in plain._theme_css()
    assert "column-count: 2" in mag._theme_css()


def test_from_file_carries_the_theme_and_the_page_format(tmp_path):
    """from_file forwards the identity and the page format."""
    src = tmp_path / "r.md"
    src.write_text(SAMPLE_MD, encoding="utf-8")
    report = Report.from_file(src, theme="minimal", page_format="memo")
    assert (report.theme_id, report.page_format) == ("minimal", "memo")
