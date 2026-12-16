"""Tests for ``epy_reports._core._loaders._loader``."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

import pytest

from epy_reports._core._loaders import _loader

# ---------------------------------------------------------------------------
# user theme read/write/list
# ---------------------------------------------------------------------------


def test_write_user_theme_json_round_trips_with_leaf_objects_inline(tmp_path):
    """A written theme reads back equal; a leaf object is one line."""
    path = tmp_path / "custom.epyson"
    payload = {
        "display_name": "Custom",
        "palette": {"primary": "#112233", "text": "#000000"},
        "typography": {
            "fonts": {"text": "A", "code": "B"},
            "scales": {"h1": {"size": 20, "weight": 700}},
        },
    }
    _loader.write_user_theme_json(path, payload)
    text = path.read_text(encoding="utf-8")
    assert json.loads(text) == payload
    assert '"palette": {"primary": "#112233", "text": "#000000"}' in text
    assert '"fonts": {"text": "A", "code": "B"}' in text
    assert '"h1": {"size": 20, "weight": 700}' in text


def test_list_user_theme_files_empty_dir_absent(tmp_path):
    """A non-existent user-theme dir yields an empty list, not an error."""
    assert _loader.list_user_theme_files(tmp_path / "does_not_exist") == []


def test_list_user_theme_files_lists_epyson_only(tmp_path):
    """Only ``.epyson`` files in the directory are listed, sorted by name."""
    (tmp_path / "b.epyson").write_text("{}", encoding="utf-8")
    (tmp_path / "a.epyson").write_text("{}", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")
    files = _loader.list_user_theme_files(tmp_path)
    assert [p.name for p in files] == ["a.epyson", "b.epyson"]

# ---------------------------------------------------------------------------
# _config folders: every file is declared, every declaration exists
# ---------------------------------------------------------------------------

_CONFIG = Path(str(resources.files("epy_reports._config")))
_CATALOGS = {
    "_citations": "citation_styles",
    "_media": "media_assets",
    "_templates": "template_assets",
    "_vendor": "vendor_libraries",
}


@pytest.mark.parametrize(("folder", "catalog_id"), sorted(_CATALOGS.items()))
def test_asset_folder_matches_its_declaring_epyson(folder, catalog_id):
    """The ``files`` list of a folder's catalog names exactly its assets."""
    directory = _CONFIG / folder
    catalog = json.loads(
        (directory / f"{catalog_id}.epyson").read_text(encoding="utf-8")
    )
    assert catalog["catalog_id"] == catalog_id
    present = {
        p.name
        for p in directory.iterdir()
        if p.is_file() and p.suffix not in {".py", ".pyc"}
        and p.name != f"{catalog_id}.epyson"
    }
    assert set(catalog["files"]) == present
    assert len(catalog["files"]) == len(set(catalog["files"]))
