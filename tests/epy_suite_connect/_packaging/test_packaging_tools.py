# ruff: noqa: E501, N802 - mirrors Qt's camelCase slots and keeps the explainer lines readable
"""Tests for ``packaging_tools``."""

from __future__ import annotations

import shutil
import sys
import time
import types
from pathlib import Path
from typing import Any, cast

import pytest
from docx import Document
from docx.shared import RGBColor
from PIL import Image
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from epy_reports._core import _i18n as i18n
from epy_reports._core._export._themes_base import Theme
from epy_reports._design._ui import app as app_mod
from packaging_tools import capture_screenshots as cs
from packaging_tools import make_icon as mi
from packaging_tools import make_reference_docx as mr


def _make_source_png(path: Path, size: tuple[int, int] = (704, 524)) -> None:
    img = Image.new("RGBA", size, (10, 20, 30, 255))
    img.save(path)


# ---------------------------------------------------------------------------
# _letterbox
# ---------------------------------------------------------------------------


def test_letterbox_produces_a_square_canvas_of_the_requested_size():
    src = Image.new("RGBA", (704, 524), (255, 0, 0, 255))
    out = mi._letterbox(src, 256)
    assert out.size == (256, 256)
    assert out.mode == "RGBA"


def test_letterbox_preserves_aspect_ratio_centered():
    """A wide source is centered vertically inside the square canvas."""
    src = Image.new("RGBA", (704, 524), (255, 0, 0, 255))
    out = mi._letterbox(src, 100)
    # 704x524 scaled to fit 100x100 -> width=100, height=round(524*100/704).
    expected_h = round(524 * 100 / 704)
    y_margin = (100 - expected_h) // 2
    # Pixel just above the thumbnail (in the letterbox margin) is transparent.
    if y_margin > 0:
        pixel = out.getpixel((50, 0))
        assert isinstance(pixel, tuple)
        assert pixel[3] == 0  # alpha channel


def test_letterbox_handles_a_non_rgba_source():
    """An RGB (no alpha) source is still letterboxed onto a transparent RGBA
    canvas without raising."""
    src = Image.new("RGB", (200, 100), (0, 128, 255))
    out = mi._letterbox(src, 64)
    assert out.size == (64, 64)


# ---------------------------------------------------------------------------
# _write_ico / _verify_ico
# ---------------------------------------------------------------------------


def test_write_ico_then_verify_reports_all_sizes(tmp_path: Path):
    frames = [
        mi._letterbox(Image.new("RGBA", (704, 524), (1, 2, 3, 255)), s)
        for s in mi.SIZES
    ]
    ico_path = tmp_path / "out.ico"
    mi._write_ico(frames, ico_path)
    assert ico_path.is_file()
    assert mi._verify_ico(ico_path) == len(mi.SIZES)


def test_write_ico_256_entry_encodes_zero_dimension(tmp_path: Path):
    """A 256px frame is encoded as width=0/height=0 per the ICO spec.

    ICONDIRENTRY only has one byte per dimension, so 256 (which does not
    fit) is conventionally encoded as 0 -- readers interpret 0 as 256.
    """
    import struct

    frames = [
        mi._letterbox(Image.new("RGBA", (704, 524), (1, 2, 3, 255)), s)
        for s in mi.SIZES
    ]
    ico_path = tmp_path / "sizes.ico"
    mi._write_ico(frames, ico_path)

    raw = ico_path.read_bytes()
    # One 16-byte ICONDIRENTRY per frame, starting right after the 6-byte
    # ICONDIR header, in the same order as mi.SIZES == [16, 32, 48, 256].
    entries_offset = 6
    widths = []
    for i in range(len(mi.SIZES)):
        entry = raw[entries_offset + i * 16: entries_offset + (i + 1) * 16]
        w, h = struct.unpack("<BB", entry[:2])
        widths.append((w, h))
    assert widths[:3] == [(16, 16), (32, 32), (48, 48)]
    assert widths[3] == (0, 0)  # the 256px frame


