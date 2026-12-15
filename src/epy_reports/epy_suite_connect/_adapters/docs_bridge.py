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

from epy_export import (
    DOCUMENT_TYPES,
    EngineUnavailableError,
    RenderOptions,
    appearances,
    available,
    load_backend,
    render,
)

ENGINE_ID = "docs"
IDENTITY_DOOR = "epy_docs.epy_suite_connect"
"""The door through which ePy Docs publishes identities and page formats."""
STANDARD_FORMAT = "standard"
"""Page-format id of the plain page: the absence of a composition."""
"""The engine this bridge speaks for, as the shared catalog names it."""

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
    layout = door.load_layout(layout_id)
    resolved = door.resolve_fonts(layout)
    fonts = {
        role: FontFiles(family=font.family, faces=dict(font.faces))
        for role, font in resolved.roles.items()
    }
    return LayoutIdentity(layout_id=layout_id, layout=layout, fonts=fonts)


def list_page_formats() -> list[str]:
    """Return the page formats ePy Docs publishes, standard page first.

    A page format is a document profile that declares a composition
    (``flow``, ``panels`` or ``form``); the standard page declares none.

    Returns:
        :data:`STANDARD_FORMAT` followed by the composed format ids.

    Raises:
        BridgeUnavailableError: When ePy Docs cannot be reached.
    """
    door = _identity_door()
    composed = [
        profile_id
        for profile_id in door.list_document_profile_ids()
        if "composition" in door.load_document_profile(profile_id)
    ]
    return [STANDARD_FORMAT, *composed]


def load_page_format(format_id: str) -> Mapping[str, Any]:
    """Read one composed page format (a document profile) from its owner.

    Args:
        format_id: A composed id from :func:`list_page_formats`.

    Returns:
        The validated profile mapping.

    Raises:
        ValueError: When ``format_id`` is the standard page, which has no
            composition to read.
        BridgeUnavailableError: When ePy Docs cannot be reached.
    """
    if format_id == STANDARD_FORMAT:
        raise ValueError(
            "the standard page declares no composition to load"
        )
    return _identity_door().load_document_profile(format_id)


def _identity_door() -> Any:
    """Return the ePy Docs identity door, or raise naming what is missing."""
    return load_backend(
        IDENTITY_DOOR, why="read the page formats (document profiles)"
    )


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
