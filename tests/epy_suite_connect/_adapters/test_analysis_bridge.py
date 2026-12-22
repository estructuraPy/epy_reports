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

    def render_trace_check(self, record, language, unit_map=None):
        self.hand_call = (record, language, unit_map)
        return SimpleNamespace(to_markdown=lambda: f"HAND {record['id']}")


def _memo(monkeypatch, traces, gaps=()):
    fake = _MemoDoor(traces, gaps)
    monkeypatch.setattr(
        analysis_bridge, "load_backend", lambda module, *, why: fake
    )
    return fake


_ARGS = {
    "language": "en",
    "project_name": "P",
    "element_kind": "beam",
    "standard_id": "aisc",
    "library": "epy_steel",
}


def test_a_memo_check_carries_the_numbers_the_trace_stored(monkeypatch):
    values = SimpleNamespace(
        demand=120.0, capacity=150.0, dcr=0.8, unit="kN"
    )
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
        analysis_bridge.TraceUnavailableError,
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


def test_the_memo_of_a_real_timber_trace_prints_the_kernels_numbers(tmp_path):
    """A real kernel, recorded with ``record_check`` and read back from file.

    The fire bending check of epy_timber records demand, capacity, unit and
    DCR; the memo must print exactly those, never recompute them.
    """
    from epy_export import load_backend

    timber = load_backend("epy_timber", why="run a real kernel")
    timber_door = load_backend(
        "epy_timber.epy_suite_connect", why="record its trace"
    )
    analysis = load_backend(
        "epy_analysis.epy_suite_connect", why="write the traces file"
    )
    result = timber.check_fire_resistance(
        b_m=0.140, d_m=0.235, fire_resistance_min=30.0, Fb_MPa=24.0,
        Fv_MPa=2.5, Mu_kNm=5.0, exposed_faces=3, product_type="glulam",
        standard="nds_2018",
    )
    trace = timber_door.record_fire_trace(
        result, standard_id="nds_2018", Fb_MPa=24.0, Mu_kNm=5.0
    )
    verdict = trace.recorded[-1]
    capacity = verdict.check.capacity
    assert capacity == trace.recorded[-2].result.value
    path = analysis.write_traces_file(tmp_path, {"B1": trace}, "0.0.1")

    text = analysis_bridge.memo_markdown(
        path, language="en", project_name="Probe", element_kind="beam",
        standard_id="nds_2018", library="epy_timber",
    )

    assert r"\text{Demand} &= 5\,\mathrm{kN}·\mathrm{m}" in text
    # The kernel records how it reached the capacity, so the memo writes
    # the formula, the substituted values, and then the kernel's own number.
    after = text.split(r"\text{Capacity} &= ", 1)[1]
    chain = after.split(r"\text{Demand-capacity ratio}", 1)[0]
    assert chain.startswith(r"K_{fire} \cdot F_{b} \cdot S_{eff}")
    assert f"&= {capacity:.5g}\\," in chain
    assert f"= {result.dcr_bending:.4f}" in text
    assert "Overall status:** SAFE" in text
    assert "2018awca" in text
