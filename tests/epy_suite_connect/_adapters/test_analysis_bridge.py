from __future__ import annotations

from types import SimpleNamespace

import pytest
from epy_export.epy_suite_connect import BackendUnavailableError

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
        edition = SimpleNamespace(
            level=level,
            depth=depth,
            language=language,
            selects=lambda step: step.level != "basic_only",
        )
        self.calls["asked_edition"] = edition
        return edition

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
    assert analysis_bridge.level_ids() == ("basic", "expanded", "step_by_step")


@pytest.mark.parametrize(
    ("level", "trace_level", "trace_depth"),
    [
        ("basic", "basic", "stated"),
        ("expanded", "memoria", "stated"),
    ],
)
def test_each_level_asks_the_door_for_its_edition(
    door, level, trace_level, trace_depth
):
    text = analysis_bridge.trace_markdown(
        "trazas_0_0_1.epyson",
        level,
        language="es",
        unit_system="SI_kN_m",
        **_PAGE,
    )
    edition = door.calls["edition"]
    assert edition.level == ("level", trace_level)
    assert edition.depth == ("depth", trace_depth)
    assert edition.language == "es"
    assert door.calls["system"] == "SI_kN_m"
    assert text == "## B1 trace-1\n## B2 trace-2"


_PAGE = {"text_width_mm": 160.0, "font_size_pt": 11.0}


class _HandStep:
    def __init__(self, step_id, level="memoria"):
        self.step_id = step_id
        self.level = level

    def to_record(self):
        return {"id": self.step_id}


class _HandCatalog:
    def __init__(self, worded):
        self._worded = worded

    def resolves(self, step_id):
        return step_id in self._worded

    @staticmethod
    def title(title_id, language):
        return f"{title_id}/{language}"

    @staticmethod
    def label(step_id, language):
        return f"{step_id}/{language}"


class _HandDoor(_Door):
    TextWidth = staticmethod(lambda width_mm, size_pt: (width_mm, size_pt))

    """The analysis door and the epy_hand door, in one stand-in."""

    def __init__(self, traces):
        super().__init__()
        self._traces = traces
        self.hand_calls: list[tuple[object, str, object]] = []

    def read_traces_file(self, path):
        return self._traces

    def load_trace_catalog(self, library, catalog_id):
        return _HandCatalog({"a", "b", "c"})

    def emit_trace_entries(self, traces, edition, presenter):
        raise AssertionError("step_by_step never asks for the emitted text")

    def epy_units_presenter(self, system):
        raise AssertionError("the hand calculation keeps the native units")

    def render_trace_step(self, record, language, unit_map=None):
        self.hand_calls.append((record, language, unit_map))
        return SimpleNamespace(
            to_markdown=lambda width: f"HAND {record['id']}"
        )


def _hand_trace(steps, catalog=("lib", "cat")):
    return SimpleNamespace(recorded=steps, trace_catalog=catalog, title_id="t")


def test_step_by_step_prints_each_step_as_a_hand_calculation(monkeypatch):
    trace = _hand_trace(
        [
            _HandStep("a"),
            _HandStep("v1.declared"),
            _HandStep("b", level="basic_only"),
            _HandStep("c"),
        ]
    )
    v1_only = _hand_trace([_HandStep("v1.x")], catalog=None)
    fake = _HandDoor({"B1": trace, "B0": v1_only})
    monkeypatch.setattr(
        analysis_bridge, "load_backend", lambda module, *, why: fake
    )
    text = analysis_bridge.trace_markdown(
        "t.epyson",
        "step_by_step",
        language="es",
        unit_system="SI_kN_m",
        **_PAGE,
    )
    assert text == "## t/es\n\n### a/es\n\nHAND a\n### c/es\n\nHAND c"
    assert fake.hand_calls == [
        ({"id": "a"}, "es", {}),
        ({"id": "c"}, "es", {}),
    ]
    edition = fake.calls["asked_edition"]
    assert edition.level == ("level", "memoria")
    assert edition.depth == ("depth", "expanded")


def test_step_by_step_without_epy_hand_is_refused(monkeypatch):
    fake = _HandDoor({"B1": _hand_trace([_HandStep("a")])})

    def load(module, *, why):
        if module == analysis_bridge.HAND_DOOR:
            raise analysis_bridge.BackendUnavailableError(f"{why}: {module}")
        return fake

    monkeypatch.setattr(analysis_bridge, "load_backend", load)
    with pytest.raises(BackendUnavailableError, match="hand calculations"):
        analysis_bridge.trace_markdown(
            "t.epyson",
            "step_by_step",
            language="en",
            unit_system="SI_kN_m",
            **_PAGE,
        )


def test_an_unknown_level_is_refused_by_name(door):
    with pytest.raises(ValueError, match="'detailed'"):
        analysis_bridge.trace_markdown(
            "t.epyson",
            "detailed",
            language="en",
            unit_system="SI_kN_m",
            **_PAGE,
        )