# ---------------------------------------------------------------------------
# generate()
# ---------------------------------------------------------------------------


def test_generate_writes_a_valid_multi_size_ico(tmp_path, monkeypatch):
    src_png = tmp_path / "epy_reports.png"
    _make_source_png(src_png)
    out_dir = tmp_path / "assets_build"
    monkeypatch.setattr(mi, "SRC_PNG", src_png)
    monkeypatch.setattr(mi, "OUT_DIR", out_dir)

    mi.generate()

    ico_path = out_dir / "epy_reports.ico"
    assert ico_path.is_file()
    assert mi._verify_ico(ico_path) == 4


def test_generate_raises_systemexit_when_source_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(mi, "SRC_PNG", tmp_path / "does-not-exist.png")
    monkeypatch.setattr(mi, "OUT_DIR", tmp_path / "assets_build")
    with pytest.raises(SystemExit, match="Source image not found"):
        mi.generate()


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def test_first_font_extracts_first_family():
    assert mr._first_font('"Calibri", Arial, sans-serif', "X") == "Calibri"


def test_first_font_empty_uses_default():
    assert mr._first_font("", "Georgia") == "Georgia"


def test_pt_parses_a_pt_suffixed_size():
    assert mr._pt("14pt", 11.0) == 14.0


def test_pt_parses_a_bare_number():
    assert mr._pt("14", 11.0) == 14.0


def test_pt_invalid_uses_default():
    assert mr._pt("not-a-size", 11.0) == 11.0


def test_pt_empty_uses_default():
    assert mr._pt("", 11.0) == 11.0


def test_bold_keyword_values():
    assert mr._bold("bold")
    assert mr._bold("bolder")


def test_bold_numeric_weight_threshold():
    assert mr._bold("600")
    assert mr._bold("700")
    assert not mr._bold("400")


def test_bold_invalid_weight_is_false():
    assert not mr._bold("not-a-weight")


def test_rgb_parses_hex_color():
    assert mr._rgb("#FF0010") == RGBColor.from_string("FF0010")


def test_rgb_wrong_length_uses_default():
    assert mr._rgb("#ABC", "112233") == RGBColor.from_string("112233")


def test_rgb_non_hex_characters_use_default():
    """Six characters that are not valid hex digits fall back to default.

    Exercises the ``except ValueError`` branch in ``_rgb``: the length
    check alone (``len(text) != 6``) lets a 6-character non-hex string
    (e.g. from a malformed theme file) through to ``RGBColor.from_string``,
    which is what actually raises.
    """
    assert mr._rgb("#GGGGGG", "445566") == RGBColor.from_string("445566")


def test_rgb_empty_uses_black_default():
    assert mr._rgb("") == RGBColor.from_string("000000")


# ---------------------------------------------------------------------------
# build_reference
# ---------------------------------------------------------------------------


def _theme(css_vars: dict[str, str]) -> Theme:
    return Theme(id="t", display_name="T", qt_palette={}, css_vars=css_vars)


def test_build_reference_writes_a_real_docx(tmp_path: Path):
    theme = _theme({
        "font-family-text": "Calibri, sans-serif",
        "font-family-headings": "Georgia, serif",
        "fg": "#111111", "heading-color": "#003366",
        "h1-size": "28pt", "h1-weight": "700",
    })
    target = tmp_path / "corporate.docx"
    mr.build_reference(theme, target)
    assert target.is_file()
    assert target.stat().st_size > 1_000

    doc = Document(str(target))
    assert cast(Any, doc.styles["Normal"]).font.name == "Calibri"
    assert cast(Any, doc.styles["Heading 1"]).font.name == "Georgia"
    assert cast(Any, doc.styles["Heading 1"]).font.bold is True


def test_build_reference_applies_page_geometry(tmp_path: Path):
    from docx.shared import Inches

    target = tmp_path / "geom.docx"
    mr.build_reference(_theme({}), target)
    doc = Document(str(target))
    section = doc.sections[0]
    assert section.page_width == Inches(8.5)
    assert section.page_height == Inches(11)
    assert section.top_margin == Inches(1)


