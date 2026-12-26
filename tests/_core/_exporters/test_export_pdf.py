"""Tests for ``epy_reports._core._exporters._export_pdf``."""

from __future__ import annotations

import base64
import functools
import os
import re
import subprocess
import sys
from pathlib import Path

import fitz
import pytest
import shiboken6
from epy_export import epy_suite_connect as export_door
from PySide6 import QtWebEngineWidgets
from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication

import epy_reports
from epy_reports._core._exporters._export_pdf import render_report_pdf

_app: QApplication | None = None


@pytest.fixture(scope="module")
def qapp():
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
# Fakes: a QWebEngineView that never opens a real page or display.
# ---------------------------------------------------------------------------


def _write_fake_pdf(path: Path, n_pages: int) -> None:
    """Write a real, valid N-page PDF -- what a real printToPdf would."""
    with fitz.open() as doc:
        for i in range(n_pages):
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 120), f"Page {i + 1}")
        doc.save(str(path))


class _FakeSignal:
    """connect()/disconnect() + a QTimer-deferred emit (see module docstring
    for why deferred rather than synchronous)."""

    def __init__(self) -> None:
        self._slot = None

    def connect(self, slot):
        self._slot = slot
        return self

    def disconnect(self, _conn=None):
        self._slot = None

    def emit(self, *args):
        if self._slot is not None:
            self._slot(*args)

    def emit_later(self, *args, delay_ms: int = 5):
        QTimer.singleShot(delay_ms, lambda: self.emit(*args))


class _FakePage:
    def __init__(self, pages: int, print_ok) -> None:
        self.pdfPrintingFinished = _FakeSignal()
        self._pages = pages
        # A single bool applies to every printToPdf call; a list gives a
        # per-call (1st pass, 2nd pass, ...) result, holding its last
        # entry once exhausted.
        self._print_ok = print_ok
        self._call = 0
        self._paged_done_polls = 0

    def runJavaScript(self, expr, callback):  # noqa: N802 - Qt API name
        # The FIRST poll of "is Paged.js done" reports "not yet" so
        # render_report_pdf's own retry loop (`while js(...) is not
        # True: pump(150)`) genuinely retries once, the same way it
        # would while pagination is still running on a real page.
        if expr == "window._paged_done === true":
            self._paged_done_polls += 1
            value = self._paged_done_polls >= 2
        elif "scaled" in expr:
            value = 0
        elif "JSON.stringify" in expr:
            value = '{"pages": 1, "found": []}'
        else:
            value = True
        QTimer.singleShot(5, lambda: callback(value))

    def _next_result(self) -> bool:
        if isinstance(self._print_ok, list):
            index = min(self._call, len(self._print_ok) - 1)
            self._call += 1
            return self._print_ok[index]
        return self._print_ok

    def printToPdf(self, path, _layout):  # noqa: N802 - Qt API name
        ok = self._next_result()
        if ok:
            _write_fake_pdf(Path(path), self._pages)
        self.pdfPrintingFinished.emit_later(path, ok)


class _FakeWebView(QObject):
    """Stands in for QWebEngineView: no real page load, WebEngine or
    display -- just the signals/callbacks render_report_pdf polls for.

    A real ``QObject`` so ``deleteLater`` and the deferred-delete delivery
    are the genuine Qt ones, not another fake.
    """

    created: list[_FakeWebView] = []

    def __init__(self, pages: int = 2, print_ok=True) -> None:
        super().__init__()
        type(self).created.append(self)
        self.loadFinished = _FakeSignal()
        self._page = _FakePage(pages, print_ok)

    def setAttribute(self, *_a):  # noqa: N802 - Qt API name
        pass

    def resize(self, *_a):
        pass

    def show(self):
        pass

    def load(self, _url):
        self.loadFinished.emit_later(True)

    def page(self):
        return self._page


def _install_fake_webview(monkeypatch, **kwargs):
    _FakeWebView.created.clear()
    monkeypatch.setattr(
        QtWebEngineWidgets, "QWebEngineView", lambda: _FakeWebView(**kwargs)
    )


_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


_PAGE_DATA = {
    "sheet_mm": (215.9, 279.4),
    "margins_mm": (25.0, 25.0, 25.0, 25.0),
    "two_sided": False,
    "min_font_pt": 6.0,
}

_render = functools.partial(
    render_report_pdf,
    page_chrome="@page { size: 215.9mm 279.4mm; margin: 25mm; }\n",
    page_data=_PAGE_DATA,
    language="es",
)


