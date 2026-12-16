"""Tests for ``epy_reports._design._ui.design_block_dialog``."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_lists_every_design_block(qapp):
    from epy_reports._core._utils._design import DESIGN_BLOCKS
    from epy_reports._design._ui.design_block_dialog import DesignBlockDialog

    dlg = DesignBlockDialog()
    assert dlg._list.count() == len(DESIGN_BLOCKS)


def test_first_block_preselected(qapp):
    from epy_reports._core._utils._design import DESIGN_BLOCKS
    from epy_reports._design._ui.design_block_dialog import DesignBlockDialog

    dlg = DesignBlockDialog()
    assert dlg.selected_kind() == DESIGN_BLOCKS[0]


def test_selecting_a_row_updates_selected_kind(qapp):
    from epy_reports._core._utils._design import DESIGN_BLOCKS
    from epy_reports._design._ui.design_block_dialog import DesignBlockDialog

    dlg = DesignBlockDialog()
    dlg._list.setCurrentRow(len(DESIGN_BLOCKS) - 1)
    assert dlg.selected_kind() == DESIGN_BLOCKS[-1]


def test_double_click_accepts_the_dialog(qapp):
    from PySide6.QtWidgets import QDialog

    from epy_reports._design._ui.design_block_dialog import DesignBlockDialog

    dlg = DesignBlockDialog()
    item = dlg._list.item(0)
    dlg._list.itemDoubleClicked.emit(item)
    assert dlg.result() == QDialog.DialogCode.Accepted


def test_cancel_button_rejects_the_dialog(qapp):
    from PySide6.QtWidgets import QDialog, QDialogButtonBox

    from epy_reports._design._ui.design_block_dialog import DesignBlockDialog

    dlg = DesignBlockDialog()
    buttons = dlg.findChild(QDialogButtonBox)
    if buttons is not None:
        buttons.rejected.emit()
    assert dlg.result() == QDialog.DialogCode.Rejected


def test_every_block_has_regions_the_door_can_paint(qapp):
    from epy_export.epy_suite_connect import SCHEMATIC_ROLES

    from epy_reports._core._utils._design import DESIGN_BLOCKS
    from epy_reports._design._ui import design_block_dialog as module

    assert set(module._BLOCK_REGIONS) == set(DESIGN_BLOCKS)
    for kind, regions in module._BLOCK_REGIONS.items():
        assert regions, kind
        assert {region.role for region in regions} <= set(SCHEMATIC_ROLES)


def test_every_block_is_drawn_at_the_thumbnail_size(qapp):
    from epy_export.epy_suite_connect import schematic_preview

    from epy_reports._design._ui import design_block_dialog as module

    for kind, regions in module._BLOCK_REGIONS.items():
        pixmap = schematic_preview(regions, module.LAYOUT_THUMB)
        assert not pixmap.isNull(), kind
        assert pixmap.size() == module.LAYOUT_THUMB
