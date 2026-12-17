"""Bridge between epy_reports and the trace of epy_analysis.

``epy_analysis`` writes ``trazas_<version>.epyson`` (trace v2). This module
is the only place that reads it, through the door of ``epy_analysis``, and
asks that door for the Markdown of one report level. Each emitted step
already carries its citation line, so a report built from it cites its
sources.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from epy_export import BackendUnavailableError, load_backend

ANALYSIS_DOOR: Final[str] = "epy_analysis.epy_suite_connect"
"""The door through which epy_analysis publishes its traces."""

#: Report level -> (trace level, trace depth) as the door spells them.
LEVELS: Final[dict[str, tuple[str, str]]] = {
    "basic": ("basic", "stated"),
    "expanded": ("memoria", "stated"),
    "step_by_step": ("memoria", "expanded"),
}

TraceUnavailableError = BackendUnavailableError
"""One condition, one name: epy_analysis cannot be reached."""


def level_ids() -> tuple[str, ...]:
    """Return the report levels this bridge renders."""
    return tuple(LEVELS)


def trace_markdown(
    traces_file: str | Path,
    level: str,
    *,
    language: str,
    unit_system: str,
) -> str:
    """Return the Markdown of every stored trace of a file at one level.

    Args:
        traces_file: A ``trazas_<version>.epyson`` file.
        level: ``basic``, ``expanded`` or ``step_by_step``.
        language: ``es`` or ``en``.
        unit_system: The unit system the results are shown in.

    Returns:
        The traces in file order, each under its catalogue title.

    Raises:
        ValueError: ``level`` is not one of :func:`level_ids`.
        TraceUnavailableError: epy_analysis cannot be reached.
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
    emitted = door.emit_trace_entries(
        traces, edition, door.epy_units_presenter(unit_system)
    )
    return "\n".join(emitted.values())