def test_an_unreachable_door_is_refused(monkeypatch):
    def absent(module, *, why):
        raise BackendUnavailableError(f"{why} needs {module}")

    monkeypatch.setattr(analysis_bridge, "load_backend", absent)
    error = BackendUnavailableError
    with pytest.raises(error, match="epy_analysis"):
        analysis_bridge.trace_markdown(
            "t.epyson", "basic", language="en", unit_system="SI_kN_m", **_PAGE
        )


def test_a_report_is_built_from_the_traces_at_a_level(door, tmp_path):
    report = Report.from_traces(
        tmp_path / "trazas_0_0_1.epyson",
        "expanded",
        title="Fire check",
        language="en",
        unit_system="SI_kN_m",
        theme="corporate",
    )
    assert report.source.startswith("# Fire check\n\n## B1 trace-1")
    assert report.base_dir == tmp_path
    assert report.theme_id == "corporate"


class _Step:
    def __init__(self, step_id, kind, status="pass", check=None):
        self.step_id = step_id
        self.kind = kind
        self.status = status
        self.check = check
        self.symbol = r"\mathrm{DCR}\le 1"
        self.cite_key = "AISC360_22"
        self.locus_kind = "equation"
        self.locus = "F2-1"

    def to_record(self):
        return {"id": self.step_id}


class _Trace:
    def __init__(self, steps, catalog=("lib", "cat")):
        self.recorded = steps
        self.trace_catalog = catalog


class _Catalog:
    @staticmethod
    def label(step_id, language):
        return f"{step_id}/{language}"


class _MemoDoor(_Door):
    def __init__(self, traces, gaps=()):
        super().__init__()
        self._traces = traces
        self._gaps = gaps

    def read_traces_file(self, path):
        return self._traces

    def check_field_gaps(self, trace):
        return self._gaps

    def load_trace_catalog(self, library, catalog_id):
        return _Catalog()

    def CalcMemo(self, **kwargs):  # noqa: N802
        self.memo = kwargs
        text = "MEMO " + kwargs["element_id"]
        return SimpleNamespace(render_markdown=lambda: text)

    def MemoCheck(self, **kwargs):  # noqa: N802
        return SimpleNamespace(**kwargs)

    TextWidth = staticmethod(lambda width_mm, size_pt: (width_mm, size_pt))

    def render_trace_check(self, record, language, unit_map=None):
        self.hand_call = (record, language, unit_map)
        return SimpleNamespace(
            to_markdown=lambda width: f"HAND {record['id']}"
        )


def _memo(monkeypatch, traces, gaps=()):
    fake = _MemoDoor(traces, gaps)
    monkeypatch.setattr(
        analysis_bridge, "load_backend", lambda module, *, why: fake
    )
    return fake


_ARGS = {
    "text_width_mm": 160.0,
    "font_size_pt": 11.0,
    "language": "en",
    "project_name": "P",
    "element_kind": "beam",
    "standard_id": "aisc",
    "library": "epy_steel",
}


def test_a_memo_check_carries_the_numbers_the_trace_stored(monkeypatch):
    values = SimpleNamespace(demand=120.0, capacity=150.0, dcr=0.8, unit="kN")
    trace = _Trace(
        [_Step("a", "formula"), _Step("v", "check", "pass", values)]
    )
    fake = _memo(monkeypatch, {"B1": trace})
    text = analysis_bridge.memo_markdown("t.epyson", **_ARGS)
    assert text == "MEMO B1"
    (check,) = fake.memo["checks"]
    assert check.dcr == 0.8 and check.status == "SAFE"
    assert check.inputs == {"demand": 120.0, "capacity": 150.0}
    assert check.input_units == {"demand": "kN", "capacity": "kN"}
    assert check.name == "v/en"
    assert check.code_refs == ["AISC360_22, equation F2-1"]
    assert check.calc_markdown == "HAND v"
    assert fake.hand_call == ({"id": "v"}, "en", {})


def test_a_memo_without_epy_hand_is_refused_by_the_check_it_would_lose(
    monkeypatch,
):
    values = SimpleNamespace(demand=1.0, capacity=2.0, dcr=0.5, unit="kN")
    fake = _MemoDoor({"B1": _Trace([_Step("v", "check", "pass", values)])})

    def load(module, *, why):
        if module == analysis_bridge.HAND_DOOR:
            raise analysis_bridge.BackendUnavailableError(
                f"{module} is not installed"
            )
        return fake

    monkeypatch.setattr(analysis_bridge, "load_backend", load)
    with pytest.raises(
        BackendUnavailableError,
        match="epy_hand is required to render the hand calculation of check "
        "'v'",
    ):
        analysis_bridge.memo_markdown("t.epyson", **_ARGS)


def test_each_check_prints_its_own_unit(monkeypatch):
    force = SimpleNamespace(demand=1.0, capacity=2.0, dcr=0.5, unit="kN")
    stress = SimpleNamespace(demand=3.0, capacity=6.0, dcr=0.5, unit="MPa")
    trace = _Trace(
        [
            _Step("f", "check", "pass", force),
            _Step("s", "check", "pass", stress),
        ]
    )
    fake = _memo(monkeypatch, {"B1": trace})
    analysis_bridge.memo_markdown("t.epyson", **_ARGS)
    first, second = fake.memo["checks"]
    assert set(first.input_units.values()) == {"kN"}
    assert set(second.input_units.values()) == {"MPa"}


