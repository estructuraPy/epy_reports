"""Tests for ``epy_reports._design._ui._previews``."""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_layout_preview_for_every_design_block(qapp):
    from epy_reports._core._utils._design import DESIGN_BLOCKS
    from epy_reports._design._ui._previews import LAYOUT_THUMB, layout_preview

    for kind in DESIGN_BLOCKS:
        pix = layout_preview(kind)
        assert not pix.isNull(), kind
        assert pix.size() == LAYOUT_THUMB


# _draw_layout_body recognises a wider set of schematic ids than the
# report-block picker (DESIGN_BLOCKS) ever passes it -- these look like
# slide-layout ids shared with a sibling package (epy_slides). No wiring
# in this app's own UI ever reaches them with these particular strings,
# but layout_preview() is a public function taking a plain layout_id
# str, so calling it directly is a real, direct use of the API, not a
# contortion to touch a line.
_OTHER_LAYOUT_IDS = [
    "section", "two-column", "comparison", "image-caption",
    "image-fullbleed", "quote", "code", "blank", "image-left",
    "image-right", "quote-portrait", "big-stat", "unknown-id-falls-back",
]


@pytest.mark.parametrize("kind", _OTHER_LAYOUT_IDS)
def test_layout_preview_for_every_other_schematic_id(qapp, kind):
    from epy_reports._design._ui._previews import LAYOUT_THUMB, layout_preview

    pix = layout_preview(kind)
    assert not pix.isNull(), kind
    assert pix.size() == LAYOUT_THUMB


def test_design_block_dialog_lists_all_blocks(qapp):
    from epy_reports._core._utils._design import DESIGN_BLOCKS
    from epy_reports._design._ui.design_block_dialog import DesignBlockDialog

    dlg = DesignBlockDialog()
    assert dlg._list.count() == len(DESIGN_BLOCKS)
    assert dlg.selected_kind() in DESIGN_BLOCKS
