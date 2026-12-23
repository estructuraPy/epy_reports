"""Tests for ``epy_reports._core._exporters._diagrams``."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import fitz
import pytest
from epy_export.epy_suite_connect import DiagramError

import epy_reports
from epy_reports._core._exporters import _diagrams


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
        self,
        kind: str,
        source: str,
        identity_id: str,
        language: str,
        *,
        searchable: bool = False,
    ) -> str:
        return (
            f"<figure data-id='{identity_id}' data-lang='{language}'>"
            f"{source}</figure>"
        )

    def diagram_write(
        self,
        kind: str,
        source: str,
        identity_id: str,
        language: str,
        path: Path,
    ) -> Path:
        path.write_bytes(f"{kind}|{identity_id}|{language}".encode())
        return path


FENCE = "Before.\n\n```flow\na -> b\n```\n\nAfter.\n"


@pytest.fixture
def owner(monkeypatch):
    stand_in = _StandInOwner()
    monkeypatch.setattr(_diagrams, "diagram_owner", lambda: stand_in)
    monkeypatch.setattr(_diagrams, "diagram_image_owner", lambda: stand_in)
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


@pytest.mark.parametrize(
    "fence", ["mermaid", "nomnoml", "diagram flowchart Caption"]
)
def test_without_epy_docs_a_diagram_fence_is_refused_by_name(
    monkeypatch, tmp_path, fence
):
    monkeypatch.setattr(_diagrams, "epy_docs_available", lambda: False)
    source = f"Text.\n\n```{fence}\nflowchart LR\nA-->B\n```\n"
    with pytest.raises(DiagramError, match="renderer not installed"):
        _diagrams.expand_owner_diagrams(source, "en")
    with pytest.raises(DiagramError, match="at line 3"):
        _diagrams.expand_owner_diagram_images(source, "en", tmp_path)


_MERMAID = "Before.\n\n```mermaid\nflowchart LR\nA-->B\n```\n\nAfter.\n"


def test_a_mermaid_fence_is_read_as_the_kind_the_owner_decides(
    owner, monkeypatch
):
    seen = []
    monkeypatch.setattr(
        _diagrams, "diagram_kind_of", lambda body: seen.append(body) or "flow"
    )
    out = _diagrams.expand_owner_diagrams(_MERMAID, "en")
    assert seen == ["flowchart LR\nA-->B"]
    assert "<figure data-id='academic' data-lang='en'>" in out
    assert "```mermaid" not in out


def test_the_attribute_form_of_a_mermaid_fence_is_read_too(owner, monkeypatch):
    monkeypatch.setattr(_diagrams, "diagram_kind_of", lambda body: "flow")
    out = _diagrams.read_legacy_fences("```{.mermaid}\nflowchart LR\n```\n")
    assert out == "```flow\nflowchart LR\n```\n"


def test_an_ambiguous_mermaid_source_is_refused_with_the_owners_words(
    owner, monkeypatch
):
    from epy_export.epy_suite_connect import DiagramError

    def ambiguous(body):
        raise ValueError(
            "the source fits several diagram kinds (flowchart, tree)"
        )

    monkeypatch.setattr(_diagrams, "diagram_kind_of", ambiguous)
    with pytest.raises(DiagramError) as refused:
        _diagrams.expand_owner_diagrams(_MERMAID, "en")
    assert "mermaid diagram at line 3" in str(refused.value)
    assert "fits several diagram kinds (flowchart, tree)" in str(refused.value)


def test_a_nomnoml_fence_is_refused_by_name_and_points_at_class(owner):
    from epy_export.epy_suite_connect import DiagramError

    with pytest.raises(DiagramError, match="nomnoml diagram at line 1") as e:
        _diagrams.expand_owner_diagrams("```nomnoml\n[A] -> [B]\n```\n", "en")
    assert "class diagram" in str(e.value)


def test_other_fences_are_not_read_as_legacy_diagrams(owner):
    plain = "```python\nmermaid = 1\n```\n"
    assert _diagrams.read_legacy_fences(plain) == plain


def test_diagram_fences_become_image_links_for_word(owner, tmp_path):
    out = _diagrams.expand_owner_diagram_images(FENCE, "es", tmp_path)
    image = tmp_path / "diagram_1.png"
    assert f"![]({image.as_posix()})" in out
    assert image.read_bytes() == b"flow|academic|es"
    assert "```flow" not in out


def test_a_mermaid_fence_becomes_an_image_through_its_kind(
    owner, monkeypatch, tmp_path
):
    monkeypatch.setattr(_diagrams, "diagram_kind_of", lambda body: "flow")
    out = _diagrams.expand_owner_diagram_images(_MERMAID, "en", tmp_path)
    assert (tmp_path / "diagram_1.png").is_file()
    assert "```mermaid" not in out


def test_without_epy_docs_the_images_are_not_drawn(monkeypatch, tmp_path):
    monkeypatch.setattr(_diagrams, "epy_docs_available", lambda: False)
    out = _diagrams.expand_owner_diagram_images(FENCE, "en", tmp_path)
    assert out == FENCE
    assert not list(tmp_path.iterdir())


def test_the_real_owner_places_a_mermaid_flowchart():
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    kind = docs_bridge.diagram_kind_of("flowchart LR\n  A --> B")
    assert kind == "flowchart"


def test_the_owners_captioned_fence_is_drawn_with_its_caption_as_written():
    """The owner's ``diagram <kind> <caption>`` form needs no conversion."""
    source = "```diagram flowchart Load path\nflowchart LR\n  A --> B\n```\n"
    out = _diagrams.expand_owner_diagrams(source, "en")
    assert "<figcaption>Load path</figcaption>" in out
    assert "```diagram" not in out


