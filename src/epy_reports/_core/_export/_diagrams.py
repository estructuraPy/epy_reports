"""Diagram fenced blocks of the preview and the exports, drawn by their owner.

The diagram vocabulary has one owner, ePy Docs (the kinds it publishes are
flowchart, gantt, mindmap, sequence, state, swimlane, timeline, tree, class,
er and pie), reached through ``epy_export``. This library draws nothing of
its own:

* A fence named after a kind (```` ```flowchart ````) is expanded to the
  owner's static drawing (:func:`expand_owner_diagrams`) or, for Word, to
  an image file (:func:`expand_owner_diagram_images`).
* A ```` ```mermaid ```` fence is read as the kind the owner decides from
  its source (``diagram_kind_of``); an ambiguous source is refused with the
  owner's own message, never guessed.
* A ```` ```nomnoml ```` fence is refused by name: the UML class boxes it
  drew are the owner's ``class`` kind, written in Mermaid ``classDiagram``
  syntax.
"""

from __future__ import annotations

import re
from pathlib import Path

from epy_export.epy_suite_connect import (
    DiagramError,
    diagram_image_owner,
    diagram_owner,
    expand_diagram_blocks,
    expand_diagram_blocks_as_images,
    identity_ids,
)

from epy_reports.epy_suite_connect._adapters.docs_bridge import (
    diagram_kind_of,
    epy_docs_available,
)

_LEGACY_FENCE_RE = re.compile(
    r"^[ \t]*`{3,}[ \t]*\{?\.?(?P<engine>mermaid|nomnoml)[^\n}]*\}?[ \t]*\n"
    r"(?P<body>.*?)\n[ \t]*`{3,}[ \t]*$",
    re.MULTILINE | re.DOTALL,
)

_OWNER_FENCE_RE = re.compile(
    r"^[ \t]*`{3,}[ \t]*\{?\.?(?P<form>mermaid|nomnoml|diagram)\b",
    re.MULTILINE,
)
MISSING_OWNER = "epy_docs diagram renderer not installed"

_active: str | None = None


def _refuse_without_owner(source: str) -> None:
    """Refuse, by name, a document that asks for a diagram it cannot draw.

    Raises:
        DiagramError: When ``source`` holds a ``mermaid``, ``nomnoml`` or
            ``diagram <kind>`` fence and ePy Docs is not installed. A
            diagram is never skipped without a word.
    """
    found = _OWNER_FENCE_RE.search(source)
    if found is not None:
        line = source.count("\n", 0, found.start()) + 1
        raise DiagramError(
            f"{found.group('form')} diagram at line {line}: "
            f"{MISSING_OWNER} (install epy_export[docs])"
        )


def set_identity(theme_id: str) -> None:
    """Remember the theme in force as the identity diagrams are drawn with.

    A custom theme is no identity of the owner, so it leaves the first
    identity the owner publishes in force.
    """
    global _active
    _active = theme_id if theme_id in identity_ids() else None


def diagram_identity() -> str:
    """Return the identity the owner's diagrams are drawn with."""
    return _active if _active is not None else identity_ids()[0]


def _owner_fence(source: str, match: re.Match[str]) -> str:
    """Return the owner-kind fence that replaces one legacy fence.

    Raises:
        DiagramError: Naming the line, for ``nomnoml`` or for a source the
            owner cannot place (its refusal is carried unchanged).
    """
    line = source.count("\n", 0, match.start()) + 1
    engine = match.group("engine")
    if engine == "nomnoml":
        raise DiagramError(
            f"nomnoml diagram at line {line}: nomnoml is not drawn here; "
            "write it as a class diagram (a ```class fence with Mermaid "
            "classDiagram source)"
        )
    body = match.group("body")
    try:
        kind = diagram_kind_of(body)
    except ValueError as error:
        raise DiagramError(
            f"mermaid diagram at line {line}: {error}"
        ) from error
    return f"```{kind}\n{body}\n```"


def read_legacy_fences(source: str) -> str:
    """Return ``source`` with each ``mermaid`` fence named after its kind.

    Raises:
        DiagramError: Naming the line of a ``nomnoml`` fence, or of a
            ``mermaid`` source the owner refuses.
    """
    return _LEGACY_FENCE_RE.sub(lambda m: _owner_fence(source, m), source)


def expand_owner_diagrams(source: str, language: str) -> str:
    """Replace the diagram fences by the owner's static raw-HTML fences.

    Args:
        source: The Markdown body.
        language: ``"es"`` or ``"en"``, the language of the drawing's text.

    Returns:
        The Markdown with each diagram fence expanded; unchanged when it
        holds no diagram fence.

    Raises:
        DiagramError: Naming the line and kind of a fence the owner
            rejects, or the missing renderer when ePy Docs is not
            installed and the Markdown holds a ``mermaid``, ``nomnoml`` or
            ``diagram`` fence.
    """
    if not epy_docs_available():
        _refuse_without_owner(source)
        return source
    return expand_diagram_blocks(
        read_legacy_fences(source),
        diagram_owner(),
        diagram_identity(),
        language,
        searchable=True,
    )


def expand_owner_diagram_images(
    source: str, language: str, folder: Path
) -> str:
    """Replace the diagram fences by image links to files in ``folder``.

    For Word, which carries no HTML.

    Args:
        source: The Markdown body.
        language: ``"es"`` or ``"en"``, the language of the drawing's text.
        folder: Where the images are written.

    Returns:
        The Markdown with each diagram fence an image link; unchanged when
        ePy Docs is not available on this machine.

    Raises:
        DiagramError: Naming the line and kind of a fence the owner rejects.
    """
    if not epy_docs_available():
        _refuse_without_owner(source)
        return source
    return expand_diagram_blocks_as_images(
        read_legacy_fences(source),
        diagram_image_owner(),
        diagram_identity(),
        language,
        folder,
    )
