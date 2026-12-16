"""Cross-reference picker used by the editor's ``Insert @ref`` action."""

from __future__ import annotations

from epy_export.epy_suite_connect import Label, kind_description
from epy_export.epy_suite_connect import bibtex as bib
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from epy_reports._core import _i18n as i18n

CITE_DESCRIPTION = "Citation"


def kind_plural(kind: str, language: str) -> str:
    """Return the plural name of a label ``kind`` in ``language``.

    The door names a kind in the singular; Spanish forms the plural by
    the ending (vowel: ``-s``; ``-ón``: ``-ones``; else ``-es``), English
    takes ``-s``.
    """
    name = kind_description(kind, language)
    if language == "en" or name[-1] in "aeiou":
        return name + "s"
    if name.endswith("ón"):
        return name[:-2] + "ones"
    return name + "es"


class CrossRefDialog(QDialog):
    """List Quarto labels and return the one selected by the user."""

    def __init__(
        self,
        labels: list[Label],
        parent: QWidget | None = None,
        bib_lookup: dict[str, bib.BibEntry] | None = None,
    ) -> None:
        """Show ``labels`` in a filterable list.

        ``bib_lookup`` maps citation keys to :class:`bib.BibEntry` so the
        dialog can show the author / year / title next to ``@key``.
        """
        super().__init__(parent)
        self.setWindowTitle("Insert cross-reference")
        self.resize(520, 420)
        self._all_labels = labels
        self._bib_lookup = bib_lookup or {}

        layout = QVBoxLayout(self)

        info = QLabel(
            "Pick a label to insert as <code>@label</code>. "
            "Type to filter.",
            self,
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(info)

        self.filter_edit = QLineEdit(self)
        self.filter_edit.setPlaceholderText(
            "Filter: fig, tbl, eq, sec, or any substring"
        )
        self.filter_edit.textChanged.connect(self._refilter)
        layout.addWidget(self.filter_edit)

        self.list_widget = QListWidget(self)
        self.list_widget.itemActivated.connect(
            lambda _item: self.accept()
        )
        layout.addWidget(self.list_widget, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate(labels)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        self.filter_edit.setFocus()
        i18n.translate_widget(self)

    def _populate(self, labels: list[Label]) -> None:
        """Refill the list widget with the current filtered labels."""
        self.list_widget.clear()
        for label in labels:
            if label.kind == "cite":
                kind = i18n.tr(CITE_DESCRIPTION)
                entry = self._bib_lookup.get(label.name)
                detail = entry.short_label() if entry else "@" + label.name
            else:
                kind = kind_description(label.kind, i18n.current_language())
                detail = "@" + label.name
            item = QListWidgetItem(
                i18n.tr("[{kind}]  {detail}").format(
                    kind=kind, detail=detail
                )
            )
            item.setData(Qt.ItemDataRole.UserRole, label)
            self.list_widget.addItem(item)

    def _refilter(self, text: str) -> None:
        """Update the visible list to match the current filter text."""
        query = text.strip().lower()
        if not query:
            visible = self._all_labels
        else:
            visible = [
                label
                for label in self._all_labels
                if query in label.name.lower() or query == label.kind
            ]
        self._populate(visible)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def selected_label(self) -> Label | None:
        """Return the currently highlighted ``Label``, or ``None``."""
        item = self.list_widget.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)
