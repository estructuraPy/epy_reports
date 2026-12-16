"""The reader's own PDF pages declared in the front matter.

The snippet palette and the front-matter readers are the family's, owned
by ``epy_export`` and reached through its door; what stays here is the one
step that is this application's: resolving the cover and annex PDFs.
"""

from __future__ import annotations

from pathlib import Path

from epy_export import require_pdfs
from epy_export.epy_suite_connect import parse_path_list


def resolve_pdf_attachments(
    meta: dict[str, str], base_dir: Path | None
) -> tuple[Path | None, list[Path]]:
    """Resolve the reader's own PDF pages declared in the front matter.

    Two keys, resolved relative to the document exactly as ``watermark``
    is: ``cover-pdf`` names one PDF template that becomes the opening
    page, and ``annexes`` names the PDFs appended at the back.

    Where each one is joined is what decides the numbering, and that is
    the export path's business, not this function's. This one only says
    which files were asked for -- and refuses now, before a minute of
    rendering, if any of them is not there.

    Args:
        meta: Parsed front matter.
        base_dir: The document's directory; relative paths resolve
            against it.

    Returns:
        The cover, or ``None``, and the annexes in the declared order.

    Raises:
        ValueError: When ``annexes`` is present and declares nothing,
            which is what a YAML block sequence looks like to a reader
            that only sees a key's own line. Reading that as "no
            annexes" would export a document missing pages its author
            asked for, and it would be discovered by whoever received
            it. An empty list is written ``[]``, which is what the
            document properties dialog writes when the field is
            cleared, and it is not this mistake.

            ``cover-pdf`` is not held to the same rule: it takes one
            path, so an empty value is not a dropped block sequence --
            it is how "no cover" is spelled.
        FileNotFoundError: Naming every declared file that is missing.
    """

    def _resolved(value: str) -> Path:
        candidate = Path(value)
        if not candidate.is_absolute() and base_dir is not None:
            candidate = base_dir / candidate
        return candidate

    if "annexes" in meta and not str(meta.get("annexes") or "").strip():
        raise ValueError(
            "Front matter 'annexes:' declares nothing. Only a key's own "
            "line is read, so a YAML block sequence (one '- path' per "
            "line) never arrives. Write it on the key's line: annexes: "
            "[one.pdf, two.pdf] -- or annexes: [] for none."
        )

    cover_value = str(meta.get("cover-pdf") or "").strip()
    cover = _resolved(cover_value) if cover_value else None
    annexes = [
        _resolved(item) for item in parse_path_list(meta.get("annexes"))
    ]
    require_pdfs([*annexes, *([cover] if cover is not None else [])])
    return cover, annexes