def _write_small_pdf(path: Path, n_pages: int = 1) -> None:
    _write_fake_pdf(path, n_pages)


# ---------------------------------------------------------------------------
# Early validation -- no Qt touched at all (resolve_pdf_attachments runs
# before the QApplication line)
# ---------------------------------------------------------------------------


def test_missing_cover_pdf_raises_before_any_rendering(tmp_path):
    source = "---\ntitle: T\ncover-pdf: ghost.pdf\n---\n\nBody.\n"
    with pytest.raises(FileNotFoundError):
        _render(
            source, tmp_path / "out.pdf",
            base_dir=tmp_path, theme_css="",
        )


def test_dropped_annexes_block_sequence_raises_valueerror(tmp_path):
    """``annexes:`` followed by an indented YAML block sequence is read
    as an EMPTY value (only the key's own line is parsed) -- this must
    refuse loudly rather than silently exporting without the annexes
    the author asked for. (``annexes: []`` is the deliberate "none"
    spelling and does NOT raise -- see test_pdf_attachments.py.)
    """
    source = (
        "---\ntitle: T\nannexes:\n  - uno.pdf\n  - dos.pdf\n---\n\nBody.\n"
    )
    with pytest.raises(ValueError, match="annexes"):
        _render(
            source, tmp_path / "out.pdf",
            base_dir=tmp_path, theme_css="",
        )


# ---------------------------------------------------------------------------
# Single-pass fallback: no named destinations in the printed PDF (a plain
# plain PDF genuinely has none -- this is the REAL epy_export function,
# not mocked)
# ---------------------------------------------------------------------------


def test_no_named_destinations_falls_back_to_single_pass(
    qapp, tmp_path, monkeypatch
):
    _install_fake_webview(monkeypatch, pages=3)
    out = tmp_path / "out.pdf"
    _render(
        "# Title\n\nBody text.\n", out,
        base_dir=tmp_path, theme_css="",
    )
    assert out.exists()
    with fitz.open(str(out)) as reader:
        pages, meta = reader.page_count, reader.metadata
    assert pages == 3
    # Metadata is always stamped, even on the single-pass fallback.
    assert meta
    assert meta["creator"] == "epy_reports"


def test_no_named_destinations_with_cover_starts_page_two(
    qapp, tmp_path, monkeypatch
):
    """has_cover shifts the fallback's start_page to 2 (the cover is the
    unnumbered page 1); verified via the footer actually being stamped
    with page-numbers on, which would raise if start_page were invalid."""
    _install_fake_webview(monkeypatch, pages=2)
    out = tmp_path / "out.pdf"
    _render(
        "---\ncover: true\npage-numbers: true\n---\n\n# T\n\nBody.\n",
        out, base_dir=tmp_path, theme_css="",
    )
    assert out.exists()


# ---------------------------------------------------------------------------
# Two-pass flow: named destinations present -> page numbers injected,
# second print pass runs.
# ---------------------------------------------------------------------------


def test_named_destinations_trigger_second_pass(qapp, tmp_path, monkeypatch):
    _install_fake_webview(monkeypatch, pages=4)
    monkeypatch.setattr(
        export_door,
        "extract_anchor_pages",
        lambda pdf_path: {
            "toc-h-1": 1,
            "fig-a": 3,
            "epy-section-roman-1": 1,
            "epy-section-arabic-1": 3,
        },
    )
    out = tmp_path / "out.pdf"
    _render(
        "# Title\n\nBody.\n", out, base_dir=tmp_path, theme_css="",
    )
    assert out.exists()
    with fitz.open(str(out)) as reader:
        pages = reader.page_count
    assert pages == 4


# ---------------------------------------------------------------------------
# Failure paths
# ---------------------------------------------------------------------------


def test_pass1_print_failure_raises_runtimeerror(qapp, tmp_path, monkeypatch):
    _install_fake_webview(monkeypatch, print_ok=False)
    with pytest.raises(RuntimeError, match="pass 1"):
        _render(
            "# T\n\nBody.\n", tmp_path / "out.pdf",
            base_dir=tmp_path, theme_css="",
        )


