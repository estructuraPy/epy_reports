"""Tests for ``epy_reports.epy_suite_connect._studio._connect``."""

from __future__ import annotations

from epy_export._core import _studio_connect as contract

from epy_reports import epy_suite_connect
from epy_reports.epy_suite_connect._studio import _connect

_NAMES = (
    "Handoff",
    "StudioConnectError",
    "available",
    "command",
    "handoff",
    "open_app",
)


def test_adapter_declares_exactly_the_contract_names() -> None:
    assert sorted(_connect.__all__) == sorted(_NAMES)


def test_adapter_reexports_the_suite_wide_contract_objects() -> None:
    # A thin adapter: every name is the very object of the suite-wide
    # contract, never a copy that could drift from it.
    for name in _NAMES:
        assert getattr(_connect, name) is getattr(contract, name)


def test_package_surface_exposes_the_adapter_objects() -> None:
    for name in _NAMES:
        assert getattr(epy_suite_connect, name) is getattr(_connect, name)
