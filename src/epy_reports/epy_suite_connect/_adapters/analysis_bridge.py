"""Bridge between epy_reports and the trace of epy_analysis.

``epy_analysis`` writes ``trazas_<version>.epyson`` (trace v2). This module
is the only place that reads it, through the door of ``epy_analysis``. The
``basic`` and ``expanded`` levels ask that door for their Markdown; the
``step_by_step`` level prints every step as a hand calculation through the
door of ``epy_hand``. Each step carries its citation line, so a report built
from it cites its sources.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

from epy_export.epy_suite_connect import BackendUnavailableError, load_backend

ANALYSIS_DOOR: Final[str] = "epy_analysis.epy_suite_connect"
"""The door through which epy_analysis publishes its traces."""

#: Report level -> (trace level, trace depth) as the door spells them.
LEVELS: Final[dict[str, tuple[str, str]]] = {
    "basic": ("basic", "stated"),
    "expanded": ("memoria", "stated"),
    "step_by_step": ("memoria", "expanded"),
}

HAND_LEVEL: Final[str] = "step_by_step"
"""The report level whose steps are printed as hand calculations."""

MEMO_DOOR: Final[str] = "epy_docs.epy_suite_connect"
"""The door through which epy_docs publishes the calculation memo."""

HAND_DOOR: Final[str] = "epy_hand.epy_suite_connect"
"""The door through which epy_hand renders a check as a hand calculation."""

#: Trace verdict -> memo status. The trace only knows pass and fail; the
#: memo's graded classes in between are never guessed from a ratio.
MEMO_STATUS: Final[dict[str, str]] = {"pass": "SAFE", "fail": "FAILURE"}


def level_ids() -> tuple[str, ...]:
    """Return the report levels this bridge renders."""
    return tuple(LEVELS)


def trace_markdown(
    traces_file: str | Path,
    level: str,
    *,
    language: str,
    unit_system: str,
    text_width_mm: float,
    font_size_pt: float,
) -> str:
    """Return the Markdown of every stored trace of a file at one level.

    Args:
        traces_file: A ``trazas_<version>.epyson`` file.
        level: ``basic``, ``expanded`` or ``step_by_step``.
        language: ``es`` or ``en``.
        unit_system: The unit system the results are shown in.
        text_width_mm: The text width of the page layout the report prints
            on; a hand calculation breaks its lines to it.
        font_size_pt: The body size of that layout.

    Returns:
        The traces in file order, each under its catalogue title.

    Raises:
        ValueError: ``level`` is not one of :func:`level_ids`.
        BackendUnavailableError: epy_analysis cannot be reached, or epy_hand
            cannot be reached for the ``step_by_step`` level.
    """
    if level not in LEVELS:
        raise ValueError(
            f"Unknown report level {level!r}; valid: {list(LEVELS)}."
        )
    door = load_backend(ANALYSIS_DOOR, why="read the calculation traces")
    trace_level, trace_depth = LEVELS[level]
    edition = door.TraceEdition(
        door.TraceLevel(trace_level), door.TraceDepth(trace_depth), language
    )
    traces = door.read_traces_file(traces_file)
    if level == HAND_LEVEL:
        return _hand_markdown(
            door, traces, edition, text_width_mm, font_size_pt
        )
    emitted = door.emit_trace_entries(
        traces, edition, door.epy_units_presenter(unit_system)
    )
    return "\n".join(emitted.values())


def _hand_markdown(
    door: Any,
    traces: dict[str, Any],
    edition: Any,
    text_width_mm: float,
    font_size_pt: float,
) -> str:
    """Return every step the edition selects, printed as a hand calculation.

    The rule of selection is the door's own: a trace with no catalogue holds
    only v1 steps and a step the catalogue does not word was converted from
    v1; the memoria's v1 renderer writes both. The hand calculation shows the
    kernel's native units: its substitution must stay in the units of the
    expression, whose coefficients are dimensional, and epy_hand converts
    every occurrence of a mapped unit, the substituted ones included.

    Raises:
        BackendUnavailableError: epy_hand cannot be reached; the level never
            falls back to another writer.
    """
    hand = load_backend(HAND_DOOR, why="print the steps as hand calculations")
    width = hand.TextWidth(text_width_mm, font_size_pt)
    language = edition.language
    parts: list[str] = []
    for trace in traces.values():
        if trace.trace_catalog is None:
            continue  # v1 steps only: the memoria's v1 renderer writes them
        catalog = door.load_trace_catalog(*trace.trace_catalog)
        blocks = [f"## {catalog.title(trace.title_id, language)}\n"]
        for step in trace.recorded:
            if not catalog.resolves(step.step_id) or not edition.selects(step):
                continue
            blocks.append(f"### {catalog.label(step.step_id, language)}\n")
            blocks.append(
                hand.render_trace_step(
                    step.to_record(), language, unit_map={}
                ).to_markdown(width)
            )
        parts.append("\n".join(blocks))
    return "\n".join(parts)


def memo_markdown(
    traces_file: str | Path,
    *,
    language: str,
    project_name: str,
    element_kind: str,
    standard_id: str,
    library: str,
    text_width_mm: float,
    font_size_pt: float,
) -> str:
    """Return the calculation memo of every trace that carries checks.

    Each check step becomes one ``MemoCheck`` filled from the numbers the
    trace stored (demand, capacity, unit, DCR) and its citation; this
    function never computes a ratio.

    Args:
        traces_file: A ``trazas_<version>.epyson`` file.
        language: ``es`` or ``en``, the language of the check names.
        project_name: The project the memo belongs to.
        element_kind: The kind of element the traces are about.
        standard_id: The standard the checks were made under.
        library: The library that produced the traces.
        text_width_mm: The text width of the page layout the memo prints on.
        font_size_pt: The body size of that layout.

    Returns:
        One memo per trace that has check steps, in file order.

    Raises:
        BackendUnavailableError: epy_analysis or epy_docs cannot be reached.
        ValueError: A check step carries no demand, capacity and DCR.
    """
    trace_door = load_backend(ANALYSIS_DOOR, why="read the calculation traces")
    docs = load_backend(MEMO_DOOR, why="write the calculation memo")
    memos: list[str] = []
    for element_id, trace in trace_door.read_traces_file(traces_file).items():
        if trace.trace_catalog is None:
            continue  # v1 steps only: nothing is worded, so nothing is a check
        gaps = trace_door.check_field_gaps(trace)
        if gaps:
            raise ValueError(
                f"Trace {element_id!r} has check steps without demand, "
                f"capacity and DCR: {list(gaps)}."
            )
        checks = _memo_checks(
            trace_door, docs, trace, language, text_width_mm, font_size_pt
        )
        if not checks:
            continue
        memo = docs.CalcMemo(
            project_name=project_name,
            element_id=element_id,
            element_kind=element_kind,
            standard_id=standard_id,
            library=library,
            checks=checks,
        )
        memos.append(memo.render_markdown())
    return "\n".join(memos)


def _memo_checks(
    trace_door: Any,
    docs: Any,
    trace: Any,
    language: str,
    text_width_mm: float,
    font_size_pt: float,
) -> list[Any]:
    """Return the memo checks of the check steps of one trace.

    Raises:
        BackendUnavailableError: epy_hand cannot be reached; a memo never
            loses its hand calculation silently.
    """
    catalog = trace_door.load_trace_catalog(*trace.trace_catalog)
    checks: list[Any] = []
    for step in trace.recorded:
        if step.kind != "check":
            continue
        values = step.check
        name = catalog.label(step.step_id, language)
        refs = (
            [f"{step.cite_key}, {step.locus_kind} {step.locus}"]
            if step.cite_key
            else []
        )
        try:
            hand = load_backend(HAND_DOOR, why="render the hand calculation")
        except BackendUnavailableError as error:
            raise BackendUnavailableError(
                "epy_hand is required to render the hand calculation of "
                f"check {step.step_id!r}: {error}"
            ) from error
        # The memo prints the hand calculation in place of its own blocks;
        # no unit map: the kernel's native units. A check that carries its
        # rendered trace may be dimensionless (an interaction ratio).
        calc_markdown = hand.render_trace_check(
            step.to_record(), language, unit_map={}
        ).to_markdown(hand.TextWidth(text_width_mm, font_size_pt))
        checks.append(
            docs.MemoCheck(
                name=name,
                description=name,
                formula_latex=step.symbol,
                inputs={"demand": values.demand, "capacity": values.capacity},
                input_units={"demand": values.unit, "capacity": values.unit},
                result_value=values.dcr,
                result_unit="",
                dcr=values.dcr,
                status=MEMO_STATUS[step.status],
                code_refs=refs,
                calc_markdown=calc_markdown,
            )
        )
    return checks
