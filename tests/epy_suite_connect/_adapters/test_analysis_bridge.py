from __future__ import annotations

from types import SimpleNamespace

import pytest

from epy_reports import Report
from epy_reports.epy_suite_connect._adapters import analysis_bridge


class _Door:
    """A stand-in for the epy_analysis door that records what it is asked."""

    def __init__(self) -> None:
        self.calls: dict[str, object] = {}

    def TraceLevel(self, value):  # noqa: N802 -- mirrors the door's class name
        return ("level", value)

    def TraceDepth(self, value):  # noqa: N802
        return ("depth", value)

    def TraceEdition(self, level, depth, language):  # noqa: N802
        return SimpleNamespace(level=level, depth=depth, language=language)

    def read_traces_file(self, path):
        self.calls["file"] = path
        return {"B1": "trace-1", "B2": "trace-2"}

    def epy_units_presenter(self, system):
        self.calls["system"] = system
        return "presenter"

    def emit_trace_entries(self, traces, edition, presenter):
        self.calls["edition"] = edition
        self.calls["presenter"] = presenter
        return {key: f"## {key} {value}" for key, value in traces.items()}


@pytest.fixture
def door(monkeypatch):
    fake = _Door()
    monkeypatch.setattr(
        analysis_bridge, "load_backend", lambda module, *, why: fake
    )
    return fake


def test_the_levels_are_basic_expanded_and_step_by_step():
    assert analysis_bridge.level_ids() == (
        "basic", "expanded", "step_by_step"
    )


@pytest.mark.parametrize(
    ("level", "trace_level", "trace_depth"),
    [
        ("basic", "basic", "stated"),
        ("expanded", "memoria", "stated"),
        ("step_by_step", "memoria", "expanded"),
    ],
)
def test_each_level_asks_the_door_for_its_edition(
    door, level, trace_level, trace_depth
):
    text = analysis_bridge.trace_markdown(
        "trazas_0_0_1.epyson", level, language="es", unit_system="SI_kN_m"
    )
    edition = door.calls["edition"]
    assert edition.level == ("level", trace_level)
    assert edition.depth == ("depth", trace_depth)
    assert edition.language == "es"
    assert door.calls["system"] == "SI_kN_m"
    assert text == "## B1 trace-1\n## B2 trace-2"


def test_an_unknown_level_is_refused_by_name(door):
    with pytest.raises(ValueError, match="'detailed'"):
        analysis_bridge.trace_markdown(
            "t.epyson", "detailed", language="en", unit_system="SI_kN_m"
        )


def test_an_unreachable_door_is_refused(monkeypatch):
    def absent(module, *, why):
        raise analysis_bridge.TraceUnavailableError(f"{why} needs {module}")

    monkeypatch.setattr(analysis_bridge, "load_backend", absent)
    error = analysis_bridge.TraceUnavailableError
    with pytest.raises(error, match="epy_analysis"):
        analysis_bridge.trace_markdown(
            "t.epyson", "basic", language="en", unit_system="SI_kN_m"
        )


def test_a_report_is_built_from_the_traces_at_a_level(door, tmp_path):
    report = Report.from_traces(
        tmp_path / "trazas_0_0_1.epyson",
        "expanded",
        language="en",
        unit_system="SI_kN_m",
        theme="corporate",
    )
    assert report.source.startswith("## B1 trace-1")
    assert report.base_dir == tmp_path
    assert report.theme_id == "corporate"