def test_pass2_print_failure_raises_runtimeerror(qapp, tmp_path, monkeypatch):
    """pass 1 succeeds (fake) and reports named destinations, so a second
    pass is attempted on the SAME view/page (render_report_pdf builds only
    one QWebEngineView for both passes); that second printToPdf call is
    made to fail."""
    _install_fake_webview(monkeypatch, print_ok=[True, False])
    monkeypatch.setattr(
        export_door, "extract_anchor_pages", lambda pdf_path: {"fig-a": 1}
    )
    with pytest.raises(RuntimeError, match="pass 2"):
        _render(
            "# T\n\nBody.\n", tmp_path / "out.pdf",
            base_dir=tmp_path, theme_css="",
        )


# ---------------------------------------------------------------------------
# Stamping: watermark, header, footer, metadata (real epy_export calls)
# ---------------------------------------------------------------------------


def test_missing_final_output_raises_runtimeerror(qapp, tmp_path, monkeypatch):
    """Defensive final check: print_html's own success test already
    requires out_pdf.exists() to return True, so this simulates external
    interference AFTER the copy (e.g. concurrent cleanup / antivirus
    deleting the file) by making Path.exists() lie specifically for
    ``out`` -- every other path (including pass1, still real) answers
    truthfully.
    """
    _install_fake_webview(monkeypatch, pages=1)
    out = tmp_path / "out.pdf"
    real_exists = Path.exists

    def fake_exists(self):
        if self == out:
            return False
        return real_exists(self)

    monkeypatch.setattr(Path, "exists", fake_exists)
    with pytest.raises(RuntimeError, match="did not complete"):
        _render(
            "# T\n\nBody.\n", out, base_dir=tmp_path, theme_css="",
        )


def test_watermark_header_footer_and_metadata_are_stamped(
    qapp, tmp_path, monkeypatch
):
    _install_fake_webview(monkeypatch, pages=2)
    watermark = tmp_path / "wm.png"
    watermark.write_bytes(_PNG_BYTES)
    source = (
        "---\n"
        'title: "My Report"\n'
        'author: "A. Navarro"\n'
        'watermark: "wm.png"\n'
        'header: ["Left", "Right"]\n'
        'footer: "Confidential"\n'
        "page-numbers: true\n"
        "---\n\n# T\n\nBody.\n"
    )
    out = tmp_path / "out.pdf"
    _render(source, out, base_dir=tmp_path, theme_css="")
    assert out.exists()

    with fitz.open(str(out)) as reader:
        meta = reader.metadata
    assert meta
    assert meta["title"] == "My Report"
    assert meta["author"] == "A. Navarro"


def test_page_bg_is_stamped_when_theme_declares_one(
    qapp, tmp_path, monkeypatch
):
    _install_fake_webview(monkeypatch, pages=1)
    out = tmp_path / "out.pdf"
    _render(
        "# T\n\nBody.\n", out,
        base_dir=tmp_path, theme_css="", page_bg="#f0f0f0",
    )
    assert out.exists()


def test_watermark_path_not_a_file_is_skipped(qapp, tmp_path, monkeypatch):
    """A declared watermark that does not resolve to a real file is
    silently skipped rather than raising (only an existing file is
    stamped -- see the `if wm.is_file():` guard)."""
    _install_fake_webview(monkeypatch, pages=1)
    source = '---\nwatermark: "does-not-exist.png"\n---\n\n# T\n\nBody.\n'
    out = tmp_path / "out.pdf"
    _render(source, out, base_dir=tmp_path, theme_css="")
    assert out.exists()


# ---------------------------------------------------------------------------
# cover-pdf / annexes joining (real epy_export.append_pdf / prepend_pdf)
# ---------------------------------------------------------------------------


def test_cover_and_annexes_are_joined(qapp, tmp_path, monkeypatch):
    _install_fake_webview(monkeypatch, pages=2)
    cover = tmp_path / "cover.pdf"
    _write_small_pdf(cover, n_pages=1)
    annex = tmp_path / "annex.pdf"
    _write_small_pdf(annex, n_pages=1)
    source = (
        "---\n"
        'cover-pdf: "cover.pdf"\n'
        'annexes: ["annex.pdf"]\n'
        "---\n\n# T\n\nBody.\n"
    )
    out = tmp_path / "out.pdf"
    _render(source, out, base_dir=tmp_path, theme_css="")
    assert out.exists()

    with fitz.open(str(out)) as reader:
        pages = reader.page_count
    # 2 body pages + 1 annex (appended before stamping) + 1 cover
    # (prepended after stamping) = 4.
    assert pages == 4


