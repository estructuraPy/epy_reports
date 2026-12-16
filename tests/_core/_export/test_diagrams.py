"""Tests for ``epy_reports._core._export._diagrams``."""

from __future__ import annotations

import pytest

from epy_reports._core._export import _diagrams
from epy_reports._core._export._diagrams import (
    diagram_engines,
    expand_diagrams,
)

_MERMAID = "```mermaid\nflowchart LR\nA-->B\n```\n"
_NOMNOML = "```nomnoml\n[A] -> [B]\n```\n"


def test_expand_mermaid_to_raw_html():
    """A mermaid fence becomes a raw-HTML pre.mermaid placeholder."""
    out = expand_diagrams(_MERMAID)
    assert '<pre class="mermaid">' in out
    assert "{=html}" in out
    assert "flowchart LR" in out


def test_expand_nomnoml_to_raw_html():
    """A nomnoml fence becomes a raw-HTML pre.nomnoml placeholder."""
    out = expand_diagrams(_NOMNOML)
    assert '<pre class="nomnoml">' in out


def test_expand_escapes_html_special_chars():
    """Angle brackets / ampersands in the body are HTML-escaped."""
    src = "```mermaid\nA & <B>\n```\n"
    out = expand_diagrams(src)
    assert "&amp;" in out
    assert "&lt;B&gt;" in out


def test_expand_leaves_plain_code_untouched():
    """A plain ```python fence is not treated as a diagram."""
    src = "```python\nprint('hi')\n```\n"
    assert expand_diagrams(src) == src


def test_diagram_engines_detects_both():
    """Both engines are reported when both fences are present."""
    engines = diagram_engines(_MERMAID + "\n" + _NOMNOML)
    assert engines == {"mermaid", "nomnoml"}


def test_diagram_engines_empty_for_plain_text():
    """A document with no diagrams reports no engines."""
    assert diagram_engines("# Heading\n\nBody text.\n") == set()


class _StandInOwner:
    """The calls the export door makes of the owner of the vocabulary."""

    def diagram_kinds(self) -> tuple[str, ...]:
        return ("flow",)

    def diagram_kind_name(self, kind: str, language: str) -> str:
        return {"es": "Flujo", "en": "Flow"}[language]

    def diagram_sample(self, kind: str, language: str) -> str:
        return "a -> b"

    def diagram_validate(self, kind: str, source: str) -> None:
        if not source.strip():
            raise ValueError("an empty diagram")

    def diagram_html(
        self, kind: str, source: str, identity_id: str, language: str
    ) -> str:
        return (
            f"<figure data-id='{identity_id}' data-lang='{language}'>"
            f"{source}</figure>"
        )


FENCE = "Before.\n\n```flow\na -> b\n```\n\nAfter.\n"


@pytest.fixture
def owner(monkeypatch):
    stand_in = _StandInOwner()
    monkeypatch.setattr(_diagrams, "diagram_owner", lambda: stand_in)
    monkeypatch.setattr(_diagrams, "epy_docs_available", lambda: True)
    monkeypatch.setattr(
        _diagrams, "identity_ids", lambda: ("academic", "classic")
    )
    monkeypatch.setattr(_diagrams, "_active", None)
    return stand_in


def test_the_first_identity_draws_until_a_theme_is_applied(owner):
    assert _diagrams.diagram_identity() == "academic"


def test_an_applied_identity_draws_and_a_custom_theme_resets(owner):
    _diagrams.set_identity("classic")
    assert _diagrams.diagram_identity() == "classic"
    _diagrams.set_identity("my-custom-theme")
    assert _diagrams.diagram_identity() == "academic"


def test_owner_fences_become_the_owners_raw_html_fence(owner):
    _diagrams.set_identity("classic")
    out = _diagrams.expand_owner_diagrams(FENCE, "es")
    assert "```{=html}" in out
    assert "<figure data-id='classic' data-lang='es'>a -> b</figure>" in out
    assert "```flow" not in out


def test_text_without_an_owner_fence_is_unchanged(owner):
    plain = "Text.\n\n```python\nx = 1\n```\n"
    assert _diagrams.expand_owner_diagrams(plain, "en") == plain


def test_a_fence_the_owner_rejects_is_named_by_line(owner):
    from epy_export.epy_suite_connect import DiagramError

    with pytest.raises(DiagramError, match="flow diagram at line 3"):
        _diagrams.expand_owner_diagrams("Text.\n\n```flow\n\n```\n", "en")


def test_without_epy_docs_the_fence_is_left_alone(monkeypatch):
    monkeypatch.setattr(_diagrams, "epy_docs_available", lambda: False)
    assert _diagrams.expand_owner_diagrams(FENCE, "en") == FENCE


def test_the_local_mermaid_fence_is_not_an_owner_kind():
    from epy_export.epy_suite_connect import diagram_owner

    assert not {"mermaid", "nomnoml"} & set(diagram_owner().diagram_kinds())