def test_build_reference_defaults_when_css_vars_are_empty(tmp_path: Path):
    """An empty theme (no css_vars) still produces a valid, styled docx."""
    target = tmp_path / "bare.docx"
    mr.build_reference(_theme({}), target)
    doc = Document(str(target))
    assert cast(Any, doc.styles["Normal"]).font.name == "Calibri"


def test_build_reference_heading_color_falls_back_to_fg(tmp_path: Path):
    """No heading-color: headings use the body text colour."""
    target = tmp_path / "fallback.docx"
    mr.build_reference(_theme({"fg": "#204060"}), target)
    doc = Document(str(target))
    heading = cast(Any, doc.styles["Heading 1"])
    assert heading.font.color.rgb == RGBColor.from_string("204060")


# --- Missing built-in styles: defensive KeyError branches --------------


class _HidingStyles:
    """Wraps a real Styles collection, hiding a chosen set of names.

    Simulates a Document template (a different Word/Pandoc default) that
    lacks one of the "nice to have" styles build_reference re-skins --
    proving the try/except KeyError guards actually degrade gracefully
    instead of crashing, since python-docx's OWN default template always
    ships every style this module touches.
    """

    def __init__(self, real_styles, hidden: set[str]) -> None:
        self._real = real_styles
        self._hidden = hidden

    def __getitem__(self, name: str):
        if name in self._hidden:
            raise KeyError(name)
        return self._real[name]


class _HidingDocument:
    """A python-docx Document with some styles hidden from lookup."""

    def __init__(self, hidden: set[str]) -> None:
        self._real = Document()
        self.sections = self._real.sections
        self.styles = _HidingStyles(self._real.styles, hidden)

    def save(self, path) -> None:
        self._real.save(path)


@pytest.mark.parametrize(
    "hidden",
    [
        {"Body Text", "No Spacing"},
        {"Title", "Subtitle"},
        {"Caption"},
        {"Quote", "Intense Quote"},
    ],
)
def test_build_reference_skips_missing_optional_styles(
    tmp_path, monkeypatch, hidden
):
    """A template missing an optional style is skipped, not fatal."""
    monkeypatch.setattr(mr, "Document", lambda: _HidingDocument(hidden))
    target = tmp_path / "missing_styles.docx"
    mr.build_reference(_theme({}), target)  # must not raise
    assert target.is_file()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def test_main_writes_one_docx_per_bundled_theme(tmp_path, monkeypatch):
    from epy_reports._core._export import _themes as themes

    monkeypatch.setattr(mr, "OUT_DIR", tmp_path)
    # main() logs each path via target.relative_to(ROOT); ROOT must be an
    # ancestor of the redirected OUT_DIR for that call to succeed.
    monkeypatch.setattr(mr, "ROOT", tmp_path)
    exit_code = mr.main()
    assert exit_code == 0
    for theme_id in themes.THEMES:
        assert (tmp_path / f"{theme_id}.docx").is_file()


_app: QApplication | None = None


@pytest.fixture(scope="module")
def qapp():
    """Provide a module-scoped QApplication instance."""
    global _app
    if _app is None:
        _instance = QApplication.instance()
        _app = (
            _instance
            if isinstance(_instance, QApplication)
            else QApplication([])
        )
    return _app


class _ScratchSettings:
    """In-memory QSettings stand-in (mirrors tests/test_app.py's)."""

    _store: dict[str, object] = {}

    def __init__(self, *_args, **_kwargs):
        self._store = _ScratchSettings._store

    def value(self, key, default=None, _type=None):
        return self._store.get(key, default)

    def setValue(self, key, value):  # noqa: N802 - Qt API name
        self._store[key] = value

    def sync(self):
        return True


