"""The door serves ``Report`` lazily, and as the real class to pyright."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

import epy_reports.epy_suite_connect as door
from epy_reports.report import Report


def test_the_door_serves_the_real_report_class() -> None:
    assert door.Report is Report
    assert "Report" in door.__all__


def test_an_unknown_door_name_is_refused_by_name() -> None:
    with pytest.raises(AttributeError, match="Nothing"):
        getattr(door, "Nothing")  # noqa: B009 - the lazy door resolves names at run time


def test_the_lazy_report_is_the_real_class_for_pyright(tmp_path) -> None:
    """Pyright must read ``Report`` as a class, not as ``object``."""
    probe = tmp_path / "probe.py"
    probe.write_text(
        "from epy_reports.epy_suite_connect import Report\n"
        "reveal_type(Report)\n",
        encoding="utf-8",
    )
    done = subprocess.run(
        [
            sys.executable, "-m", "pyright", str(probe),
            "--pythonpath", sys.executable,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join(p for p in sys.path if p),
        },
    )
    assert 'Type of "Report" is "type[Report]"' in done.stdout, done.stdout



def test_every_shipped_fix_names_a_module_that_holds_its_literal():
    import importlib.util
    from pathlib import Path

    from epy_export import epy_suite_connect as export_door

    from epy_reports import epy_suite_connect as door

    assert all(row in door.SHIPPED_FIXES for row in export_door.SHIPPED_FIXES)
    for row in door.SHIPPED_FIXES:
        assert set(row) == {"module", "literal"}
        spec = importlib.util.find_spec(row["module"])
        assert spec is not None
        assert spec.origin is not None
        source = Path(spec.origin).read_text(encoding="utf-8")
        assert row["literal"] in source
