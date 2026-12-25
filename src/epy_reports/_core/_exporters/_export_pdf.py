"""Headless Markdown -> PDF rendering for the scriptable API.

Two-pass Paged.js print flow (theme page background, header/footer, grayscale
watermark and document metadata stamped in) so ``Report.to_pdf`` produces the
same PDF the interactive editor does — including index page numbers
(TOC/LOF/LOT/LOE) and cover-aware, section-restarting numbering. The first
pass records the physical page of every anchored heading/figure/table/equation
as a PDF named destination; the index placeholders are filled from that map,
the body is renumbered from 1, and a second pass prints the final PDF. Falls
back to a single pass when the Qt build emits no named destinations. Requires
PySide6; the Qt import is deferred to call time.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from epy_export.epy_suite_connect import (
    fit_dom_elements,
    is_truthy,
    parse_front_matter,
    parse_header_cells,
    require_dom_fits,
    require_pdf_fits,
)

PAGE_BOX = ".pagedjs_page_content"
"""The area of a paginated page that the document's content must stay in."""


def fit_and_check_pages(
    evaluate: Callable[[str], object],
    page_data: Mapping[str, Any],
    source: str,
) -> None:
    """Scale what is too wide on the paginated pages, then refuse the rest.

    Raises:
        LayoutOverflowError: Naming page, element and overshoot.
    """
    fit_dom_elements(evaluate, PAGE_BOX, min_font_pt=page_data["min_font_pt"])
    require_dom_fits(evaluate, PAGE_BOX, source=source)


def check_printed_pages(
    pdf_path: Path, page_data: Mapping[str, Any], *, has_cover: bool
) -> None:
    """Refuse a printed body that leaves the margins of its identity.

    Raises:
        LayoutOverflowError: Naming page, element and overshoot.
    """
    require_pdf_fits(
        pdf_path,
        margins_mm=page_data["margins_mm"],
        two_sided=page_data["two_sided"],
        bleed_pages=(1,) if has_cover else (),
    )