def _release_previews(win) -> None:
    """Remove every tab's preview directory while the web engine is alive.

    A window deleted with its tabs open leaves the directory to a finalizer
    that may run while the engine still holds ``preview.html``; releasing
    it here, through the tab's own cleanup, leaves nothing behind.
    """
    for index in range(win.tabs.count()):
        tab = win.tabs.widget(index)
        if hasattr(tab, "cleanup_preview_tmp"):
            tab.cleanup_preview_tmp()


@pytest.fixture
def window(qapp, monkeypatch):
    """Build a fresh, scratch-settings MarkdownWindow and tear it down."""
    monkeypatch.setattr(app_mod, "QSettings", _ScratchSettings)
    win = app_mod.MarkdownWindow()
    try:
        yield win
    finally:
        i18n.set_language("en")
        _release_previews(win)
        win.deleteLater()
        qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qapp.processEvents()


# ---------------------------------------------------------------------------
# Module-level content
# ---------------------------------------------------------------------------


def test_out_dir_points_at_the_bundled_screenshots_folder():
    """OUT resolves under _config/_media (import-time check)."""
    assert cs.OUT.parts[-2:] == ("_config", "_media")


def test_demo_doc_is_a_representative_document():
    """DEMO_DOC exercises the stats block and a mermaid diagram fence."""
    assert "concrete f'c" in cs.DEMO_DOC
    assert "```mermaid" in cs.DEMO_DOC


# ---------------------------------------------------------------------------
# pump
# ---------------------------------------------------------------------------


def test_pump_blocks_for_roughly_the_requested_duration(qapp):
    """pump() spins the event loop for at least the requested time."""
    start = time.monotonic()
    cs.pump(qapp, 40)
    assert time.monotonic() - start >= 0.03


# ---------------------------------------------------------------------------
# grab
# ---------------------------------------------------------------------------


def test_grab_writes_a_pixmap_under_out_dir(
    window, qapp, tmp_path, monkeypatch
):
    """grab() creates OUT (if needed) and saves a non-empty PNG there."""
    monkeypatch.setattr(cs, "OUT", tmp_path / "shots")
    window.resize(300, 200)
    cs.grab(qapp, window, "sample.png")
    out_file = tmp_path / "shots" / "sample.png"
    assert out_file.is_file()
    assert out_file.stat().st_size > 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def test_main_renders_english_and_spanish_screenshots(
    qapp, tmp_path, monkeypatch
):
    """main() produces both screenshots and returns 0.

    ``pump`` is stubbed to a single processEvents() call so the test does
    not actually wait out the real 4s/400ms settling delays the script
    uses when run by hand. The MarkdownWindow ``main()`` builds internally
    is tracked and safely torn down afterwards (deleteLater + flush) --
    left for the session-end teardown to reap, its live WebEngine preview
    child crashed the process with an access violation (confirmed by
    running this test without the explicit teardown below).
    """
    monkeypatch.setattr(app_mod, "QSettings", _ScratchSettings)
    monkeypatch.setattr(cs, "OUT", tmp_path / "shots")
    monkeypatch.setattr(cs, "pump", lambda app, ms: app.processEvents())
    created: list = []
    real_ctor = cs.MarkdownWindow

    def _tracking_ctor(*args, **kwargs):
        win = real_ctor(*args, **kwargs)
        created.append(win)
        return win

    monkeypatch.setattr(cs, "MarkdownWindow", _tracking_ctor)
    try:
        exit_code = cs.main()
        assert exit_code == 0
        assert (tmp_path / "shots" / "editor.png").is_file()
        assert (tmp_path / "shots" / "editor_es.png").is_file()
        assert (tmp_path / "shots" / "dlg_theme.png").is_file()
        assert (tmp_path / "shots" / "dlg_theme_es.png").is_file()
    finally:
        i18n.set_language("en")
        qapp.processEvents()  # let the scheduled app.quit() singleShot fire
        for win in created:
            _release_previews(win)
            win.deleteLater()
        qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qapp.processEvents()


def _run_as_main(module, fake_file: Path) -> None:
    """Execute ``module``'s real source as ``__main__`` with a fake path."""
    real = Path(module.__file__)
    code = compile(real.read_text(encoding="utf-8"), str(real), "exec")
    exec(code, {"__name__": "__main__", "__file__": str(fake_file)})


