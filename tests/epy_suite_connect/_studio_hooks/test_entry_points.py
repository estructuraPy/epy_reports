"""Tests for ``epy_reports.epy_suite_connect._studio_hooks._entry_points``."""

from __future__ import annotations

import pytest

from epy_reports import Report
from epy_reports import epy_suite_connect as door
from epy_reports.epy_suite_connect._studio_hooks import _entry_points


def test_the_door_publishes_report_lazily():
    assert door.Report is Report


def test_an_unknown_name_is_refused():
    missing = "not_a_published_name"
    with pytest.raises(AttributeError):
        _entry_points.__getattr__(missing)
    with pytest.raises(AttributeError):
        getattr(door, missing)
