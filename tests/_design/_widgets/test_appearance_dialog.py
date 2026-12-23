"""Tests for ``epy_reports._design._widgets.appearance_dialog``."""

from __future__ import annotations

import pytest
from epy_export.epy_suite_connect import (
    AppearanceError,
    identity_ids,
)
from PySide6.QtWidgets import QDialog

from epy_reports._core import _translations as i18n
from epy_reports._design._widgets.appearance_dialog import AppearanceDialog
from epy_reports.epy_suite_connect._adapters.docs_bridge import (
    applicable_page_formats,
)


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_the_identity_axis_shows_every_published_identity(qapp):
    dlg = AppearanceDialog(axis="identity")
    assert dlg._gallery.ids() == identity_ids()
    assert dlg._gallery.axis == "identity"


def test_the_format_axis_shows_every_published_format(qapp):
    dlg = AppearanceDialog(axis="format")
    assert dlg._gallery.ids() == tuple(applicable_page_formats())


def test_the_windows_are_titled_per_axis(qapp):
    assert AppearanceDialog(axis="identity").windowTitle() == "Identities"
    assert AppearanceDialog(axis="format").windowTitle() == "Page formats"


def test_the_titles_follow_the_language(qapp):
    i18n.set_language("es")
    try:
        assert AppearanceDialog(axis="identity").windowTitle() == "Identidades"
        assert (
            AppearanceDialog(axis="format").windowTitle()
            == "Formatos de página"
        )
    finally:
        i18n.set_language("en")


def test_current_id_is_preselected(qapp):
    target = identity_ids()[-1]
    dlg = AppearanceDialog(axis="identity", current_id=target)
    assert dlg.selected_id() == target


def test_no_current_id_selects_the_first_thumbnail(qapp):
    dlg = AppearanceDialog(axis="format")
    assert dlg.selected_id() == applicable_page_formats()[0]


def test_an_unknown_current_id_raises_the_named_error(qapp):
    with pytest.raises(AppearanceError, match="not-a-real-theme-id"):
        AppearanceDialog(axis="identity", current_id="not-a-real-theme-id")


def test_an_unknown_axis_raises_the_named_error(qapp):
    with pytest.raises(AppearanceError, match="axis"):
        AppearanceDialog(axis="colour")


def test_every_selection_change_is_re_emitted(qapp):
    dlg = AppearanceDialog(axis="identity")
    seen: list[str] = []
    dlg.chosen.connect(seen.append)
    target = identity_ids()[2]
    dlg._gallery.set_current_id(target)
    assert seen == [target]


def test_activating_a_thumbnail_accepts_the_dialog(qapp):
    dlg = AppearanceDialog(axis="identity")
    dlg._gallery.activated_id.emit(identity_ids()[0])
    assert dlg.result() == QDialog.DialogCode.Accepted


def test_the_format_gallery_shows_only_the_formats_the_writer_builds(
    qapp, monkeypatch
):
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    only = applicable_page_formats()[:2]
    monkeypatch.setattr(docs_bridge, "applicable_page_formats", lambda: only)
    assert AppearanceDialog(axis="format")._gallery.ids() == tuple(only)
