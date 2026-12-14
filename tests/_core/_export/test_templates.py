"""Tests for ``epy_reports._core._export._templates``."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from epy_reports._core._export import _templates as templates


@pytest.fixture
def base_dir(tmp_path):
    """Provide a temporary templates directory."""
    return tmp_path / "templates"


def test_save_list_load_delete_roundtrip(base_dir):
    data = {
        "theme": "corporate",
        "csl": "ieee",
        "footer": "ANM Ingeniería",
        "page_numbers": "true",
        "cover": "false",
        "logo": "",
    }
    templates.save_template("My Style", data, base_dir=base_dir)
    assert templates.list_templates(base_dir=base_dir) == ["My Style"]

    loaded = templates.load_template("My Style", base_dir=base_dir)
    assert loaded == data

    templates.delete_template("My Style", base_dir=base_dir)
    assert templates.list_templates(base_dir=base_dir) == []


def test_on_disk_json_is_single_line(base_dir):
    data = {"theme": "x", "csl": "apa", "footer": "f", "cover": "true"}
    templates.save_template("compact", data, base_dir=base_dir)
    path = base_dir / "compact.json"
    content = path.read_text(encoding="utf-8")
    # The leaf object must be a single line (no newline inside).
    assert "\n" not in content.strip()


def test_list_empty_when_dir_absent(base_dir):
    assert templates.list_templates(base_dir=base_dir) == []


def test_load_missing_raises(base_dir):
    with pytest.raises(FileNotFoundError):
        templates.load_template("nope", base_dir=base_dir)


def test_delete_missing_is_noop(base_dir):
    # Should not raise.
    templates.delete_template("ghost", base_dir=base_dir)


def test_empty_name_rejected(base_dir):
    with pytest.raises(ValueError):
        templates.save_template("///", {"theme": "x"}, base_dir=base_dir)


_app: QApplication | None = None


@pytest.fixture(scope="module")
def qapp():
    """Provide a module-scoped QApplication instance.

    ``_config_base_dir`` reads ``QStandardPaths`` which requires a Qt
    application context to resolve the writable config location.
    """
    global _app
    if _app is None:
        _instance = QApplication.instance()
        _app = (
            _instance
            if isinstance(_instance, QApplication)
            else QApplication([])
        )
    return _app


def test_config_base_dir_under_app_namespace(qapp):
    """The default templates dir lives under the epy_reports config tree."""
    path = templates._config_base_dir()
    assert isinstance(path, Path)
    assert path.parts[-2:] == ("epy_reports", "templates")


def test_resolve_base_prefers_explicit(qapp, tmp_path):
    """An explicit base_dir overrides the config default."""
    assert templates._resolve_base(tmp_path) == tmp_path


def test_resolve_base_falls_back_to_config(qapp):
    """A None base_dir resolves to the config location."""
    assert templates._resolve_base(None) == templates._config_base_dir()


def test_save_uses_config_dir_when_no_base(qapp, monkeypatch, tmp_path):
    """save_template lands in the resolved config dir when no base given."""
    target = tmp_path / "cfg-templates"
    monkeypatch.setattr(templates, "_config_base_dir", lambda: target)
    templates.save_template("Default Dir", {"theme": "corporate"})
    assert (target / "Default Dir.json").exists()
    assert "Default Dir" in templates.list_templates()