def _fake_packaging_file(tmp_path: Path, *tail: str) -> Path:
    target = tmp_path.joinpath(*tail)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


# ── make_icon: Pillow import guard ───────────────────────────────────────


def test_make_icon_raises_a_clear_systemexit_without_pillow(monkeypatch):
    from packaging_tools import make_icon as mi

    monkeypatch.setitem(sys.modules, "PIL", None)  # `from PIL import Image` -> ImportError
    real = Path(mi.__file__)
    code = compile(real.read_text(encoding="utf-8"), str(real), "exec")
    with pytest.raises(SystemExit, match="Pillow is required"):
        exec(code, {"__name__": "mi_under_test", "__file__": str(real)})


# ── make_icon: __main__ trailer ──────────────────────────────────────────


def _stage_fake_icon_source(module, tmp_path: Path) -> Path:
    fake_root = tmp_path / "packaging_tools"
    fake_assets = fake_root / "assets_build"
    fake_assets.mkdir(parents=True)
    shutil.copyfile(Path(module.SRC_PNG), fake_assets / Path(module.SRC_PNG).name)
    return fake_root


def test_make_icon_trailer_generates_icons_under_the_fake_root(tmp_path, capsys):
    from packaging_tools import make_icon as mi

    fake_root = _stage_fake_icon_source(mi, tmp_path)

    _run_as_main(mi, fake_root / "make_icon.py")

    out = capsys.readouterr().out
    assert "Generating epy_reports icons" in out
    assert "Done." in out
    assert (fake_root / "assets_build" / "epy_reports.ico").is_file()


def test_make_icon_trailer_does_not_touch_the_bundled_icon(tmp_path):
    from packaging_tools import make_icon as mi

    real_ico = Path(mi.OUT_DIR) / "epy_reports.ico"
    assert real_ico.exists(), f"no bundled icon at {real_ico}"
    before = real_ico.stat().st_mtime_ns

    fake_root = _stage_fake_icon_source(mi, tmp_path)
    _run_as_main(mi, fake_root / "make_icon.py")

    assert real_ico.stat().st_mtime_ns == before, "it wrote over the bundled icon"


# ── make_reference_docx: __main__ trailer ────────────────────────────────


def test_make_reference_docx_trailer_writes_under_the_fake_root(tmp_path):
    from packaging_tools import make_reference_docx as mr

    def _stamps() -> dict[str, int]:
        if not Path(mr.OUT_DIR).is_dir():
            return {}
        return {p.name: p.stat().st_mtime_ns for p in Path(mr.OUT_DIR).glob("*.docx")}

    before = _stamps()

    fake_file = _fake_packaging_file(
        tmp_path, "packaging_tools", "make_reference_docx.py"
    )
    with pytest.raises(SystemExit) as excinfo:
        _run_as_main(mr, fake_file)  # the trailer is `raise SystemExit(main())`
    assert excinfo.value.code == 0

    written = list(tmp_path.rglob("*.docx"))
    assert written, "the trailer ran but wrote no reference document"
    assert _stamps() == before, "it overwrote the bundled reference documents"


# ── app.py: __main__ trailer ─────────────────────────────────────────────


def test_app_trailer_exits_through_main(monkeypatch, tmp_path, capsys):
    from epy_reports._design._ui import app as app_mod

    monkeypatch.setattr(sys, "argv", ["epy_reports", "--help"])
    real = Path(app_mod.__file__)
    code = compile(real.read_text(encoding="utf-8"), str(real), "exec")
    with pytest.raises(SystemExit):
        exec(code, {"__name__": "__main__", "__file__": str(tmp_path / "app.py")})
    capsys.readouterr()  # drain argparse's --help output


# ── capture_screenshots: __main__ trailer + the fresh-QApplication branch ─


class _FakePixmap:
    def save(self, path) -> None:
        Path(path).write_bytes(b"\x89PNG\r\n\x1a\n")

    def width(self) -> int:
        return 10

    def height(self) -> int:
        return 10