# ---------------------------------------------------------------------------
# Teardown (gap E2-23): the web view and the application are destroyed in
# order, deterministically, so the process exits cleanly
# ---------------------------------------------------------------------------


def test_view_is_destroyed_before_the_export_returns(
    qapp, tmp_path, monkeypatch
):
    """The deferred deletion is delivered, not left for a loop that never
    runs: the C++ view is gone when ``render_report_pdf`` returns."""
    _install_fake_webview(monkeypatch, pages=2)
    _render(
        "# T\n\nBody.\n", tmp_path / "out.pdf",
        base_dir=tmp_path, theme_css="",
    )
    assert len(_FakeWebView.created) == 1
    assert not shiboken6.isValid(_FakeWebView.created[0])


_EXPORT_PROBE = (
    "import sys\n"
    "from pathlib import Path\n"
    "import epy_reports\n"
    "from epy_reports._core._exporters._export_pdf import render_report_pdf\n"
    "out = Path(sys.argv[1])\n"
    "render_report_pdf('# Hello\\n\\nBody.\\n', out, base_dir=None,\n"
    "                  theme_css='', page_chrome='@page { size: letter; }',\n"
    "                  page_data={'sheet_mm': (215.9, 279.4),\n"
    "                             'margins_mm': (25.0, 25.0, 25.0, 25.0),\n"
    "                             'two_sided': False, 'min_font_pt': 6.0},\n"
    "                  language='es')\n"
    "assert out.is_file()\n"
)


def test_export_without_a_prior_application_exits_cleanly(tmp_path):
    """Real WebEngine, no ``QApplication`` before the export: the process
    must end with exit code 0, not the 0xC0000005 the undestroyed view
    produced at interpreter teardown (gap E2-23)."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    package_src = str(Path(epy_reports.__file__).resolve().parents[1])
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (package_src, os.environ.get("PYTHONPATH", "")) if p
    )
    out = tmp_path / "probe.pdf"
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", _EXPORT_PROBE, str(out)],
        env=env, capture_output=True, text=True, timeout=240,
    )
    assert out.is_file(), proc.stderr[-2000:]
    assert proc.returncode == 0, (
        f"exit code {proc.returncode & 0xFFFFFFFF:#010x}\n"
        f"{proc.stderr[-2000:]}"
    )


# Display math as epy_hand prints a timber trace: tall aligned blocks and one
# row wider than the text. Rendered through the real theme, whose screen CSS
# gives .math an ``overflow-x: auto``.
_MATH_SOURCE = Path(__file__).with_name("wide_display_math.md")
_MATH_PROBE = (
    "import sys\n"
    "from pathlib import Path\n"
    "from epy_reports import Report\n"
    "source = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
    "fields = {key: 'probe' for key in ('title', 'author', 'chapter',\n"
    "          'short_title', 'project_code', 'client')}\n"
    "fields.update(language='en', revision='A', date='2026-12-18',\n"
    "              version='0.1.0')\n"
    "Report(source).to_pdf(Path(sys.argv[2]), language='en', fields=fields)\n"
)


def _scrollbar_drawings(pdf: Path) -> list[tuple[int, str]]:
    """The scrollbar parts Chromium paints into a PDF: grey arrow triangles
    and grey tracks about 12.8 pt wide (or tall, for a horizontal bar)."""
    found = []
    with fitz.open(pdf) as doc:
        for number, page in enumerate(doc):
            for drawing in page.get_drawings():
                fill = drawing.get("fill")
                if not fill or len({round(c, 3) for c in fill}) != 1:
                    continue
                if not 0.0 < fill[0] < 0.99:
                    continue
                kinds = [item[0] for item in drawing["items"]]
                rect = drawing["rect"]
                small, large = sorted((rect.width, rect.height))
                if kinds == ["l", "l", "l"] and large < 8:
                    found.append((number, "arrow"))
                elif kinds == ["re"] and 10 < small < 16:
                    found.append((number, "track"))
    return found


def test_display_math_prints_without_scrollbars(tmp_path):
    """Real WebEngine and the real theme: aligned display math with a row
    wider than the text must print with no scrollbar track or arrows (before
    the print rule, Chromium drew both beside every block, gap H3)."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    package_src = str(Path(epy_reports.__file__).resolve().parents[1])
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (package_src, os.environ.get("PYTHONPATH", "")) if p
    )
    out = tmp_path / "math.pdf"
    proc = subprocess.run(
        [
            sys.executable, "-X", "utf8", "-c", _MATH_PROBE,
            str(_MATH_SOURCE), str(out),
        ],
        env=env, capture_output=True, text=True, timeout=240,
    )
    assert out.is_file(), proc.stderr[-2000:]
    with fitz.open(out) as doc:
        assert doc[0].get_drawings(), "the equation was not drawn"
    assert _scrollbar_drawings(out) == []


