"""A visual picker for the shared design blocks (cards, big stats, ...).

The same dialog ships in epy_slides, epy_reports and epy_papers (only the
imports differ) so inserting a design block feels identical in all three. Each
block is shown as a neutral schematic drawn by the export door from the regions
declared below, so the user reads the block TYPE before inserting it.
"""

from __future__ import annotations

from epy_export.epy_suite_connect import SchematicRegion, schematic_preview
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from epy_reports._core import _i18n as i18n
from epy_reports._core._utils._design import DESIGN_BLOCK_LABELS, DESIGN_BLOCKS

LAYOUT_THUMB = QSize(104, 64)
"""Size of the schematic thumbnail of one block."""

_KIND_ROLE = 0x0100  # Qt.UserRole

def _regions(
    *rows: tuple[str, float, float, float, float],
) -> tuple[SchematicRegion, ...]:
    """Build schematic regions from `(role, x, y, width, height)` rows."""
    return tuple(
        SchematicRegion(role, (x, y, w, h)) for role, x, y, w, h in rows
    )


# The regions of each block, in percent of the schematic area. The door
# paints them; no branch here names a block.
_BLOCK_REGIONS: dict[str, tuple[SchematicRegion, ...]] = {
    "lead": _regions(("text", 0, 20, 92, 60)),
    "badge": _regions(
        ("heading", 0, 0, 70, 10),
        ("panel", 0, 40, 28, 24),
        ("text", 34, 44, 50, 16),
    ),
    "card": _regions(("panel", 0, 10, 100, 85)),
    "cards": _regions(
        ("heading", 0, 0, 55, 10),
        ("panel", 0, 25, 30, 70),
        ("panel", 35, 25, 30, 70),
        ("panel", 70, 25, 30, 70),
    ),
    "stat": _regions(
        ("heading", 0, 0, 55, 10),
        ("panel", 25, 30, 50, 40),
    ),
    "stats": _regions(
        ("heading", 0, 0, 55, 10),
        ("panel", 0, 30, 30, 40),
        ("panel", 35, 30, 30, 40),
        ("panel", 70, 30, 30, 40),
    ),
    "timeline": _regions(
        ("heading", 0, 0, 50, 10),
        ("text", 10, 30, 70, 14),
        ("text", 10, 52, 70, 14),
        ("text", 10, 74, 70, 14),
    ),
    "agenda": _regions(
        ("heading", 0, 0, 50, 10),
        ("text", 0, 30, 80, 14),
        ("text", 0, 52, 80, 14),
        ("text", 0, 74, 80, 14),
    ),
    "verdict": _regions(
        ("heading", 0, 0, 50, 10),
        ("panel", 0, 25, 100, 30),
        ("text", 0, 65, 80, 14),
    ),
    "checklist": _regions(
        ("heading", 0, 0, 50, 10),
        ("text", 10, 30, 70, 14),
        ("text", 10, 52, 70, 14),
        ("text", 10, 74, 70, 14),
    ),
}

# One-line descriptions per block (English; translated at display time).
_BLOCK_DESC = {
    "lead": "A lead sentence that frames the section.",
    "badge": "A small pill label.",
    "card": "A bordered card with a title and body.",
    "cards": "A responsive grid of cards.",
    "stat": "A single big number with a caption.",
    "stats": "A row of big numbers with captions.",
    "timeline": "A vertical timeline over a list.",
    "agenda": "A numbered agenda over a list.",
}


class DesignBlockDialog(QDialog):
    """Pick a design block from a grid of schematic previews."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the design-block picker grid."""
        super().__init__(parent)
        self.setWindowTitle(i18n.tr("Design block"))
        self.setMinimumSize(560, 420)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(i18n.tr("Choose a design block:")))

        self._list = QListWidget(self)
        self._list.setViewMode(QListWidget.ViewMode.IconMode)
        self._list.setIconSize(LAYOUT_THUMB)
        self._list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list.setMovement(QListWidget.Movement.Static)
        self._list.setSpacing(12)
        self._list.setWordWrap(True)
        self._list.setUniformItemSizes(True)
        self._list.itemDoubleClicked.connect(lambda _item: self.accept())

        for kind in DESIGN_BLOCKS:
            label = DESIGN_BLOCK_LABELS.get(kind, kind.title())
            item = QListWidgetItem(label)
            thumb = schematic_preview(_BLOCK_REGIONS[kind], LAYOUT_THUMB)
            item.setIcon(QIcon(thumb))
            item.setData(_KIND_ROLE, kind)
            item.setToolTip(i18n.tr(_BLOCK_DESC.get(kind, "")))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self._list.addItem(item)
        self._list.setCurrentRow(0)
        layout.addWidget(self._list)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        i18n.translate_widget(self)

    def selected_kind(self) -> str | None:
        """Return the id of the highlighted design block, or ``None``."""
        item = self._list.currentItem()
        return item.data(_KIND_ROLE) if item is not None else None
