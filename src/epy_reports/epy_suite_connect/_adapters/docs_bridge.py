"""Bridge module between epy_reports and the optional epy_docs package.

Independence contract
---------------------
This is the **only** module in epy_reports that may reference
``epy_docs``, and it no longer reaches it directly: ``epy_export`` owns
the engine catalog, the availability route and the render, and this
module is the thin layer that speaks epy_reports' vocabulary to it.

That indirection is not ceremony. Deciding whether the engine is here
by importing it HERE has a permanently wrong answer inside a frozen
bundle -- PyInstaller closes ``sys.path`` to the bundle, so a package
installed in the user's own Python is invisible however the spec is
written -- and this menu entry was greyed out in every shipped
executable from the first release until that moved. ``epy_export``
answers about the MACHINE and renders in the interpreter ePy Studio
found when it has to.

Usage example::

    from epy_reports.epy_suite_connect._adapters.docs_bridge import (
        epy_docs_available,
        render_document,
    )

    if epy_docs_available():
        produced = render_document(
            source_path=Path("report.qmd"),
            layout="corporate",
            document_type="report",
            output_dir=Path("results"),
            pdf=True,
            html=True,
        )
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from epy_export.epy_suite_connect import (
    DOCUMENT_TYPES,
    EngineUnavailableError,
    RenderOptions,
    appearances,
    format_ids,
    load_backend,
    read_identity,
    render,
)
from epy_export.epy_suite_connect import docs_asset as _shared_docs_asset
from epy_export.epy_suite_connect import (
    engine_available as available,
)

ENGINE_ID = "docs"
IDENTITY_DOOR = "epy_docs.epy_suite_connect"
"""The door through which ePy Docs publishes identities and page formats."""
"""The engine this bridge speaks for, as the shared catalog names it."""
STANDARD_FORMAT = "report"
"""Page-format id of the plain page: the report profile, which declares no
composition. ``epy_export``'s ``format_ids`` publishes it with the composed
formats."""

# One condition, one name. "epy_docs is not installed" was raised here
# as its own class and by epy_export as another, and a caller cannot
# know which of two unrelated types to catch: it catches one and the
# other escapes into a dialog as an unhandled exception. The name is
# kept because it is the word this package's callers already use.
BridgeUnavailableError = EngineUnavailableError


def epy_docs_available() -> bool:
    """Return whether this machine can render through epy_docs.

    Asks the shared route, which answers about the MACHINE rather than
    about this process's import path: inside the frozen bundle the
    engine can never be imported, and ePy Studio publishes the
    interpreter that carries it.

    Returns:
        Whether the engine can be reached at all. Nothing is imported
        and no subprocess is started, so this stays cheap enough to
        build a menu with.
    """
    return available(ENGINE_ID)


def list_layouts() -> list[str]:
    """Return the layout names this family publishes.

    Read from the shared vocabulary rather than from the engine. A
    dialog that asked the ENGINE could not be built at all inside the
    bundle, where the engine cannot be imported -- which is the second
    reason this export entry was unreachable.

    Returns:
        The layout names, in the order epy_docs publishes them.
    """
    return list(appearances())


@dataclass(frozen=True)
class FontFiles:
    """The files of one font role, as the identity door resolved them.

    Attributes:
        family: CSS family name of the role's font.
        faces: Catalogue style (``regular``, ``bold``, ``italic``,
            ``bold_italic``) to the verified font file.
    """

    family: str
    faces: Mapping[str, Path]


@dataclass(frozen=True)
class LayoutIdentity:
    """One identity as its owner publishes it: layout and resolved fonts.

    Attributes:
        layout_id: The identity id.
        layout: The validated layout mapping (palette, fonts, headings,
            tables, callouts, decorations...).
        fonts: Font role to its resolved files.
    """

    layout_id: str
    layout: Mapping[str, Any]
    fonts: Mapping[str, FontFiles]


def load_identity(layout_id: str) -> LayoutIdentity:
    """Read one identity from ePy Docs, the only owner of the layouts.

    Args:
        layout_id: An id from :func:`list_layouts`.

    Returns:
        The identity, with every font role resolved to catalogue files.

    Raises:
        BridgeUnavailableError: Naming what is missing, when ePy Docs
            cannot be reached.
    """
    door = load_backend(
        IDENTITY_DOOR, why="read the report identity (layout and fonts)"
    )
    return read_identity(door, layout_id, LayoutIdentity, FontFiles)


def docs_asset(asset_id: str) -> Path:
    """Return one bundled asset of ePy Docs, resolved by id and hash-verified.

    ePy Docs owns the citation styles (``csl_*``) and the Word reference
    documents (``docx_*``); this package carries neither.

    Args:
        asset_id: An id of the owner's asset catalogue, for example
            ``csl_ieee`` or ``docx_corporate``.

    Returns:
        The absolute path of the file.

    Raises:
        BridgeUnavailableError: Naming what is missing, when ePy Docs
            cannot be reached.
    """
    door = load_backend(IDENTITY_DOOR, why=f"resolve the asset {asset_id!r}")
    return _shared_docs_asset(door, asset_id)


def docx_reference(layout_id: str) -> Path | None:
    """Return the Word reference document of a layout, or ``None``.

    Args:
        layout_id: The layout the document is rendered in.

    Returns:
        The path of ``docx_<layout_id>`` when the owner publishes one;
        ``None`` when the owner declares no Word reference for the layout.

    Raises:
        BridgeUnavailableError: Naming what is missing, when ePy Docs
            cannot be reached.
    """
    asset_id = f"docx_{layout_id}"
    door = load_backend(
        IDENTITY_DOOR, why=f"find the Word reference of {layout_id!r}"
    )
    if asset_id not in door.asset_catalog("templates")["assets"]:
        return None
    return _shared_docs_asset(door, asset_id)


def symbol_categories(language: str) -> tuple[Any, ...]:
    """Return the LaTeX symbol palette from its only owner, ePy Docs.

    Args:
        language: ``es`` or ``en``; names and tooltips come in it.

    Returns:
        The owner's ``SymbolCategory`` records (``category_id``,
        ``name``, ``symbols`` of ``label``/``latex``/``tooltip``).

    Raises:
        BridgeUnavailableError: When ePy Docs cannot be reached.
    """
    door = load_backend(IDENTITY_DOOR, why="read the LaTeX symbol palette")
    return tuple(door.latex_symbol_categories(language))


def symbol_count() -> int:
    """Return how many symbols the owner's palette holds.

    Raises:
        BridgeUnavailableError: When ePy Docs cannot be reached.
    """
    door = load_backend(IDENTITY_DOOR, why="count the LaTeX symbols")
    return int(door.latex_symbol_count())


def find_symbols(needle: str, language: str) -> tuple[tuple[str, Any], ...]:
    """Return ``(category_id, symbol)`` pairs matching ``needle``.

    Raises:
        BridgeUnavailableError: When ePy Docs cannot be reached.
    """
    door = load_backend(IDENTITY_DOOR, why="search the LaTeX symbols")
    return tuple(door.find_latex_symbols(needle, language))


def diagram_kind_of(source: str) -> str:
    """Return the kind of ePy Docs diagram a Mermaid-style source is.

    Args:
        source: The text between the fences of a ``mermaid`` block.

    Returns:
        The kind id the owner decides.

    Raises:
        ValueError: The owner's refusal, unchanged, when the source is
            empty, opens as no kind, or fits several.
        BridgeUnavailableError: When ePy Docs cannot be reached.
    """
    door = load_backend(IDENTITY_DOOR, why="decide the kind of a diagram")
    return str(door.diagram_kind_of(source))


def applicable_page_formats() -> list[str]:
    """Return the page formats this application can apply end to end.

    A page format is applicable when the thumbnail gallery lists it (the
    preview composes it) AND the generic writer builds it as a document
    kind (the export applies it).

    Returns:
        The format ids, in the gallery's own order.
    """
    writable = set(DOCUMENT_TYPES)
    return [fmt for fmt in format_ids() if fmt in writable]


def list_document_types() -> list[str]:
    """Return the document kinds the generic writer can build.

    Returns:
        The kinds, in the order the family publishes them.
    """
    return list(DOCUMENT_TYPES)


def render_document(
    source_path: Path,
    layout: str,
    document_type: str,
    output_dir: Path,
    pdf: bool,
    html: bool,
    docx: bool = False,
) -> list[Path]:
    """Render ``source_path`` through epy_docs and return what it made.

    Args:
        source_path: Absolute path to the ``.md`` or ``.qmd`` source.
        layout: Layout name as returned by :func:`list_layouts`.
        document_type: Document kind as returned by
            :func:`list_document_types`.
        output_dir: Directory for the rendered output; created when
            absent.
        pdf: When ``True``, request PDF output.
        html: When ``True``, request HTML output.
        docx: When ``True``, request Word (.docx) output.

    Returns:
        One path per format produced. The paths are checked to exist
        before this returns: the engine reports success and writes
        nothing when Quarto is missing, so its own answer is not
        evidence.

    Raises:
        BridgeUnavailableError: When the engine cannot be reached.
        RenderFailedError: When it ran and produced nothing sound.
        ValueError: When no format was asked for, or the layout or the
            document kind is not one the family publishes.

    Note:
        ``source_kind`` is fixed to ``"quarto"`` because that is the
        entry point this bridge has always used. It is declared rather
        than guessed from the suffix: the two entry points are different
        methods on the writer, and a Quarto source fed to the Markdown
        reader leaks its directives into the body as literal text.
    """
    if not epy_docs_available():
        # Said here rather than left to the dispatcher. Its message is
        # right for a caller ("install it, or choose another engine")
        # and wrong for a reader: this engine is not something you
        # install, it is something you buy, and the distinction between
        # "not bought" and "broken install" is the difference between
        # two completely different actions.
        raise BridgeUnavailableError(
            "ePy Docs is not available on this machine. It is a "
            "commercial add-on by ANM Ingenieria: "
            "https://www.anmingenieria.com/"
        )
    formats = [
        name
        for name, wanted in (("pdf", pdf), ("html", html), ("docx", docx))
        if wanted
    ]
    return render(
        source_path,
        output_dir,
        engine_id=ENGINE_ID,
        formats=formats,
        options=RenderOptions(
            appearance=layout,
            document_type=document_type,
            source_kind="quarto",
        ),
    )