# --- the real owner: one drawing for both routes, every label searchable ---

_PRINT_PROBE = (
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


def _labels(svg: str) -> list[str]:
    import html as html_lib

    found = re.findall(r"<text [^>]*>([^<]*)</text>", svg)
    return [html_lib.unescape(label) for label in found]


def test_the_export_route_embeds_exactly_the_owners_searchable_drawing():
    import epy_docs.epy_suite_connect as owner
    source = owner.diagram_sample("flowchart", "en")
    out = _diagrams.expand_owner_diagrams(
        f"```flowchart\n{source}\n```\n", "en"
    )
    drawing = owner.diagram_svg(
        "flowchart",
        source,
        _diagrams.diagram_identity(),
        "en",
        searchable=True,
    )

    assert drawing in out
    assert _labels(drawing), "the labels are text, not outlines"


def test_both_routes_show_the_same_svg(tmp_path):
    """The Quarto route's SVG file and the drawing the export route embeds
    are byte for byte the one the owner draws."""
    import epy_docs.epy_suite_connect as owner
    identity = _diagrams.diagram_identity()
    for kind in owner.diagram_kinds():
        source = owner.diagram_sample(kind, "en")
        exported = _diagrams.expand_owner_diagrams(
            f"```{kind}\n{source}\n```\n", "en"
        )
        written = owner.diagram_write(
            kind, source, identity, "en", tmp_path / f"{kind}.svg"
        ).read_text(encoding="utf-8")
        assert written in exported, kind


def test_every_kind_prints_every_label_as_text_in_the_pdf(tmp_path):
    """Real WebEngine: each label of each drawing is found by a text search
    of the printed PDF, whole (a cut label would not be)."""
    import epy_docs.epy_suite_connect as owner
    identity = _diagrams.diagram_identity()
    parts = ["# Diagrams\n"]
    expected: dict[str, list[str]] = {}
    for kind in owner.diagram_kinds():
        source = owner.diagram_sample(kind, "en")
        parts.append(f"\n## {kind}\n\n```{kind}\n{source}\n```\n")
        expected[kind] = _labels(
            owner.diagram_svg(kind, source, identity, "en", searchable=True)
        )
    document = tmp_path / "all.md"
    document.write_text("".join(parts), encoding="utf-8")
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    package_src = str(Path(epy_reports.__file__).resolve().parents[1])
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (package_src, os.environ.get("PYTHONPATH", "")) if p
    )
    out = tmp_path / "all.pdf"
    proc = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-c",
            _PRINT_PROBE,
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
        pages = [page.get_text() for page in pdf]
    assert all(isinstance(page, str) for page in pages)
    text = " ".join(
        " ".join(page.split()) for page in pages if isinstance(page, str)
    )
    for kind, labels in expected.items():
        assert labels, f"the {kind} sample has no label"
        for label in labels:
            assert " ".join(label.split()) in text, (
                f"{kind}: {label!r} is cut or missing"
            )
