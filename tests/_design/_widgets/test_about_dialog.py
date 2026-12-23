"""Tests for ``epy_reports._design._widgets.about_dialog``."""

from __future__ import annotations

import importlib.resources
import struct
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from epy_reports._design._widgets.about_dialog import (
    AboutDialog,
    _load_branding_pixmap,
)

# ---------------------------------------------------------------------------
# Module-scoped QApplication (required for any QWidget instantiation)
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Task 2 — branding resources resolvable via importlib.resources
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("filename", [
    "epy_reports.png",
    "estructurapy.png",
    "imagotipo_anm.png",
])
def test_branding_resource_non_empty(filename: str):
    """Each branding image resolves via importlib.resources."""
    pkg = importlib.resources.files("epy_reports._config._media")
    data = (pkg / filename).read_bytes()
    assert len(data) > 0, f"{filename} is empty"


def test_load_branding_pixmap_returns_real_image(qapp):
    """A real, bundled branding file loads into a non-null QPixmap."""
    pixmap = _load_branding_pixmap("epy_reports.png")
    assert not pixmap.isNull()
    assert pixmap.width() > 0


def test_load_branding_pixmap_refuses_a_missing_image_naming_it(qapp):
    """A missing image is named, not hidden behind a blank pixmap."""
    with pytest.raises(FileNotFoundError, match="does_not_exist.png"):
        _load_branding_pixmap("does_not_exist.png")


def test_load_branding_pixmap_refuses_bytes_that_are_not_an_image(qapp):
    """Bytes that do not decode are refused with the file named."""
    with pytest.raises(ValueError, match="media_assets.epyson"):
        _load_branding_pixmap("media_assets.epyson")


# ---------------------------------------------------------------------------
# Task 1 — ICO file has 4 size entries
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("relative", "sizes"),
    [
        ("packaging_tools/assets_build/epy_reports.ico", 4),
        ("src/epy_reports/_config/_media/epy_reports.ico", 7),
    ],
)
def test_ico_has_the_expected_sizes(relative, sizes):
    """The generated icon has four ICONDIR entries, the branding one seven."""
    ico_path = Path(__file__).resolve().parents[3] / relative
    assert ico_path.exists(), f"ICO not found: {ico_path}"
    with open(ico_path, "rb") as fh:
        _reserved, _type, count = struct.unpack("<HHH", fh.read(6))
    assert count == sizes, f"Expected {sizes} ICO sizes, got {count}"


# ---------------------------------------------------------------------------
# Task 4 — AboutDialog instantiates and contains author strings
# ---------------------------------------------------------------------------

def test_about_dialog_author_strings(qapp):
    """AboutDialog shows the author name and the project URL."""
    dlg = AboutDialog()
    all_label_text = " ".join(
        lbl.text()
        for lbl in dlg.findChildren(QLabel)
    )
    assert "Navarro-Mora" in all_label_text, (
        "Author name not found in AboutDialog labels"
    )
    assert "anmingenieria.com" in all_label_text, (
        "Project URL not found in AboutDialog labels"
    )
