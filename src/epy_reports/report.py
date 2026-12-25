"""Report facade: one report source that exports to HTML, Word and PDF.

Moved out of the package facade (which is a wrap).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from epy_reports.epy_suite_connect._adapters.docs_bridge import (
    STANDARD_FORMAT,
    docx_reference,
)


def _first_theme_id() -> str:
    """Return the first identity ePy Docs publishes."""
    from epy_reports._core._exporters import _themes as themes  # noqa: PLC0415

    return themes.first_id()


class Report:
    """One report source that exports to HTML, Word and PDF."""

    def __init__(
        self,
        source: str,
        base_dir: Path | None = None,
        theme: str | None = None,
        page_format: str = STANDARD_FORMAT,
    ) -> None:
        """Build a report from Quarto/Markdown ``source``.

        ``theme`` is an identity id and ``page_format`` a format id, both
        as ePy Docs publishes them (``report`` is the plain page). Left
        out, ``theme`` is the first identity ePy Docs publishes.
        """
        self.source = source
        self.base_dir = base_dir
        self.theme_id = theme if theme is not None else _first_theme_id()
        self.page_format = page_format

    @classmethod
    def from_file(
        cls,
        path: str | Path,
        theme: str | None = None,
        page_format: str = STANDARD_FORMAT,
    ) -> Report:
        """Build a report by reading a Markdown file."""
        p = Path(path)
        return cls(
            p.read_text(encoding="utf-8"),
            base_dir=p.parent,
            theme=theme,
            page_format=page_format,
        )

    @classmethod
    def from_traces(
        cls,
        traces_file: str | Path,
        level: str,
        *,
        title: str,
        language: str,
        unit_system: str,
        theme: str | None = None,
        page_format: str = STANDARD_FORMAT,
    ) -> Report:
        """Build a report from the calculation traces of ``epy_analysis``.

        Args:
            traces_file: A ``trazas_<version>.epyson`` file.
            level: ``basic``, ``expanded`` or ``step_by_step``.
            title: The document title (its single H1; sections number from 1).
            language: ``es`` or ``en``.
            unit_system: The unit system the results are shown in.
            theme: An identity id; the first one published when left out.
            page_format: A page format id.

        Returns:
            A report whose source is the traces at that level; every step
            carries the citation of its source.

        Raises:
            ValueError: ``level`` is not a report level.
            BackendUnavailableError: ``epy_analysis`` cannot be reached.
        """
        from epy_export.epy_suite_connect import (  # noqa: PLC0415
            page_text_block,
        )

        from epy_reports.epy_suite_connect._adapters.analysis_bridge import (  # noqa: PLC0415
            trace_markdown,
        )

        text_width_mm, font_size_pt, _ = page_text_block(
            theme or _first_theme_id(), page_format
        )
        source = trace_markdown(
            traces_file,
            level,
            language=language,
            unit_system=unit_system,
            text_width_mm=text_width_mm,
            font_size_pt=font_size_pt,
        )
        return cls(
            f"# {title}\n\n{source}",
            base_dir=Path(traces_file).parent,
            theme=theme,
            page_format=page_format,
        )

    def _theme(self):
        """Return the active Theme object, laid out in the page format."""
        from epy_reports._core._exporters import (
            _themes as themes,  # noqa: PLC0415
        )

        return themes.with_format(themes.get(self.theme_id), self.page_format)

    def _theme_css(self) -> str:
        """Return the document CSS for the active theme."""
        from epy_reports._core._utils._design import (
            document_css,  # noqa: PLC0415
        )

        return document_css(self._theme())

    def to_html(self, path: str | Path, *, continuous: bool = True) -> Path:
        """Write a self-contained HTML page (continuous web document)."""
        from epy_reports._core._exporters._renderer import (
            render_markdown,  # noqa: PLC0415
        )

        html = render_markdown(
            self.source,
            base_dir=self.base_dir,
            theme_css=self._theme_css(),
            continuous=continuous,
            embed_images=True,
        )
        out = Path(path)
        out.write_text(html, encoding="utf-8")
        return out

    def _reference_doc(self) -> Path | None:
        """Resolve the Word reference doc ePy Docs publishes for the theme.

        Returns:
            The path of ``docx_<theme>``, or ``None`` when the owner
            declares no Word reference for this theme.

        Raises:
            BackendUnavailableError: ePy Docs cannot be reached.
        """
        return docx_reference(self.theme_id)

    def to_docx(self, path: str | Path) -> Path:
        """Write a Word document (Markdown engine + theme reference doc)."""
        from epy_reports._core._exporters._renderer import (
            export_docx,  # noqa: PLC0415
        )

        out = Path(path)
        export_docx(
            self.source,
            out,
            base_dir=self.base_dir,
            reference_doc=self._reference_doc(),
        )
        return out

    def to_pdf(
        self,
        path: str | Path,
        *,
        language: str,
        fields: Mapping[str, str],
        timeout_ms: int = 60000,
    ) -> Path:
        """Write a paginated PDF via Paged.js (needs PySide6).

        The page carries the running header and footer of the identity, so
        the document fields those slots print are required.

        Args:
            path: Where the PDF is written.
            language: ``es`` or ``en``, the language of the fixed words.
            fields: The document fields the identity's header and footer
                tokens read (for example ``project_code``, ``chapter``,
                ``revision``, ``date``, ``client``, ``version``,
                ``author``, as the identity's profile requires).
            timeout_ms: Per-pass Paged.js timeout.

        Returns:
            ``path`` as a ``Path``.

        Raises:
            Exception: The identity's door refuses, by name, a language it
                does not publish or a field a header or footer token needs
                that ``fields`` does not carry; no PDF is started.
        """
        from epy_export.epy_suite_connect import (  # noqa: PLC0415
            page_chrome_css,
            page_chrome_data,
        )

        from epy_reports._core._exporters._export_pdf import (  # noqa: PLC0415
            render_report_pdf,
        )

        chrome = page_chrome_css(
            self.theme_id, self.page_format, language=language, fields=fields
        )
        out = Path(path)
        render_report_pdf(
            self.source,
            out,
            base_dir=self.base_dir,
            theme_css=self._theme_css(),
            page_chrome=chrome,
            page_data=page_chrome_data(
                self.theme_id,
                self.page_format,
                language=language,
                fields=fields,
            ),
            language=language,
            page_bg=self._theme().css_vars.get("bg", ""),
            timeout_ms=timeout_ms,
        )
        return out
