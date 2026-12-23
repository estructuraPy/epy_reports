"""Tests for ``epy_reports``."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from importlib import resources
from pathlib import Path

import pytest

import epy_reports


def test_the_package_reaches_the_shared_pin():
    # The wiring, not the function. Planting the defect -- deleting the
    # call from __init__ -- must fail something, and this is what.
    assert hasattr(epy_reports, "pin_system_icu")
    from epy_export import pin_system_icu

    assert epy_reports.pin_system_icu is pin_system_icu


def test_the_pin_is_reentrant():
    """Calling it again after package import must be a no-op."""
    epy_reports.pin_system_icu()
    epy_reports.pin_system_icu()


def test_qt_imports_after_the_package_is_imported():
    """Qt must load once importing this package has pinned ICU.

    The strongest statement available here, and it is not a formality:
    in this conda environment PySide6.QtCore raises WinError 127 without
    the pin -- measured when epy_export's own Qt tests skipped the whole
    file until the call was added.
    """
    from PySide6 import QtCore  # noqa: PLC0415

    assert QtCore.qVersion()


ROOT = Path(__file__).resolve().parents[1]
ISS = ROOT / "packaging_tools" / "epy_reports.iss"


def _installer_version() -> str:
    """Return the version the Windows installer script declares."""
    text = ISS.read_text(encoding="utf-8-sig")
    match = re.search(r'^#define\s+AppVersion\s+"([^"]+)"', text, re.M)
    assert match, f"{ISS.name} declares no AppVersion"
    return match.group(1)


def test_the_installer_declares_the_same_version() -> None:
    assert epy_reports.__version__ == _installer_version()


def test_it_is_a_release_number() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", epy_reports.__version__)


def test_the_changelog_has_a_heading_for_it() -> None:
    # A tag whose changelog says "Unreleased" is a release nobody can
    # read the notes for.
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{epy_reports.__version__}]" in changelog


_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")


def _run_isolated(
    blocked_modules: tuple[str, ...], probe: str
) -> subprocess.CompletedProcess:
    header = (
        "import builtins\n"
        "_real_import = builtins.__import__\n"
        f"_blocked = {blocked_modules!r}\n"
        "\n"
        "def _fake_import(name, *args, **kwargs):\n"
        "    if any(name == b or name.startswith(b + '.')\n"
        "           for b in _blocked):\n"
        "        raise ImportError('blocked for isolation test: ' + name)\n"
        "    return _real_import(name, *args, **kwargs)\n"
        "\n"
        "builtins.__import__ = _fake_import\n"
        "\n"
    )
    script = header + textwrap.dedent(probe).strip() + "\n"
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = _SRC_DIR + (os.pathsep + existing if existing else "")
    return subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )


class TestImportWithoutPySide6:
    def test_import_succeeds(self):
        result = _run_isolated(
            ("PySide6", "PyQt6", "PyQt5", "PySide2"),
            "import epy_reports\nprint('OK')",
        )
        assert result.returncode == 0, result.stderr
        assert "OK" in result.stdout

    def test_report_class_still_available(self):
        probe = """
            import epy_reports
            assert hasattr(epy_reports, "Report")
            print('OK')
        """
        result = _run_isolated(("PySide6", "PyQt6", "PyQt5", "PySide2"), probe)
        assert result.returncode == 0, result.stderr
        assert "OK" in result.stdout

    def test_report_to_html_works_without_qt(self, tmp_path):
        # to_html() never touches Qt (only to_pdf() does) — must work headless
        # (e.g. CI/CLI usage) with no Qt binding present at all.
        out_path = (tmp_path / "isolated_report.html").as_posix()
        probe = f"""
            import epy_reports
            report = epy_reports.Report("# Title\\n\\nBody text.")
            out_path = {out_path!r}
            report.to_html(out_path)
            import os
            assert os.path.isfile(out_path)
            print('OK')
        """
        result = _run_isolated(("PySide6", "PyQt6", "PyQt5", "PySide2"), probe)
        assert result.returncode == 0, result.stderr
        assert "OK" in result.stdout


# ---------------------------------------------------------------------------
# _config folders: every file is declared, every declaration exists
# ---------------------------------------------------------------------------

_CONFIG = Path(str(resources.files("epy_reports._config")))
_CATALOGS = {
    "_media": ("medium_id", "media_assets"),
    "_templates": ("template_id", "template_assets"),
    "_vendors": ("vendor_id", "vendor_libraries"),
}


@pytest.mark.parametrize(("folder", "declared"), sorted(_CATALOGS.items()))
def test_asset_folder_matches_its_declaring_epyson(folder, declared):
    """The ``files`` list of a folder's catalog names exactly its assets.

    The catalog opens with the id key of its folder (``<singular>_id``),
    equal to its file stem.
    """
    id_key, catalog_id = declared
    directory = _CONFIG / folder
    catalog = json.loads(
        (directory / f"{catalog_id}.epyson").read_text(encoding="utf-8")
    )
    assert next(iter(catalog)) == id_key
    assert catalog[id_key] == catalog_id
    present = {
        p.name
        for p in directory.iterdir()
        if p.is_file() and p.suffix not in {".py", ".pyc"}
        and p.name != f"{catalog_id}.epyson"
    }
    assert set(catalog["files"]) == present
    assert len(catalog["files"]) == len(set(catalog["files"]))