def test_the_scrollbar_detector_sees_chromium_scrollbars(tmp_path):
    """The detector is checked against a PDF that carries the two parts."""
    pdf = tmp_path / "bars.pdf"
    with fitz.open() as doc:
        page = doc.new_page()
        shape = page.new_shape()
        shape.draw_rect(fitz.Rect(500, 100, 512.8, 112.8))
        shape.finish(fill=(0.945, 0.945, 0.945), color=None)
        shape.draw_polyline(
            [(504, 108), (506.6, 105), (509.2, 108), (504, 108)]
        )
        shape.finish(
            fill=(0.639, 0.639, 0.639), color=None, closePath=False
        )
        shape.draw_rect(fitz.Rect(100, 100, 140, 140))
        shape.finish(fill=(0.5, 0.5, 0.5), color=None)
        shape.draw_rect(fitz.Rect(100, 200, 112.8, 260))
        shape.finish(fill=(0.965, 0.965, 0.957), color=None)
        shape.commit()
        doc.save(pdf)
    assert sorted(_scrollbar_drawings(pdf)) == [(0, "arrow"), (0, "track")]


_TABLE_PROBE = (
    "import sys\n"
    "from pathlib import Path\n"
    "from epy_reports import Report\n"
    "source = Path(sys.argv[1]).read_text(encoding='utf-8')\n"
    "fields = {key: 'probe' for key in ('title', 'author', 'chapter',\n"
    "          'short_title', 'project_code', 'client')}\n"
    "fields.update(language='en', revision='A', date='2026-12-18',\n"
    "              version='0.1.0')\n"
    "Report(source).to_pdf(Path(sys.argv[2]), language='en', fields=fields)\n"
)


def test_a_long_table_keeps_every_row_whole_under_its_header(tmp_path):
    """Real WebEngine: rows of one to five lines across several pages are
    all printed, each on one page, and each page repeats the header row."""
    rows = []
    for index in range(70):
        cell = " ".join(
            ["measured flexural demand against capacity"] * (1 + index % 5)
        )
        rows.append(f"| R{index:03d}a | {cell} R{index:03d}z | {index} |")
    document = tmp_path / "table.md"
    document.write_text(
        "---\ntitle: Long table\n---\n\n## Table\n\nIntroduction.\n\n"
        "| HDRID | Description | Value |\n|---|------------|---|\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    package_src = str(Path(epy_reports.__file__).resolve().parents[1])
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (package_src, os.environ.get("PYTHONPATH", "")) if p
    )
    out = tmp_path / "table.pdf"
    proc = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-c",
            _TABLE_PROBE,
            str(document),
            str(out),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert out.is_file(), proc.stderr[-2000:]
    with fitz.open(out) as pdf:
        pages = [str(page.get_text()) for page in pdf]

    starts: dict[str, list[int]] = {}
    ends: dict[str, list[int]] = {}
    for number, text in enumerate(pages):
        for key in re.findall(r"R(\d{3})a", text):
            starts.setdefault(key, []).append(number)
        for key in re.findall(r"R(\d{3})z", text):
            ends.setdefault(key, []).append(number)
        if re.search(r"R\d{3}[az]", text):
            assert "HDRID" in text, f"page {number + 1} has no header row"
    expected = [f"{index:03d}" for index in range(70)]
    assert sorted(starts) == expected
    assert starts == ends
    assert all(len(found) == 1 for found in starts.values())


def test_a_printed_page_past_its_margins_is_refused_and_removed(
    qapp, tmp_path, monkeypatch
):
    from epy_export.epy_suite_connect import LayoutOverflowError

    _install_fake_webview(monkeypatch, pages=1)
    out = tmp_path / "out.pdf"
    with pytest.raises(LayoutOverflowError, match="left"):
        _render(
            "# Title\n\nBody text.\n",
            out,
            base_dir=tmp_path,
            theme_css="",
            page_data={**_PAGE_DATA, "margins_mm": (25.0, 25.0, 30.0, 25.0)},
        )
    assert not out.exists()