def render_report_pdf(
    source: str,
    out_path: Path,
    *,
    base_dir: Path | None,
    theme_css: str,
    page_chrome: str,
    page_data: Mapping[str, Any],
    language: str,
    page_bg: str = "",
    timeout_ms: int = 60000,
) -> None:
    """Render Markdown ``source`` to a paginated PDF via Paged.js.

    Runs the two-pass flow the interactive editor uses: a first export pass
    records the physical page of every anchored heading/figure/table/equation
    (Qt names them as PDF destinations), the index placeholders are filled
    from that map and the body is renumbered from 1, then a second pass prints
    the final PDF. Footer/header numbering restarts per ``[[section-roman]]`` /
    ``[[section-arabic]]`` boundary. When the Qt build emits no named
    destinations the first pass is kept as-is (single-pass fallback).

    The sheet, the margins, the running header and footer, the page breaks
    and the caption sides come from the identity (``page_chrome`` and
    ``page_data``, both read from the owner); the front matter ``page-size``
    and ``margin`` keys do not drive this export.

    A ``cover-pdf`` declared in the front matter is joined at the front
    after the stamping, so it carries no page number; ``annexes`` are
    joined at the back before it, so they are numbered in continuity
    with the body, under a generated section that enters the index.

    Args:
        source: The Markdown document.
        out_path: Where the PDF is written.
        base_dir: Directory the document's relative paths resolve from.
        theme_css: The document CSS of the identity.
        page_chrome: ``epy_export``'s ``page_chrome_css`` of the identity.
        page_data: ``epy_export``'s ``page_chrome_data`` of the identity:
            sheet, margins and smallest legible size.
        language: ``es`` or ``en``, the language of the stamped fixed words.
        page_bg: The page background colour painted edge to edge.
        timeout_ms: Per-pass Paged.js timeout.

    Raises:
        FileNotFoundError: When a declared cover or annex is not on
            disk. Raised before rendering starts.
        ValueError: When either key is present and declares nothing.
        RuntimeError: When the Paged.js export does not complete.
        LayoutOverflowError: When an element leaves the page. No PDF is
            left behind.
    """
    import shutil  # noqa: PLC0415

    # The stamping lives once, in epy_export, reached through its door.
    # Bound to the old local name so the seven call sites below read as
    # they did.
    from epy_export import epy_suite_connect as _pdf_footer  # noqa: PLC0415
    from epy_export.epy_suite_connect import (  # noqa: PLC0415
        application,
        eval_js,
        pump,
        release_view,
        remove_temp,
    )
    from PySide6.QtCore import (  # noqa: PLC0415
        QElapsedTimer,
        QEventLoop,
        QMarginsF,
        QSizeF,
        Qt,
        QUrl,
    )
    from PySide6.QtGui import QPageLayout, QPageSize  # noqa: PLC0415
    from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: PLC0415

    from epy_reports._core._exporters._attachments import (  # noqa: PLC0415
        resolve_pdf_attachments,
    )
    from epy_reports._core._exporters._renderer import (  # noqa: PLC0415, E501
        append_annex_section,
        inject_page_numbers,
        render_markdown,
    )

    meta = parse_front_matter(source)
    lang = language
    has_cover = is_truthy(meta.get("cover"))

    # Read before rendering: a mistyped path costs a message here, and
    # two Paged.js passes if it is discovered at the joining step.
    cover_pdf, annex_pdfs = resolve_pdf_attachments(meta, base_dir)
    if annex_pdfs:
        source = append_annex_section(source, lang)

    app = application()
    export_html = render_markdown(
        source, base_dir=base_dir, theme_css=theme_css,
        for_export=True, page_chrome=page_chrome,
    )

    view = QWebEngineView()
    view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    view.resize(820, 1060)
    view.show()

    layout = QPageLayout(
        QPageSize(QSizeF(*page_data["sheet_mm"]), QPageSize.Unit.Millimeter),
        QPageLayout.Orientation.Portrait,
        QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter,
    )

    def print_html(html: str, out_pdf: Path) -> bool:
        """Load ``html``, wait for Paged.js, then print to ``out_pdf``."""
        tmp = out_pdf.with_suffix(".tmp.html")
        tmp.write_text(html, encoding="utf-8")
        loaded = {"ok": False}
        state = {"printed": False, "ok": False}
        load_conn = view.loadFinished.connect(
            lambda ok: loaded.__setitem__("ok", ok)
        )
        view.load(QUrl.fromLocalFile(str(tmp.resolve())))
        timer = QElapsedTimer()
        timer.start()
        while not loaded["ok"] and timer.elapsed() < timeout_ms:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
        while eval_js(
            app, view.page(), "window._paged_done === true"
        ) is not True and (timer.elapsed() < timeout_ms):
            pump(app, 150)
        pump(app, 200)
        fit_and_check_pages(
            lambda script: eval_js(app, view.page(), script),
            page_data,
            str(out_path),
        )
        print_conn = view.page().pdfPrintingFinished.connect(
            lambda _p, ok: (
                state.__setitem__("ok", ok),
                state.__setitem__("printed", True),
            )
        )
        view.page().printToPdf(str(out_pdf), layout)
        while not state["printed"] and timer.elapsed() < timeout_ms + 10000:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
        view.loadFinished.disconnect(load_conn)
        view.page().pdfPrintingFinished.disconnect(print_conn)
        remove_temp(tmp, lambda ms: pump(app, ms))
        return bool(state["ok"]) and out_pdf.exists()

    pass1 = out_path.with_suffix(".pass1.pdf")
    segments: list[tuple[int, str]] | None = None
    start_page = 1
    try:
        if not print_html(export_html, pass1):
            raise RuntimeError("PDF export failed (Paged.js pass 1)")
        anchors = _pdf_footer.extract_anchor_pages(pass1)
        content = {
            a: p for a, p in anchors.items()
            if not a.startswith("epy-section-")
        }
        segments = sorted(
            (p, "roman" if a.startswith("epy-section-roman-") else "arabic")
            for a, p in anchors.items()
            if a.startswith(("epy-section-roman-", "epy-section-arabic-"))
        ) or None
        if content:
            # Index blocks emit only links, so every destination is body
            # content; the smallest is the first content page. Cover +
            # TOC/LOF/LOT/LOE before it are unnumbered front matter and the
            # body is renumbered from 1.
            start_page = min(content.values())
            html2 = inject_page_numbers(export_html, anchors, start_page - 1)
            if not print_html(html2, out_path):
                raise RuntimeError("PDF export failed (Paged.js pass 2)")
        else:
            # No named destinations (older Qt): keep pass 1 and stamp from the
            # page after the cover when present.
            shutil.copyfile(pass1, out_path)
            start_page = 2 if has_cover else 1
            segments = None
        try:
            check_printed_pages(out_path, page_data, has_cover=has_cover)
        except Exception:
            out_path.unlink()
            raise
    finally:
        release_view(view)
        pass1.unlink(missing_ok=True)

    if not out_path.exists():
        raise RuntimeError("PDF export failed (Paged.js did not complete)")

    # Stamp overlays (best-effort) on a temp copy, then move into place.
    work = Path(tempfile.mkdtemp(prefix="epy_reports_pdf_")) / "out.pdf"
    work.write_bytes(out_path.read_bytes())
    try:
        # BEFORE the stamping, which is what numbers these pages: the
        # annexes are part of the document, so the footer that follows
        # counts them in continuity with the body.
        if annex_pdfs:
            _pdf_footer.append_pdf(work, annex_pdfs)
        if page_bg:
            _pdf_footer.add_page_background(work, page_bg)
        watermark = (meta.get("watermark") or "").strip()
        if watermark:
            wm = Path(watermark)
            if not wm.is_absolute() and base_dir is not None:
                wm = base_dir / watermark
            if wm.is_file():
                _pdf_footer.add_watermark(work, wm)
        header_cells = parse_header_cells(meta.get("header"))
        if any(header_cells):
            _pdf_footer.add_header(
                work,
                header_cells,
                min_font_pt=page_data["min_font_pt"],
                lang=lang,
                start_page=start_page,
            )
        footer_text = meta.get("footer", "")
        page_numbers = is_truthy(meta.get("page-numbers"))
        if footer_text or page_numbers:
            _pdf_footer.add_footer(
                work, footer_text, page_numbers=page_numbers,
                min_font_pt=page_data["min_font_pt"],
                lang=lang, start_page=start_page, segments=segments,
            )
        _pdf_footer.add_metadata(
            work,
            title=meta.get("title", ""),
            author=meta.get("author", ""),
            subject=meta.get("subtitle", ""),
            keywords=meta.get("keywords", ""),
            rights=meta.get("copyright", ""),
            creator="epy_reports",
            producer="epy_reports — ANM Ingeniería",
        )
        # AFTER the stamping, which is what keeps this page out of the
        # numbering: the reader's cover template is front matter, and
        # the body was already renumbered from 1, so the pages the
        # index declares do not move.
        if cover_pdf is not None:
            _pdf_footer.prepend_pdf(work, cover_pdf)
        out_path.write_bytes(work.read_bytes())
    finally:
        shutil.rmtree(work.parent, ignore_errors=True)
