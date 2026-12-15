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


def test_write_then_read_user_theme_json_round_trips(tmp_path):
    """A written user theme file reads back with the same payload."""
    path = tmp_path / "custom.epyson"
    payload = {"layout_name": "custom", "display_name": "Custom"}
    _loader.write_user_theme_json(path, payload)
    assert _loader.read_user_theme_json(path) == payload


def test_read_user_theme_json_bad_json_raises(tmp_path):
    """Malformed JSON on disk raises JSONDecodeError, not silently ignored."""
    path = tmp_path / "broken.epyson"
    path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        _loader.read_user_theme_json(path)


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
