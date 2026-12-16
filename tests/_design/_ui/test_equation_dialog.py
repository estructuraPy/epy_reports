"""Tests for ``epy_reports._design._ui.equation_dialog``."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from epy_reports._design._ui.equation_dialog import EquationDialog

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


def test_build_markdown_format(qapp):
    """build_markdown returns '$$\\n<body>\\n$$ {#eq-id}'."""
    dlg = EquationDialog(default_id="2")
    dlg.body_edit.setPlainText("E = mc^2")
    dlg.id_edit.setText("2")
    md = dlg.build_markdown()
    assert md == "$$\nE = mc^2\n$$ {#eq-2}"


def test_default_id_prefilled(qapp):
    """default_id is shown in the Reference ID field."""
    dlg = EquationDialog(default_id="4")
    assert dlg.id_edit.text() == "4"


def test_reference_id_property(qapp):
    """reference_id returns the id field text."""
    dlg = EquationDialog(default_id="1")
    dlg.id_edit.setText("euler-beam")
    assert dlg.reference_id == "euler-beam"


def test_reference_id_fallback(qapp):
    """Empty id field falls back to default_id."""
    dlg = EquationDialog(default_id="9")
    dlg.id_edit.setText("")
    assert dlg.reference_id == "9"


def test_body_property(qapp):
    """body property returns stripped plain text."""
    dlg = EquationDialog(default_id="1")
    dlg.body_edit.setPlainText("  y = ax + b  ")
    assert dlg.body == "y = ax + b"


def test_default_body(qapp):
    """Default body is 'y = f(x)'."""
    dlg = EquationDialog(default_id="1")
    assert "y = f(x)" in dlg.body


def test_multiline_body(qapp):
    """Multi-line LaTeX body is preserved inside the $$ block."""
    dlg = EquationDialog(default_id="1")
    dlg.body_edit.setPlainText("\\sigma = \\frac{M \\cdot y}{I}")
    dlg.id_edit.setText("1")
    md = dlg.build_markdown()
    assert md.startswith("$$\n")
    assert md.endswith("$$ {#eq-1}")
    assert "\\sigma" in md


def test_opening_closing_delimiters(qapp):
    """Output starts with '$$' and the label line starts with '$$ '."""
    dlg = EquationDialog(default_id="1")
    dlg.id_edit.setText("1")
    md = dlg.build_markdown()
    lines = md.split("\n")
    assert lines[0] == "$$"
    assert lines[-1] == "$$ {#eq-1}"


# ---------------------------------------------------------------------------
# Palette: read from its owner (epy_docs) through the bridge
# ---------------------------------------------------------------------------


def test_equation_dialog_has_one_tab_per_owner_category(qapp):
    """The dialog exposes one tab per category the owner publishes."""
    from epy_reports._core import _i18n as i18n
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    dlg = EquationDialog()
    categories = docs_bridge.symbol_categories(i18n.current_language())
    assert categories
    assert dlg.catalog_tabs.count() == len(categories)
    tabs = dlg.catalog_tabs
    names = [tabs.tabText(i) for i in range(tabs.count())]
    assert names == [category.name for category in categories]


def test_equation_dialog_insert_appends_latex(qapp):
    """_insert puts the LaTeX source at the body_edit caret."""
    dlg = EquationDialog()
    dlg.body_edit.setPlainText("")
    dlg._insert(r"\sigma_{ij}")
    assert r"\sigma_{ij}" in dlg.body_edit.toPlainText()


def test_equation_dialog_insert_preserves_existing_body(qapp):
    """Inserting at the caret preserves text before/after the caret."""
    dlg = EquationDialog()
    dlg.body_edit.setPlainText("E = mc^2")
    cursor = dlg.body_edit.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    dlg.body_edit.setTextCursor(cursor)
    dlg._insert(r" + \hbar \omega")
    assert dlg.body_edit.toPlainText() == r"E = mc^2 + \hbar \omega"


def test_equation_dialog_build_markdown_after_insert(qapp):
    """build_markdown still emits the canonical form after insertions."""
    dlg = EquationDialog(default_id="hooke")
    dlg.body_edit.setPlainText("")
    dlg._insert(r"\sigma = E")
    dlg._insert(r" \cdot \varepsilon")
    md = dlg.build_markdown()
    assert md == "$$\n\\sigma = E \\cdot \\varepsilon\n$$ {#eq-hooke}"


def test_a_symbol_button_inserts_its_latex(qapp):
    """Clicking a palette button inserts the owner's LaTeX source."""
    from PySide6.QtWidgets import QPushButton

    dlg = EquationDialog()
    dlg.body_edit.setPlainText("")
    first = dlg.catalog_tabs.widget(0).findChildren(QPushButton)[0]
    first.click()
    assert dlg.body_edit.toPlainText() == first.toolTip().split("\n")[-1]
