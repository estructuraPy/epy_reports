"""Tests for ``epy_reports._core._export._media_export``."""

from __future__ import annotations

from epy_reports._core._export._media_export import (
    simplify_components_for_export,
)

STATS = """\
:::: {.stats}
::: {.stat}
**28 MPa**

[concrete]{.stat-label}
:::
::: {.stat}
**420 MPa**

[steel]{.stat-label}
:::
::::
"""


def test_stats_become_a_pipe_table():
    out = simplify_components_for_export(STATS)
    assert "| **28 MPa** | **420 MPa** |" in out
    assert "| concrete | steel |" in out
    assert "{.stat}" not in out


def test_cards_become_bold_titled_blocks():
    src = (
        ":::: {.cards}\n::: {.card}\n#### Strength\nText.\n:::\n"
        "::: {.card}\n#### Stiffness\nMore.\n:::\n::::\n"
    )
    out = simplify_components_for_export(src)
    assert "**Strength**" in out
    assert "#### Strength" not in out
    assert "{.card}" not in out


def test_callouts_are_preserved():
    src = '::: {.callout-note title="Keep"}\nBody.\n:::\n'
    out = simplify_components_for_export(src)
    assert ".callout-note" in out


def test_verdict_banner_is_unwrapped():
    src = "::: {.verdict .pass}\n**PASS** — All checks passed.\n:::\n"
    out = simplify_components_for_export(src)
    assert "{.verdict" not in out
    assert "**PASS** — All checks passed." in out


def test_checklist_is_unwrapped():
    src = (
        "::: {.checklist}\n"
        "- [x] Item one\n"
        "- [ ] Item two\n"
        ":::\n"
    )
    out = simplify_components_for_export(src)
    assert "{.checklist}" not in out
    assert "- [x] Item one" in out
    assert "- [ ] Item two" in out


# ---------------------------------------------------------------------------
# simplify_components_for_export — extra branches
# ---------------------------------------------------------------------------


def test_timeline_wrapper_is_unwrapped():
    """A timeline component keeps its list but drops the wrapper."""
    src = (
        "::: {.timeline}\n"
        "- First\n- Second\n"
        ":::\n"
    )
    out = simplify_components_for_export(src)
    assert "- First" in out
    assert ".timeline" not in out


def test_agenda_wrapper_is_unwrapped():
    """An agenda component keeps its list but drops the wrapper."""
    src = "::: {.agenda}\n- Item A\n- Item B\n:::\n"
    out = simplify_components_for_export(src)
    assert "- Item A" in out
    assert ".agenda" not in out


def test_fenced_code_is_passed_through_untouched():
    """Content inside a code fence is never rewritten."""
    src = "```text\n::: {.cards}\n:::\n```\n"
    out = simplify_components_for_export(src)
    assert "::: {.cards}" in out  # untouched because it is inside a fence


def test_trailing_newline_preserved():
    """A source ending in a newline keeps it after rewriting."""
    src = "plain paragraph\n"
    assert simplify_components_for_export(src).endswith("\n")


def test_unterminated_div_collects_to_end_of_document():
    """A component div missing its closing ':::' still yields its body.

    _collect_div's while loop falls off the end of ``lines`` (no closing
    fence found) rather than raising -- a malformed document degrades to
    "everything after the opener is the body" instead of crashing export.
    """
    src = "::: {.timeline}\n- Only item\n"  # no closing ':::'
    out = simplify_components_for_export(src)
    assert "- Only item" in out


def test_stats_block_with_no_stat_children_yields_nothing():
    """A .stats wrapper with no nested .stat divs renders as empty.

    Exercises simplify_components_for_export's ``if not numbers: return
    []`` branch in _stats_to_table.
    """
    src = ":::: {.stats}\nJust a stray paragraph, no .stat children.\n::::\n"
    out = simplify_components_for_export(src)
    assert "stray paragraph" not in out
    assert "|" not in out


def test_stats_label_falls_back_to_plain_text_line():
    """Without a [...]{.stat-label} span, a plain non-bold line is the label.

    Counter-example to STATS in test_media_export.py, which always uses
    the explicit .stat-label span.
    """
    src = (
        ":::: {.stats}\n"
        "::: {.stat}\n**99%**\n\npass rate\n:::\n"
        "::::\n"
    )
    out = simplify_components_for_export(src)
    assert "| **99%** |" in out
    assert "| pass rate |" in out


def test_cards_block_skips_stray_lines_between_cards():
    """Non-.card content between/around cards is skipped, not emitted.

    Exercises _cards_to_blocks' ``else: i += 1`` branch (a line inside
    the .cards wrapper that does not open a nested .card div).
    """
    src = (
        ":::: {.cards}\n"
        "A stray line that is not a card.\n"
        "::: {.card}\n#### Real Card\nBody.\n:::\n"
        "::::\n"
    )
    out = simplify_components_for_export(src)
    assert "**Real Card**" in out
    assert "stray line" not in out
