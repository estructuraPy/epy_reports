from __future__ import annotations

import pytest
from epy_export import epy_suite_connect as door
from PySide6.QtWidgets import QApplication

from epy_reports._core import _translations as _i18n
from epy_reports._design._widgets.design_block_dialog import DesignBlockDialog


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_the_dialog_is_the_shared_one_bound_to_this_application():
    assert issubclass(DesignBlockDialog, door.DesignBlockDialog)
    assert DesignBlockDialog.i18n is _i18n


def test_the_dialog_offers_this_applications_blocks(qapp):
    dlg = DesignBlockDialog()
    assert dlg._list.count() == len(DesignBlockDialog.blocks)
    assert dlg.selected_kind() == DesignBlockDialog.blocks[0]
