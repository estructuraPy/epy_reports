"""Diagram fenced-block handling shared by the preview and exports.

Converts ```mermaid and ```nomnoml fenced code blocks into raw-HTML
``<pre>`` placeholders that the bundled browser engines render at load
time, and reports which engines a document uses so only the needed
bundles are injected.

The diagram vocabulary has one owner, ePy Docs (flowchart, gantt, mindmap,
sequence, state, swimlane, timeline, tree), reached through ``epy_export``:
its fences are expanded by :func:`expand_owner_diagrams`. ``mermaid`` and
``nomnoml`` are not owner kinds (they name a syntax and a UML notation the
owner does not draw), so they stay here. Re-pointing a ``mermaid`` fence at
an owner kind needs a door ``diagram_kind_of(source)``: the owner's
``start_keywords`` are private and several kinds open alike (``flowchart``,
``swimlane`` and ``tree`` all accept ``graph``/``flowchart``), so guessing the
kind here would be a second vocabulary. UML (``nomnoml``), class, ER and pie
diagrams have no owner kind at all.
"""

from __future__ import annotations

import re

from epy_export.epy_suite_connect import (
    diagram_owner,
    expand_diagram_blocks,
    identity_ids,
)

from epy_reports.epy_suite_connect._adapters.docs_bridge import (
    epy_docs_available,
)

_MERMAID_FENCE_RE = re.compile(
    r"^[ \t]*`{3,}[ \t]*\{?\.?mermaid[^\n}]*\}?[ \t]*\n(?P<body>.*?)\n"
    r"[ \t]*`{3,}[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_NOMNOML_FENCE_RE = re.compile(
    r"^[ \t]*`{3,}[ \t]*\{?\.?nomnoml[^\n}]*\}?[ \t]*\n(?P<body>.*?)\n"
    r"[ \t]*`{3,}[ \t]*$",
    re.MULTILINE | re.DOTALL,
)


def _diagram_pre(body: str, cls: str) -> str:
    """Wrap a diagram definition in a raw-HTML ``<pre>`` of class *cls*."""
    esc = (
        body.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
    return f'\n```{{=html}}\n<pre class="{cls}">\n{esc}\n</pre>\n```\n'


def expand_diagrams(source: str) -> str:
    """Convert ```mermaid / ```nomnoml fences to raw-HTML placeholders."""
    source = _MERMAID_FENCE_RE.sub(
        lambda m: _diagram_pre(m.group("body"), "mermaid"), source
    )
    return _NOMNOML_FENCE_RE.sub(
        lambda m: _diagram_pre(m.group("body"), "nomnoml"), source
    )


def diagram_engines(source: str) -> set[str]:
    """Return the diagram engines used in *source* (mermaid / nomnoml)."""
    engines: set[str] = set()
    if _MERMAID_FENCE_RE.search(source):
        engines.add("mermaid")
    if _NOMNOML_FENCE_RE.search(source):
        engines.add("nomnoml")
    return engines


_active: str | None = None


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


def expand_owner_diagrams(source: str, language: str) -> str:
    """Replace the owner's diagram fences by its static raw-HTML fences.

    Args:
        source: The Markdown body.
        language: ``"es"`` or ``"en"``, the language of the drawing's text.

    Returns:
        The Markdown with each owner fence expanded; unchanged when ePy
        Docs is not available on this machine.

    Raises:
        DiagramError: Naming the line and kind of a fence the owner rejects.
    """
    if not epy_docs_available():
        return source
    return expand_diagram_blocks(
        source, diagram_owner(), diagram_identity(), language
    )