def test_a_failed_check_is_a_failure_and_an_uncited_one_has_no_reference(
    monkeypatch,
):
    values = SimpleNamespace(demand=2.0, capacity=1.0, dcr=2.0, unit="MPa")
    step = _Step("v", "check", "fail", values)
    step.cite_key = None
    fake = _memo(monkeypatch, {"B1": _Trace([step])})
    analysis_bridge.memo_markdown("t.epyson", **_ARGS)
    (check,) = fake.memo["checks"]
    assert check.status == "FAILURE" and check.code_refs == []


def test_a_trace_without_checks_or_catalogue_makes_no_memo(monkeypatch):
    _memo(
        monkeypatch,
        {
            "A": _Trace([_Step("a", "formula")]),
            "B": _Trace([_Step("v", "check")], catalog=None),
        },
    )
    assert analysis_bridge.memo_markdown("t.epyson", **_ARGS) == ""


def test_checks_without_numbers_are_refused_never_computed(monkeypatch):
    _memo(
        monkeypatch,
        {"B1": _Trace([_Step("v", "check")])},
        gaps=("v",),
    )
    with pytest.raises(ValueError, match="without demand"):
        analysis_bridge.memo_markdown("t.epyson", **_ARGS)


def _fire_checked_beam():
    """A real timber beam checked in fire (NDS 2018 Ch. 16) with its trace."""
    from epy_export.epy_suite_connect import load_backend

    timber = load_backend("epy_timber", why="run a real kernel")
    beam = timber.TimberBeam(
        section_id="6x10",
        material_id="dougfir_larch_no2",
        span_m=4.0,
        unbraced_length_m=0.0,
        standard="nds_2018",
        philosophy="LRFD",
        load_duration="ten_years",
        moisture_content=12.0,
        temperature_c=20.0,
    )
    demand = timber.FireDemand(
        resistance_min=60.0, exposed_faces=3, Nx_kN=0.0, My_kNm=5.0, Mz_kNm=0.0
    )
    result = beam.check_fire(demand, unbraced_length_m=0.0)
    return result, beam.get_trace()


def test_the_memo_of_a_real_timber_trace_prints_the_kernels_numbers(tmp_path):
    """A real kernel, recorded with ``record_check`` and read back from file.

    The fire check of epy_timber records the reduced section, the fire
    member strength and the interaction ratio; the memo must print exactly
    those, never recompute them, even for a dimensionless check.
    """
    from epy_export import load_backend

    analysis = load_backend(
        "epy_analysis.epy_suite_connect", why="write the traces file"
    )
    result, trace = _fire_checked_beam()
    verdict = trace.recorded[-1]
    assert verdict.check.dcr == result["dcr"]
    path = analysis.write_traces_file(tmp_path, {"B1": trace}, "0.0.1")

    text = analysis_bridge.memo_markdown(
        path,
        language="en",
        project_name="Probe",
        element_kind="beam",
        standard_id="nds_2018",
        library="epy_timber",
        **_PAGE,
    )

    # The kernel records the bending stress it checked and the ratio; the
    # memo writes the kernel's own numbers through epy_hand.
    assert "## 1. Interaction ratio of the member in fire" in text
    assert r"f_{b,y} &= " in text
    assert f"\\text{{Demand}} &= {result['dcr']:.5g}" in text
    assert r"\text{Capacity} &= 1" in text
    assert "Overall status:** SAFE" in text
    assert "2018awch, section Sec. 16.2.3" in text


def _real_timber_traces(tmp_path):
    """The fire trace of epy_timber, recorded and written to file."""
    from epy_export.epy_suite_connect import load_backend

    analysis = load_backend(
        "epy_analysis.epy_suite_connect", why="write the traces file"
    )
    _, trace = _fire_checked_beam()
    path = analysis.write_traces_file(tmp_path, {"B1": trace}, "0.0.1")
    return path, trace


@pytest.mark.parametrize(
    ("language", "demand", "capacity"),
    [("en", "Demand", "Capacity"), ("es", "Demanda", "Capacidad")],
)
def test_step_by_step_of_a_real_timber_trace_is_the_hand_calculation(
    tmp_path, language, demand, capacity
):
    path, trace = _real_timber_traces(tmp_path)
    verdict = trace.recorded[-1]

    text = analysis_bridge.trace_markdown(
        path, "step_by_step", language=language, unit_system="SI_kN_m", **_PAGE
    )

    # Every worded step has its heading, and the check prints the kernel's
    # own numbers through epy_hand: the char depth, the fire strength and
    # the interaction ratio.
    assert text.startswith("## ")
    assert text.count("\n### ") >= len(trace.recorded) - 1
    assert r"a_{char} &= \frac{\beta_{n}" in text
    assert r"F_{b}' &= F_{b}^{\ast} \cdot" in text
    assert rf"\text{{{demand}}} &= {verdict.check.demand:.5g}" in text
    assert rf"\text{{{capacity}}} &= 1" in text
    assert "2018awch" in text
