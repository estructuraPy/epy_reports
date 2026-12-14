"""Tests for ``epy_reports._core._export._snippets``."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from epy_reports._core._export import _snippets as snippets
from epy_reports._core._export._renderer import (
    append_annex_section,
    collect_headings,
)
from epy_reports._core._export._snippets import (
    find_labels,
    parse_front_matter,
    parse_header_cells,
    parse_path_list,
    resolve_pdf_attachments,
    set_metadata_field,
    strip_front_matter,
)

# ---------------------------------------------------------------------------
# find_labels
# ---------------------------------------------------------------------------


def test_find_labels_extracts_each_kind():
    """One label of each kind is extracted with its kind."""
    text = (
        "![cap](x.png){#fig-a}\n"
        ": cap {#tbl-b}\n"
        "$$x$$ {#eq-c}\n"
        "## H {#sec-d}\n"
    )
    labels = find_labels(text)
    kinds = {label.kind for label in labels}
    assert kinds == {"fig", "tbl", "eq", "sec"}


def test_find_labels_dedupes_in_order():
    """Repeated labels are de-duplicated, first occurrence wins order."""
    text = "{#fig-a}\n{#fig-b}\n{#fig-a}\n"
    names = [label.name for label in find_labels(text)]
    assert names == ["fig-a", "fig-b"]


def test_find_labels_ignores_non_crossref_braces():
    """Plain attribute braces without a known kind are ignored."""
    assert find_labels("text {#other-thing} more") == []


# ---------------------------------------------------------------------------
# parse_front_matter
# ---------------------------------------------------------------------------


def test_parse_front_matter_reads_scalars():
    """Top-level scalars are parsed; quotes are stripped."""
    text = '---\ntitle: "My Doc"\nauthor: ANM\n---\n\nBody\n'
    meta = parse_front_matter(text)
    assert meta["title"] == "My Doc"
    assert meta["author"] == "ANM"


def test_parse_front_matter_no_block():
    """A document without front matter yields an empty dict."""
    assert parse_front_matter("# Heading\n") == {}


def test_parse_front_matter_skips_indented_and_comments():
    """Indented lines and comments are ignored."""
    text = "---\ntitle: T\n# a comment\n  nested: x\n---\n"
    meta = parse_front_matter(text)
    assert meta == {"title": "T"}


# ---------------------------------------------------------------------------
# strip_front_matter
# ---------------------------------------------------------------------------


def test_strip_front_matter_removes_block():
    """A well-formed front-matter block is removed, body kept.

    The cut lands right after the closing ``---`` line, so the newline
    that follows it survives as a leading blank line in the body — the
    function trims the block, not the line break after it.
    """
    text = "---\ntitle: T\n---\nBody\n"
    assert strip_front_matter(text) == "\nBody\n"


def test_strip_front_matter_no_leading_marker_is_unchanged():
    """A document that does not start with ``---`` passes through as-is."""
    text = "# Heading\n\nBody\n"
    assert strip_front_matter(text) == text


def test_strip_front_matter_unclosed_block_is_unchanged():
    """An opening ``---`` with no closing ``\\n---`` is left untouched.

    ``strip_front_matter`` only removes a real block; a document that
    merely starts with a horizontal rule and never closes it must still
    render as written rather than being silently truncated.
    """
    text = "---\ntitle: T\nno closing marker here\n"
    assert strip_front_matter(text) == text


# ---------------------------------------------------------------------------
# parse_header_cells
# ---------------------------------------------------------------------------


def test_parse_header_cells_from_list():
    """A real list is normalised to strings."""
    assert parse_header_cells(["A", "B"]) == ["A", "B"]


def test_parse_header_cells_from_json_string():
    """A JSON flow-sequence string is parsed into cells."""
    assert parse_header_cells('["A", "B", "C"]') == ["A", "B", "C"]


def test_parse_header_cells_plain_string_single_cell():
    """A plain string becomes a single-cell list."""
    assert parse_header_cells("Just text") == ["Just text"]


def test_parse_header_cells_empty():
    """Empty / falsey values yield an empty list."""
    assert parse_header_cells("") == []
    assert parse_header_cells(None) == []


def test_parse_header_cells_malformed_json_is_single_cell():
    """A bracketed but invalid JSON string falls back to one cell."""
    assert parse_header_cells("[not, valid") == ["[not, valid"]


# ---------------------------------------------------------------------------
# set_metadata_field
# ---------------------------------------------------------------------------


def test_set_metadata_creates_block_when_absent():
    """Setting a field on a bare doc prepends a front-matter block."""
    out = set_metadata_field("# Body\n", "title", "T")
    assert out.startswith("---\ntitle: T\n---\n")
    assert "# Body" in out


def test_set_metadata_replaces_existing_field():
    """An existing field is replaced in place, not duplicated."""
    text = "---\ntitle: Old\n---\n\nBody\n"
    out = set_metadata_field(text, "title", "New")
    assert "title: New" in out
    assert "title: Old" not in out
    assert out.count("title:") == 1


def test_set_metadata_appends_new_field_to_block():
    """A new field is appended to the existing block."""
    text = "---\ntitle: T\n---\n\nBody\n"
    out = set_metadata_field(text, "author", "ANM")
    assert "title: T" in out
    assert "author: ANM" in out


def test_set_metadata_quotes_ambiguous_value():
    """A value with a colon is quoted to stay valid YAML."""
    out = set_metadata_field("# B\n", "subtitle", "Part 1: Intro")
    assert 'subtitle: "Part 1: Intro"' in out


def test_set_metadata_raw_value_written_verbatim():
    """A raw value (e.g. a flow sequence) is not quoted."""
    out = set_metadata_field("# B\n", "header", '["A", "B"]', raw=True)
    assert 'header: ["A", "B"]' in out


# ---------------------------------------------------------------------------
# Template constants sanity
# ---------------------------------------------------------------------------


def test_callout_templates_cover_all_kinds():
    """A template exists for every callout kind."""
    assert set(snippets.CALLOUT_TEMPLATES) == {
        "note", "tip", "warning", "important", "caution"
    }


def test_kind_descriptions_cover_label_kinds():
    """Each cross-ref kind has a human description."""
    assert set(snippets.KIND_DESCRIPTIONS) == {"fig", "tbl", "eq", "sec"}


def test_image_markdown_includes_width():
    """The formatted snippet carries the chosen width attribute."""
    md = snippets.IMAGE_MARKDOWN.format(
        caption="Beam", path="figures/beam.png", label="3", width="80%"
    )
    assert md == "![Beam](figures/beam.png){#fig-3 width=80%}"
    assert "width=80%" in md


def test_image_markdown_custom_width():
    """A pixel width is passed through unchanged."""
    md = snippets.IMAGE_MARKDOWN.format(
        caption="Plan", path="figures/plan.svg", label="1", width="300px"
    )
    assert "width=300px" in md
    assert md == "![Plan](figures/plan.svg){#fig-1 width=300px}"


SRC = Path(__file__).resolve().parents[3] / "src"


def _pdf(path: Path, pages: int = 1) -> Path:
    """Write a small real PDF, since the resolver checks the disk."""
    from pypdf import PdfWriter

    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612.0, height=792.0)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


# ----------------------------------------------------------------------
# Reading the declaration.
# ----------------------------------------------------------------------


def test_the_forms_that_fit_on_the_key_s_own_line_are_read() -> None:
    # The front-matter reader sees top-level scalars, so these are the
    # forms that can arrive at all.
    assert parse_path_list('["one.pdf", "two.pdf"]') == ["one.pdf", "two.pdf"]
    assert parse_path_list("[one.pdf, two.pdf]") == ["one.pdf", "two.pdf"]
    assert parse_path_list("one.pdf, two.pdf") == ["one.pdf", "two.pdf"]
    assert parse_path_list("one.pdf") == ["one.pdf"]
    assert parse_path_list(["one.pdf", "two.pdf"]) == ["one.pdf", "two.pdf"]
    assert parse_path_list("") == []
    assert parse_path_list(None) == []


def test_a_block_sequence_is_refused_instead_of_read_as_nothing(
    tmp_path: Path,
) -> None:
    """The trap this key sets, and the only way out of it.

    A block sequence is how anyone who knows YAML writes a list, and it
    is exactly what the reader cannot see: the key's own line is empty
    and the indented lines are skipped. Reading that as "no annexes"
    would export a document missing pages the author asked for, and
    nobody would find out until it was received.
    """
    meta = parse_front_matter(
        "---\ntitle: T\nannexes:\n  - uno.pdf\n  - dos.pdf\n---\n\nBody.\n"
    )
    assert meta["annexes"] == "", "the reader saw the block sequence"
    with pytest.raises(ValueError) as raised:
        resolve_pdf_attachments(meta, tmp_path)
    message = str(raised.value)
    assert "annexes" in message
    # Actionable: it says which form to write instead.
    assert "[one.pdf, two.pdf]" in message


def test_nothing_declared_means_nothing_joined(tmp_path: Path) -> None:
    cover, annexes = resolve_pdf_attachments({"title": "T"}, tmp_path)
    assert cover is None
    assert annexes == []


def test_a_cleared_field_is_not_read_as_the_block_sequence_mistake(
    tmp_path: Path,
) -> None:
    """What the properties dialog writes when the reader empties a field.

    The refusal above exists because an empty ``annexes:`` is almost
    always a block sequence the reader cannot see being dropped. It
    must not fire on the one case where empty genuinely means empty, or
    clearing a field in the dialog would make every later export refuse.
    """
    cover, annexes = resolve_pdf_attachments(
        {"cover-pdf": "", "annexes": "[]"}, tmp_path
    )
    assert cover is None
    assert annexes == []


def test_paths_resolve_against_the_document(tmp_path: Path) -> None:
    _pdf(tmp_path / "plantilla" / "portada.pdf")
    _pdf(tmp_path / "anexos" / "ensayos.pdf")
    absolute = _pdf(tmp_path / "elsewhere" / "planos.pdf")
    cover, annexes = resolve_pdf_attachments(
        {
            "cover-pdf": "plantilla/portada.pdf",
            "annexes": f"anexos/ensayos.pdf, {absolute}",
        },
        tmp_path,
    )
    assert cover == tmp_path / "plantilla" / "portada.pdf"
    assert annexes[0] == tmp_path / "anexos" / "ensayos.pdf"
    assert annexes[1] == absolute


def test_the_declared_order_is_the_order_they_are_joined(
    tmp_path: Path,
) -> None:
    for name in ("c.pdf", "a.pdf", "b.pdf"):
        _pdf(tmp_path / name)
    _, annexes = resolve_pdf_attachments(
        {"annexes": "c.pdf, a.pdf, b.pdf"}, tmp_path
    )
    assert [p.name for p in annexes] == ["c.pdf", "a.pdf", "b.pdf"]


def test_every_missing_file_is_named_before_anything_is_rendered(
    tmp_path: Path,
) -> None:
    """Named, and named early.

    An export that discovers a mistyped path at the joining step has
    already spent two Paged.js passes on a document it is about to
    throw away, and it reaches the reader as a bare failure.
    """
    _pdf(tmp_path / "here.pdf")
    with pytest.raises(FileNotFoundError) as raised:
        resolve_pdf_attachments(
            {"cover-pdf": "falta.pdf", "annexes": "here.pdf, tampoco.pdf"},
            tmp_path,
        )
    message = str(raised.value)
    assert "falta.pdf" in message
    assert "tampoco.pdf" in message
    assert "here.pdf" not in message


# ----------------------------------------------------------------------
# The generated section.
# ----------------------------------------------------------------------


def test_the_section_follows_the_document_s_language() -> None:
    # Not the interface language: a document that declares lang: es says
    # "Anexos" whatever menu language the export was run from.
    assert "# Anexos" in append_annex_section("Body.", "es")
    assert "# Annexes" in append_annex_section("Body.", "en")
    assert "# Annexes" in append_annex_section("Body.", "de")


def test_the_section_opens_a_page_of_its_own() -> None:
    out = append_annex_section("Body.", "es")
    assert "[[pagebreak]]" in out
    assert out.index("[[pagebreak]]") < out.index("# Anexos")


def test_the_section_is_a_real_heading_that_enters_the_index() -> None:
    """Written into the Markdown, not drawn onto the PDF afterwards.

    That is the whole reason it is generated here: a page drawn on the
    finished PDF would have no heading id, no entry in the table of
    contents and no section number. This one is picked up by the same
    scan every other heading goes through.
    """
    source = "# Introduccion\n\nBody.\n"
    headings = collect_headings(append_annex_section(source, "es"))
    assert [text for _level, text, _anchor in headings] == [
        "Introduccion",
        "Anexos",
    ]
    level, _text, anchor = headings[-1]
    assert level == 1
    assert anchor, "the generated section has no anchor to link to"


def test_the_body_is_kept_intact() -> None:
    source = "---\ntitle: T\n---\n\nBody paragraph.\n"
    out = append_annex_section(source, "en")
    assert out.startswith(source.rstrip())


# ----------------------------------------------------------------------
# Both export paths join at the two points the design requires.
# ----------------------------------------------------------------------

PATHS = {
    "scriptable API": (
        SRC / "epy_reports" / "_core" / "_export" / "_export_pdf.py",
        "render_report_pdf",
    ),
    "editor window": (
        SRC / "epy_reports" / "_design" / "_ui" / "tab.py",
        "export_pdf",
    ),
}


WATCHED = {
    "append_pdf", "prepend_pdf", "add_page_background", "add_watermark",
    "add_header", "add_footer", "add_metadata", "append_annex_section",
    "resolve_pdf_attachments",
}


def _function(path: Path, function: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    return next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == function
    )


def _name_of(node: ast.Call) -> str:
    """The called name, whether it is reached through a module or not."""
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return ""


def _call_order(path: Path, function: str) -> list[str]:
    """Return the stamping/joining calls inside ``function``, in order."""
    calls = [
        (node.lineno, _name_of(node))
        for node in ast.walk(_function(path, function))
        if isinstance(node, ast.Call) and _name_of(node) in WATCHED
    ]
    return [name for _line, name in sorted(calls)]


@pytest.mark.parametrize("route", sorted(PATHS))
def test_the_annexes_are_joined_before_the_stamping(route: str) -> None:
    # Before it, so the footer counts them: that is the only thing that
    # numbers them, and there is no second numbering path to check.
    order = _call_order(*PATHS[route])
    assert "append_pdf" in order, f"{route} never joins the annexes"
    assert order.index("append_pdf") < order.index("add_footer")


@pytest.mark.parametrize("route", sorted(PATHS))
def test_the_cover_is_joined_after_the_stamping(route: str) -> None:
    # After everything, metadata included: a cover joined one step
    # earlier would be stamped, and one joined before the footer would
    # push every page of the body one number along.
    order = _call_order(*PATHS[route])
    assert "prepend_pdf" in order, f"{route} never joins the cover"
    assert order.index("prepend_pdf") > order.index("add_metadata")
    assert order[-1] == "prepend_pdf"


@pytest.mark.parametrize("route", sorted(PATHS))
def test_the_section_is_generated_only_when_there_are_annexes(
    route: str,
) -> None:
    """Generated on the condition, not unconditionally.

    An empty "Annexes" heading at the end of every report, with nothing
    under it, is a defect the reader would have to delete by hand from
    every document they write.
    """
    target = _function(*PATHS[route])
    guarded = [
        node for node in ast.walk(target)
        if isinstance(node, ast.If)
        and any(
            _name_of(call) == "append_annex_section"
            for stmt in node.body
            for call in ast.walk(stmt)
            if isinstance(call, ast.Call)
        )
    ]
    assert guarded, f"{route} never generates the section"
    assert len(guarded) == 1
    assert isinstance(guarded[0].test, ast.Name)
    assert guarded[0].test.id == "annex_pdfs"


@pytest.mark.parametrize("route", sorted(PATHS))
def test_the_section_is_written_before_the_document_is_rendered(
    route: str,
) -> None:
    # It has to be part of the source Pandoc sees, or it has no heading
    # id, no entry in the table of contents and no section number.
    order = _call_order(*PATHS[route])
    assert "append_annex_section" in order, f"{route} skips the section"
    assert order.index("append_annex_section") < order.index("append_pdf")


@pytest.mark.parametrize("route", sorted(PATHS))
def test_the_declaration_is_read_before_anything_is_rendered(
    route: str,
) -> None:
    # First of all of it: a mistyped path costs a message, not two
    # Paged.js passes and then a failure with no reason in it.
    order = _call_order(*PATHS[route])
    assert order[0] == "resolve_pdf_attachments", f"{route}: {order}"


@pytest.mark.parametrize("route", sorted(PATHS))
def test_the_annexes_are_stamped_like_the_rest_of_the_document(
    route: str,
) -> None:
    # Not only numbered: the theme background, the watermark and the
    # header reach them too, because they are joined before all of it.
    order = _call_order(*PATHS[route])
    first = order.index("append_pdf")
    for name in ("add_page_background", "add_watermark", "add_header"):
        assert name in order, f"{route} does not call {name}"
        assert first < order.index(name), f"{route} joins after {name}"
