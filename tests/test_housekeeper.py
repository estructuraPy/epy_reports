"""Tests for housekeeper.py — the minimal ePy Suite housekeeper.

The module is loaded via importlib.util so it can be exercised without
having it on sys.path as a regular package.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

# ---------------------------------------------------------------------------
# Loader helper
# ---------------------------------------------------------------------------

_HK_PATH = Path(__file__).resolve().parent.parent / "housekeeper.py"


def _load_housekeeper() -> Any:
    """Load housekeeper.py as a module from its absolute path.

    Returns:
        The loaded module. Typed Any because the tests below set
        attributes on it -- LIB_ROOT, the quality-check hooks -- and
        a ModuleType has none of them declared. Replacing a module's
        globals is exactly the dynamic boundary a checker cannot see
        across; what keeps it honest is that every name assigned here
        is read back by the script under test.

    Raises:
        ImportError: Naming the file. A spec that is None, or one
            with no loader, used to surface as an AttributeError on
            None that named nothing.
    """
    spec = importlib.util.spec_from_file_location("housekeeper", _HK_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the housekeeper at {_HK_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# Sandbox builder
# ---------------------------------------------------------------------------


def _build_sandbox(base: Path) -> dict[str, Path]:
    """Create a fake library tree for housekeeper tests.

    Structure::
        base/
          src/
            mylib/__pycache__/          ← cache dir to collect
              module.cpython-310.pyc   ← .pyc to collect
            mylib/module.py            ← protected source
          tests/
            .pytest_cache/             ← cache dir to collect
          build/
            artifact.pyo               ← .pyo to collect
          .ruff_cache/                 ← cache dir to collect (top-level)
          housekeeper.py               ← protected
          pyproject.toml               ← protected
    """
    paths = {}

    # Protected source
    src = base / "src" / "mylib"
    src.mkdir(parents=True)
    (src / "module.py").write_text("# source", encoding="utf-8")
    paths["source_py"] = src / "module.py"

    # __pycache__ dir + .pyc inside
    pycache = src / "__pycache__"
    pycache.mkdir()
    pyc = pycache / "module.cpython-310.pyc"
    pyc.write_bytes(b"fake")
    paths["pycache_dir"] = pycache
    paths["pyc_file"] = pyc

    # .pytest_cache dir (inside tests/)
    test_dir = base / "tests"
    test_dir.mkdir()
    pytest_cache = test_dir / ".pytest_cache"
    pytest_cache.mkdir()
    paths["pytest_cache"] = pytest_cache

    # .ruff_cache at top level
    ruff_cache = base / ".ruff_cache"
    ruff_cache.mkdir()
    paths["ruff_cache"] = ruff_cache

    # .pyo file inside a build directory
    build_dir = base / "build"
    build_dir.mkdir()
    pyo = build_dir / "artifact.pyo"
    pyo.write_bytes(b"fake")
    paths["pyo_file"] = pyo

    # Protected file at root
    (base / "housekeeper.py").write_text("# housekeeper", encoding="utf-8")
    (base / "pyproject.toml").write_text("[project]", encoding="utf-8")

    return paths


# ---------------------------------------------------------------------------
# TestCollectTargets
# ---------------------------------------------------------------------------


class TestCollectTargets:
    def test_collects_pytest_cache(self, tmp_path):
        """collect_targets finds dotted cache dirs.

        .pytest_cache and .ruff_cache included.
        """
        hk = _load_housekeeper()
        _build_sandbox(tmp_path)
        targets = hk.collect_targets(tmp_path)
        names = [t.name for t in targets]
        assert ".pytest_cache" in names

    def test_collects_ruff_cache(self, tmp_path):
        hk = _load_housekeeper()
        _build_sandbox(tmp_path)
        targets = hk.collect_targets(tmp_path)
        names = [t.name for t in targets]
        assert ".ruff_cache" in names

    def test_collects_pyc_file(self, tmp_path):
        """collect_targets picks up .pyc files anywhere.

        The parent directory does not matter.
        """
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        targets = hk.collect_targets(tmp_path)
        assert paths["pyc_file"] in targets

    def test_collects_pyo_file(self, tmp_path):
        """collect_targets picks up .pyo files."""
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        targets = hk.collect_targets(tmp_path)
        assert paths["pyo_file"] in targets

    def test_does_not_collect_source_py(self, tmp_path):
        """collect_targets never collects plain .py source files."""
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        targets = hk.collect_targets(tmp_path)
        assert paths["source_py"] not in targets

    def test_empty_dir_returns_empty_list(self, tmp_path):
        hk = _load_housekeeper()
        empty = tmp_path / "empty_lib"
        empty.mkdir()
        assert hk.collect_targets(empty) == []

    def test_returns_list(self, tmp_path):
        hk = _load_housekeeper()
        result = hk.collect_targets(tmp_path)
        assert isinstance(result, list)

    def test_dotted_cache_dirs_collected_as_dirs(self, tmp_path):
        """Dotted DIRS_TO_DELETE entries collect as directories.

        Their children are not listed separately.
        """
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        targets = hk.collect_targets(tmp_path)
        # .pytest_cache dir should be in targets (not just its children)
        assert paths["pytest_cache"] in targets


# ---------------------------------------------------------------------------
# TestMainDryRun
# ---------------------------------------------------------------------------


class TestMainDryRun:
    def _run_main(self, hk, argv: list[str], sandbox: Path) -> None:
        """Patch LIB_ROOT + sys.argv and call main()."""
        hk.LIB_ROOT = sandbox
        original_argv = sys.argv[:]
        sys.argv = ["housekeeper.py"] + argv
        try:
            hk.main()
        finally:
            sys.argv = original_argv

    def test_dry_run_does_not_delete_targets(self, tmp_path, capsys):
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        self._run_main(hk, [], tmp_path)
        assert paths["pycache_dir"].exists()
        assert paths["pyc_file"].exists()

    def test_dry_run_prints_items(self, tmp_path, capsys):
        hk = _load_housekeeper()
        _build_sandbox(tmp_path)
        self._run_main(hk, [], tmp_path)
        out = capsys.readouterr().out
        assert "Total items" in out or "__pycache__" in out or ".pyc" in out

    def test_apply_deletes_pyc_file(self, tmp_path, capsys):
        """--apply removes .pyc compilation artifacts."""
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        self._run_main(hk, ["--apply"], tmp_path)
        assert not paths["pyc_file"].exists()

    def test_apply_deletes_pytest_cache(self, tmp_path, capsys):
        """--apply removes .pytest_cache directories."""
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        self._run_main(hk, ["--apply"], tmp_path)
        assert not paths["pytest_cache"].exists()

    def test_apply_deletes_ruff_cache(self, tmp_path, capsys):
        """--apply removes .ruff_cache directories."""
        hk = _load_housekeeper()
        paths = _build_sandbox(tmp_path)
        self._run_main(hk, ["--apply"], tmp_path)
        assert not paths["ruff_cache"].exists()

    def test_apply_prints_done(self, tmp_path, capsys):
        hk = _load_housekeeper()
        _build_sandbox(tmp_path)
        self._run_main(hk, ["--apply"], tmp_path)
        out = capsys.readouterr().out
        assert "DONE" in out or "removed" in out.lower()

    def test_clean_lib_prints_clean(self, tmp_path, capsys):
        hk = _load_housekeeper()
        # No cache dirs at all
        (tmp_path / "src").mkdir()
        self._run_main(hk, [], tmp_path)
        out = capsys.readouterr().out
        assert "clean" in out.lower()


# ---------------------------------------------------------------------------
# TestMainQualityBranch
# ---------------------------------------------------------------------------


class TestMainQualityBranch:
    def _run_main_no_quality(self, hk, sandbox: Path) -> str:
        """Run main() with --quality when quality module is unavailable."""
        hk.LIB_ROOT = sandbox
        hk._QUALITY_CHECK_AVAILABLE = False
        original_argv = sys.argv[:]
        sys.argv = ["housekeeper.py", "--quality"]
        try:
            hk.main()
            # capsys isn't available here but that's fine — we just confirm it
            # runs
            return "ok"
        finally:
            sys.argv = original_argv

    def test_quality_unavailable_does_not_raise(self, tmp_path, capsys):
        hk = _load_housekeeper()
        hk.LIB_ROOT = tmp_path
        hk._QUALITY_CHECK_AVAILABLE = False
        original_argv = sys.argv[:]
        sys.argv = ["housekeeper.py", "--quality"]
        try:
            hk.main()
        finally:
            sys.argv = original_argv
        # If we got here without exception — pass
        out = capsys.readouterr().out
        assert "--quality requires" in out

    def test_quality_flag_prints_requires_message(self, tmp_path, capsys):
        hk = _load_housekeeper()
        hk.LIB_ROOT = tmp_path
        hk._QUALITY_CHECK_AVAILABLE = False
        original_argv = sys.argv[:]
        sys.argv = ["housekeeper.py", "--quality"]
        try:
            hk.main()
        finally:
            sys.argv = original_argv
        out = capsys.readouterr().out
        assert "quality_check.py" in out

    def test_quality_available_calls_run_qc(self, tmp_path, capsys):
        hk = _load_housekeeper()
        hk.LIB_ROOT = tmp_path

        call_log = []

        def fake_run_qc(root):
            call_log.append(root)
            return {"issues": []}

        def fake_print_qr(result, name):
            pass

        hk._QUALITY_CHECK_AVAILABLE = True
        hk._run_qc = fake_run_qc
        hk._print_qr = fake_print_qr

        original_argv = sys.argv[:]
        sys.argv = ["housekeeper.py", "--quality"]
        try:
            hk.main()
        finally:
            sys.argv = original_argv

        assert len(call_log) == 1

    def test_quality_available_passes_lib_root(self, tmp_path, capsys):
        hk = _load_housekeeper()
        hk.LIB_ROOT = tmp_path

        received = {}

        def fake_run_qc(root):
            received["root"] = root
            return {}

        def fake_print_qr(result, name):
            pass

        hk._QUALITY_CHECK_AVAILABLE = True
        hk._run_qc = fake_run_qc
        hk._print_qr = fake_print_qr

        original_argv = sys.argv[:]
        sys.argv = ["housekeeper.py", "--quality"]
        try:
            hk.main()
        finally:
            sys.argv = original_argv

        assert received["root"] == tmp_path

# ---------------------------------------------------------------------------
# Standard layout audits (structure, depth, tests layout, faithful mirror)
# ---------------------------------------------------------------------------

_DOC = '"""Docstring only."""\n'

_STANDARD_FILES = {
    "src/epy_reports/__init__.py": _DOC,
    "src/epy_reports/py.typed": "",
    "src/epy_reports/report.py": "VALUE = 1\n",
    "src/epy_reports/_config/__init__.py": _DOC,
    "src/epy_reports/_config/_layouts/__init__.py": _DOC,
    "src/epy_reports/_config/_layouts/alpha.epyson": (
        '{"layout_id": "alpha", "files": ["pic.png"]}'
    ),
    "src/epy_reports/_config/_layouts/pic.png": "",
    "src/epy_reports/_core/__init__.py": _DOC,
    "src/epy_reports/_core/_utils/__init__.py": _DOC,
    "src/epy_reports/_core/_utils/_calc.py": "VALUE = 1\n",
    "src/epy_reports/_design/__init__.py": _DOC,
    "src/epy_reports/_design/_widgets/__init__.py": _DOC,
    "src/epy_reports/_design/_widgets/app.py": "VALUE = 1\n",
    "src/epy_reports/epy_suite_connect/__init__.py": _DOC,
    "tests/__init__.py": _DOC,
    "tests/test_init.py": "",
    "tests/test_report.py": "",
    "tests/_core/_utils/test_calc.py": "",
    "tests/_design/_widgets/test_app.py": "",
}


def _standard_tree(base: Path) -> Path:
    """Write a compliant library tree."""
    for rel, text in _STANDARD_FILES.items():
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return base


def _with(base: Path, files: dict[str, str | None]) -> Path:
    """Write the standard tree then apply ``files`` (``None`` deletes)."""
    _standard_tree(base)
    for rel, text in files.items():
        target = base / rel
        if text is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return base


class TestStandardLayout:
    def test_compliant_tree_has_no_violation_in_any_audit(self, tmp_path):
        hk = _load_housekeeper()
        _standard_tree(tmp_path)
        assert hk.audit_structure(tmp_path) == []
        assert hk.audit_tests_layout(tmp_path) == []
        assert hk.audit_depth(tmp_path / "src" / "epy_reports", "src") == []
        assert hk.audit_depth(tmp_path / "tests", "tests") == []
        assert hk.audit_faithful_mirror(tmp_path) == []

    def test_structure_requires_the_package_directory(self, tmp_path):
        hk = _load_housekeeper()
        (tmp_path / "src").mkdir()
        assert "cannot audit structure" in hk.audit_structure(tmp_path)[0]

    @pytest.mark.parametrize(
        ("files", "expected"),
        [
            ({"src/epy_reports/extra/__init__.py": _DOC},
             "extra/ is not one of the four standard folders"),
            ({"src/epy_reports/loose.py": "A = 1\n"},
             "loose file at the package root"),
            ({"src/epy_reports/py.typed": None},
             "package root lacks py.typed"),
            ({"src/epy_reports/report.py": None},
             "package root lacks report.py"),
            ({"src/epy_reports/__main__.py": "A = 1\n"},
             "__main__.py is forbidden"),
            ({"src/epy_reports/_config/loose.epyson": '{"loose_id": "loose"}'},
             "must sit in a themed level-2 folder"),
            ({"src/epy_reports/_config/_layouts/code.py": "A = 1\n"},
             "code does not belong in _config"),
            ({"src/epy_reports/_config/_layouts/__init__.py":
              "def f():\n    return 1\n"}, "code does not belong in _config"),
            ({"src/epy_reports/_config/_layouts/stray.png": ""},
             "asset not declared by an .epyson"),
            ({"src/epy_reports/_config/_layouts/other.epyson":
              '{"layout_id": "mismatch"}'}, "stem is not a declared '*_id'"),
        ],
    )
    def test_structure_violations(self, tmp_path, files, expected):
        hk = _load_housekeeper()
        _with(tmp_path, files)
        found = hk.audit_structure(tmp_path)
        assert any(expected in v for v in found), found

    def test_structure_reports_a_missing_standard_folder(self, tmp_path):
        hk = _load_housekeeper()
        _standard_tree(tmp_path)
        shutil.rmtree(tmp_path / "src" / "epy_reports" / "_design")
        found = hk.audit_structure(tmp_path)
        assert any("missing required top-level subdir" in v for v in found)

    @pytest.mark.parametrize("label", ["src", "tests"])
    def test_depth_flags_mixed_and_too_deep_levels(self, tmp_path, label):
        hk = _load_housekeeper()
        root = tmp_path / "root"
        (root / "_core" / "_utils" / "_deeper").mkdir(parents=True)
        (root / "_core" / "loose.py").write_text("A = 1\n", encoding="utf-8")
        found = hk.audit_depth(root, label)
        assert any("mixes loose files and subfolders" in v for v in found)
        assert any("deeper than level 2" in v for v in found)

    def test_depth_of_a_missing_root_is_clean(self, tmp_path):
        hk = _load_housekeeper()
        assert hk.audit_depth(tmp_path / "absent", "src") == []

    def test_tests_layout_flags_a_non_mirror_folder_and_orphan_root_test(
        self, tmp_path
    ):
        hk = _load_housekeeper()
        _with(
            tmp_path,
            {"tests/extras/test_x.py": "", "tests/test_ghost.py": ""},
        )
        found = hk.audit_tests_layout(tmp_path)
        assert any("tests/extras/" in v for v in found)
        assert any(
            "tests/test_ghost.py mirrors no root module" in v for v in found
        )

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("test_init.py", True),
            ("test_report.py", True),
            ("test_ghost.py", False),
            ("helper.py", False),
        ],
    )
    def test_pkg_root_test_ok(self, tmp_path, name, expected):
        hk = _load_housekeeper()
        _standard_tree(tmp_path)
        assert hk.pkg_root_test_ok(name, tmp_path) is expected

    def test_tests_layout_without_a_tests_folder_is_clean(self, tmp_path):
        hk = _load_housekeeper()
        assert hk.audit_tests_layout(tmp_path) == []

    @pytest.mark.parametrize(
        ("files", "expected"),
        [
            ({"tests/_core/_utils/test_calc.py": None},
             "lacks tests/_core/_utils/test_calc.py"),
            ({"tests/_core/_utils/test_calc_extra.py": ""},
             "test_calc_extra.py mirrors no module"),
            ({"src/epy_reports/_core/_utils/__init__.py":
              "def f():\n    return 1\n"},
             "lacks tests/_core/_utils/test_utils.py"),
        ],
    )
    def test_faithful_mirror_violations(self, tmp_path, files, expected):
        hk = _load_housekeeper()
        _with(tmp_path, files)
        found = hk.audit_faithful_mirror(tmp_path)
        assert any(expected in v for v in found), found

    def test_faithful_mirror_exempts_declared_non_module_tests_and_packaging(
        self, tmp_path
    ):
        hk = _load_housekeeper()
        _with(
            tmp_path,
            {
                "tests/test_housekeeper.py": "",
                "src/epy_reports/epy_suite_connect/_installers/tool.py": (
                    "A = 1\n"
                ),
            },
        )
        assert hk.audit_faithful_mirror(tmp_path) == []

    @pytest.mark.parametrize(
        ("report", "ok_text"),
        [
            ("report_structure", "Structure: OK"),
            ("report_tests_layout", "Tests layout: OK"),
            ("report_faithful_mirror", "Faithful mirror: OK"),
        ],
    )
    def test_reports_print_ok_or_the_violations(self, capsys, report, ok_text):
        hk = _load_housekeeper()
        getattr(hk, report)([])
        assert ok_text in capsys.readouterr().out
        getattr(hk, report)(["something is wrong"])
        out = capsys.readouterr().out
        assert "VIOLATIONS" in out
        assert "something is wrong" in out

    def test_strict_main_exits_nonzero_on_a_layout_violation(
        self, tmp_path, monkeypatch
    ):
        hk = _load_housekeeper()
        _with(tmp_path, {"src/epy_reports/loose.py": "A = 1\n"})
        hk.LIB_ROOT = tmp_path
        monkeypatch.setattr(sys, "argv", ["housekeeper.py", "--strict"])
        with pytest.raises(SystemExit) as excinfo:
            hk.main()
        assert excinfo.value.code == 1

    def test_main_reports_depth_violations(
        self, tmp_path, monkeypatch, capsys
    ):
        hk = _load_housekeeper()
        deeper = "src/epy_reports/_core/_utils/_deeper/__init__.py"
        _with(tmp_path, {deeper: _DOC})
        hk.LIB_ROOT = tmp_path
        monkeypatch.setattr(sys, "argv", ["housekeeper.py"])
        hk.main()
        assert "DEPTH VIOLATIONS" in capsys.readouterr().out
