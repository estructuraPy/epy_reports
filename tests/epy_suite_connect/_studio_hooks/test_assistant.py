"""Tests for ``epy_reports.epy_suite_connect._studio_hooks.assistant``."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import types

import pytest

from epy_reports.epy_suite_connect._studio_hooks import assistant


def test_available_is_false_when_the_probe_raises(monkeypatch):
    """A find_spec() that fails means the capability is absent."""

    def _broken(name, *args, **kwargs):
        raise ImportError("epy_agent is broken")

    monkeypatch.setattr(importlib.util, "find_spec", _broken)
    assert assistant.available() is False


def test_create_panel_refuses_when_unavailable(monkeypatch):
    """Asking for the panel without epy_agent names what is missing."""
    monkeypatch.setattr(assistant, "available", lambda: False)
    with pytest.raises(assistant.AssistantUnavailableError, match="epy_agent"):
        assistant.create_panel(
            app_id="x", profile="p", context_provider=dict
        )


def _install_door(monkeypatch, panel_ok: bool) -> list[dict[str, object]]:
    """Install a fake ``epy_agent`` publishing its entry points on the door."""
    built: list[dict[str, object]] = []
    module = types.ModuleType("epy_agent")
    module.__spec__ = importlib.machinery.ModuleSpec("epy_agent", None)
    door = types.ModuleType("epy_agent.epy_suite_connect")
    monkeypatch.setattr(
        door, "panel_available", lambda: panel_ok, raising=False
    )

    def panel(**arguments):
        built.append(arguments)
        return "panel"

    monkeypatch.setattr(door, "AssistantPanel", panel, raising=False)
    monkeypatch.setattr(module, "epy_suite_connect", door, raising=False)
    monkeypatch.setitem(sys.modules, "epy_agent", module)
    monkeypatch.setitem(sys.modules, "epy_agent.epy_suite_connect", door)
    return built


@pytest.mark.parametrize("panel_ok", [True, False])
def test_available_follows_the_door_probe(monkeypatch, panel_ok):
    """The probe is read from the epy_agent door, not from its package root."""
    _install_door(monkeypatch, panel_ok)
    assert assistant.available() is panel_ok


def test_create_panel_builds_through_the_door(monkeypatch):
    built = _install_door(monkeypatch, True)
    panel = assistant.create_panel(
        app_id="epy_reports", profile="p", context_provider=dict, language="en"
    )
    assert panel == "panel"
    assert built == [
        {
            "app_id": "epy_reports",
            "profile": "p",
            "context_provider": dict,
            "apply_callback": None,
            "language": "en",
            "parent": None,
        }
    ]
