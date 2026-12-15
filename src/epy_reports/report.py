"""Report facade: one report source that exports to HTML, Word and PDF.

Moved out of the package facade (which is a wrap).
"""

from __future__ import annotations

from pathlib import Path

from epy_reports.epy_suite_connect._adapters.docs_bridge import STANDARD_FORMAT


def _first_theme_id() -> str:
    """Return the first identity ePy Docs publishes."""
    from epy_reports._core._export import _themes as themes  # noqa: PLC0415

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

    def _theme(self):
        """Return the active Theme object, laid out in the page format."""
        from epy_reports._core._export import (
            _themes as themes,  # noqa: PLC0415
        )

        return themes.with_format(
            themes.get(self.theme_id), self.page_format
        )

    def _theme_css(self) -> str:
        """Return the document CSS for the active theme."""
        from epy_reports._core._utils._design import (
            document_css,  # noqa: PLC0415
        )

        return document_css(self._theme())

    def to_html(self, path: str | Path, *, continuous: bool = True) -> Path:
        """Write a self-contained HTML page (continuous web document)."""
        from epy_reports._core._export._renderer import (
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
        """Resolve the bundled Word reference doc for the active theme."""
        from importlib import resources  # noqa: PLC0415

        try:
            anchor = resources.files(
                "epy_reports._config._templates"
            ).joinpath(f"{self.theme_id}.docx")
            with resources.as_file(anchor) as p:
                return Path(p) if Path(p).is_file() else None
        except (FileNotFoundError, ModuleNotFoundError, OSError):
            return None

    def to_docx(self, path: str | Path) -> Path:
        """Write a Word document (Pandoc + the theme reference doc)."""
        from epy_reports._core._export._renderer import (
            export_docx,  # noqa: PLC0415
        )

        out = Path(path)
        export_docx(
            self.source, out, base_dir=self.base_dir,
            reference_doc=self._reference_doc(), theme_css=self._theme_css(),
        )
        return out

    def to_pdf(self, path: str | Path, *, timeout_ms: int = 60000) -> Path:
        """Write a paginated PDF via Paged.js (needs PySide6)."""
        from epy_reports._core._export._export_pdf import (
            render_report_pdf,  # noqa: PLC0415
        )

        out = Path(path)
        render_report_pdf(
            self.source,
            out,
            base_dir=self.base_dir,
            theme_css=self._theme_css(),
            page_bg=self._theme().css_vars.get("bg", ""),
            timeout_ms=timeout_ms,
        )
        return out
