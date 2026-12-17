from __future__ import annotations

import epy_reports.epy_suite_connect as door


def test_the_door_names_its_report_lazily():
    from epy_reports.report import Report

    assert door.Report is Report


def test_every_exported_name_resolves():
    for name in door.__all__:
        assert getattr(door, name) is not None
