"""A dialog that chooses an identity or a page format from thumbnails.

The appearance of a document is seen, not read: the dialog hosts the shared
:class:`epy_export.epy_suite_connect.AppearanceGallery`, whose miniature pages
are drawn by ``epy_export`` from what ePy Docs publishes. This module adds
only the window around it and re-emits every selection change as
:attr:`AppearanceDialog.chosen`, so the application can update the preview
while the dialog is still open.
"""

from __future__ import annotations

from epy_export.epy_suite_connect import AppearanceGallery
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from epy_reports._core import _translations as i18n
from epy_reports.epy_suite_connect._adapters import docs_bridge

#: Axis -> the English window title and prompt (keys of the Spanish table).
_TEXT = {
    "identity": ("Identities", "Choose an identity:"),
    "format": ("Page formats", "Choose a page format:"),
}


class AppearanceDialog(QDialog):
    """Pick an identity or a page format from a grid of miniature pages.

    Signals:
        chosen: Emitted with the id whenever the selection changes.
    """

    chosen = Signal(str)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        axis: str,
        current_id: str | None = None,
    ) -> None:
        """Build the gallery of ``axis`` and select ``current_id`` if given.

        Args:
            parent: Optional Qt parent.
            axis: ``"identity"`` or ``"format"``.
            current_id: The id to select first; the first item otherwise.

        Raises:
            AppearanceError: On an unknown axis or an id the gallery does
                not show.
        """
        super().__init__(parent)
        gallery = AppearanceGallery(
            axis,
            language=i18n.current_language(),
            current_id=current_id,
            ids=(
                docs_bridge.applicable_page_formats()
                if axis == "format"
                else None
            ),
            parent=self,
        )
        title, prompt = _TEXT[axis]
        self.setWindowTitle(i18n.tr(title))
        self.setMinimumSize(700, 520)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(i18n.tr(prompt)))
        layout.addWidget(gallery)
        self._gallery = gallery
        gallery.chosen.connect(self.chosen)
        gallery.activated_id.connect(lambda _item_id: self.accept())

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_id(self) -> str:
        """Return the id of the highlighted thumbnail."""
        return self._gallery.current_id()