class _FakeWindow:
    def resize(self, *args) -> None:
        pass

    def setAttribute(self, *args) -> None:
        pass

    def _current_tab(self):
        return None

    def show(self) -> None:
        pass

    def grab(self) -> _FakePixmap:
        return _FakePixmap()


class _FakeThemeEditor:
    """Stands in for the shared theme editor: records how it was built."""

    built: list[dict] = []

    def __init__(self, parent, **options) -> None:
        self.built.append(options)

    def setModal(self, flag) -> None:
        pass

    def setAttribute(self, *args) -> None:
        pass

    def show(self) -> None:
        pass

    def grab(self) -> _FakePixmap:
        return _FakePixmap()

    def close(self) -> None:
        pass

    def deleteLater(self) -> None:
        pass


class _StopError(Exception):
    """Raised by a stub to end ``main`` once the theme is chosen."""


@pytest.mark.parametrize("given", [None, "chosen-identity"])
def test_capture_screenshots_takes_the_identity_from_the_argument_or_the_first_published(
    monkeypatch, qapp, given
):
    from epy_reports._core._export import _themes as themes
    from packaging_tools import capture_screenshots as cs

    asked: list[str] = []

    def _get(theme_id):
        asked.append(theme_id)
        return object()

    def _stop(app, theme):
        raise _StopError

    monkeypatch.setattr(themes, "get", _get)
    monkeypatch.setattr(themes, "apply_palette", _stop)
    with pytest.raises(_StopError):
        cs.main(given)
    assert asked == [themes.first_id() if given is None else given]


def test_capture_screenshots_trailer_bootstraps_a_fresh_qapplication(
    monkeypatch, tmp_path, capsys
):
    from epy_reports._core._export import _themes as themes
    from epy_reports._core._utils import _design
    from epy_reports._design._ui import app as app_mod
    from packaging_tools import capture_screenshots as cs

    calls: dict = {}

    class _FakeApp:
        def setStyleSheet(self, qss) -> None:
            calls["qss"] = qss

        def processEvents(self, *args):
            return True

        def quit(self) -> None:
            calls["quit"] = True

    fake_app = _FakeApp()

    class _FakeQApplication:
        @staticmethod
        def instance():
            return None  # -> main() takes the fresh-QApplication branch

        def __new__(cls, argv):
            calls["argv"] = argv
            return fake_app

    # The re-executed module imports these names, so patch at their SOURCES.
    monkeypatch.setattr(QtWidgets, "QApplication", _FakeQApplication)
    monkeypatch.setattr(app_mod, "MarkdownWindow", _FakeWindow)
    monkeypatch.setattr(themes, "apply_palette", lambda app, theme: None)
    monkeypatch.setattr(themes, "qss_for", lambda theme: "")
    monkeypatch.setattr(themes, "get", lambda name: object())
    monkeypatch.setattr(_design, "document_css", lambda theme: "")
    monkeypatch.setattr(QtCore, "QTimer", types.SimpleNamespace(singleShot=lambda ms, cb: None))

    import epy_export.epy_suite_connect as door

    _FakeThemeEditor.built.clear()
    monkeypatch.setattr(door, "ThemeEditorDialog", _FakeThemeEditor)

    fake_file = _fake_packaging_file(
        tmp_path, "packaging_tools", "capture_screenshots.py"
    )

    with pytest.raises(SystemExit) as excinfo:
        _run_as_main(cs, fake_file)

    assert excinfo.value.code == 0
    assert "argv" in calls  # the fresh QApplication was constructed
    shots = tmp_path / "src" / "epy_reports" / "_config" / "_media"
    assert (shots / "editor.png").is_file()
    assert (shots / "editor_es.png").is_file()
    assert (shots / "dlg_theme.png").is_file()
    assert (shots / "dlg_theme_es.png").is_file()
    assert [o["language"] for o in _FakeThemeEditor.built] == ["en", "es"]
    capsys.readouterr()
