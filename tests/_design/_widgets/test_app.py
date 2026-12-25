"""Tests for ``epy_reports._design._widgets.app``."""

from __future__ import annotations

import importlib
import importlib.resources
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from epy_export.epy_suite_connect import BackendUnavailableError, identity_ids
from epy_export.epy_suite_connect import (
    list_templates as _tpl_list_templates,
)
from epy_export.epy_suite_connect import (
    load_template as _tpl_load_template,
)
from epy_export.epy_suite_connect import (
    save_template as _tpl_save_template,
)
from PySide6.QtCore import QCoreApplication, QEvent, QUrl
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from epy_reports._core import _translations as i18n
from epy_reports._design._widgets import app as app_mod
from epy_reports._design._widgets.app import APP_NAME, MarkdownWindow
from epy_reports._design._widgets.appearance_dialog import AppearanceDialog
from epy_reports._design._widgets.tab import MarkdownTab
from epy_reports.epy_suite_connect._adapters.docs_bridge import STANDARD_FORMAT

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


_app: QApplication | None = None

_DOOR_BASE = "epy_export._core._files._templates._config_base_dir"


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
    """In-memory QSettings stand-in shared per test invocation."""

    _store: dict[str, object] = {}

    def __init__(self, *_args, **_kwargs):
        self._store = _ScratchSettings._store

    def value(self, key, default=None, _type=None):
        return self._store.get(key, default)

    def setValue(self, key, value):  # noqa: N802 - Qt API name
        self._store[key] = value

    def sync(self):
        return True


def _teardown_window(win, qapp) -> None:
    """Reset language and flush the deferred delete for a scratch window.

    Without a running event loop the window (and its WebEngine preview)
    would linger until interpreter exit and crash Qt's native teardown
    (0xC0000005).
    """
    i18n.set_language("en")
    win.deleteLater()
    from PySide6.QtCore import QEvent

    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


_DOOR_BASE = "epy_export._core._files._templates._config_base_dir"


@pytest.fixture
def window(qapp, monkeypatch):
    """Build a fresh MarkdownWindow and tear it down afterwards.

    ``app_mod.QSettings`` is patched to an in-memory stand-in so the
    preference tests never touch the real "ANM Ingeniería" registry scope.
    """
    monkeypatch.setattr(app_mod, "QSettings", _ScratchSettings)
    # The stand-in's store is class-level so one object outlives the window;
    # clearing it here keeps a preference one test wrote (autosave, say) from
    # leaking into the next test's window. Measured: a full run failed
    # test_autosave_off_default_does_not_write while it passed alone.
    _ScratchSettings._store.clear()
    win = MarkdownWindow()
    try:
        yield win
    finally:
        _teardown_window(win, qapp)


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_window_builds_with_welcome_tab(window):
    """A new window opens with exactly one welcome tab."""
    assert window.tabs.count() == 1
    assert isinstance(window._current_tab(), MarkdownTab)


def test_window_title_is_app_name_family(window):
    """The window title carries the app name."""
    assert app_mod.APP_NAME in window.windowTitle()


def test_welcome_text_is_loaded():
    """The bundled welcome document is loaded at import time."""
    assert app_mod.WELCOME_TEXT
    assert "__EPY_LOGO__" not in app_mod.WELCOME_TEXT


# ---------------------------------------------------------------------------
# Tab management
# ---------------------------------------------------------------------------


def test_new_tab_adds_a_tab(window):
    """``_new_tab`` adds and focuses an empty tab."""
    before = window.tabs.count()
    tab = window._new_tab()
    assert window.tabs.count() == before + 1
    assert window._current_tab() is tab
    assert tab.text().startswith("---\nlang: en\nbrand: \n")
    assert "Fill in before exporting: brand, project_code, short_title" in (
        window.statusBar().currentMessage()
    )


def test_new_tab_carries_the_declared_document_identity(window):
    """A declared field fills the front matter and is not reported missing."""
    for name, value in (
        ("brand", "ACME"),
        ("project_code", "PRJ-1"),
        ("short_title", "Memo"),
    ):
        window._settings.setValue(f"document/{name}", value)
    window.statusBar().clearMessage()
    tab = window._new_tab()
    assert tab.text() == (
        "---\nlang: en\nbrand: ACME\nproject_code: PRJ-1\n"
        "short_title: Memo\n---\n\n"
    )
    assert window.statusBar().currentMessage() == ""


def test_document_identity_dialog_keeps_the_answers(window, monkeypatch):
    """The File-menu action stores each answer; a cancel stores nothing."""
    answers = iter([("ACME", True), ("PRJ-1", True), ("ignored", False)])
    monkeypatch.setattr(
        app_mod.QInputDialog, "getText", lambda *a, **k: next(answers)
    )
    window._declare_document_identity()
    assert window._declared_fields() == {
        "brand": "ACME",
        "project_code": "PRJ-1",
        "short_title": "",
    }


def test_open_path_rejects_missing_file(window, tmp_path):
    """Opening a non-existent path warns and does not add a tab."""
    before = window.tabs.count()
    with patch.object(QMessageBox, "warning") as warn:
        window.open_path(tmp_path / "missing.md")
    warn.assert_called_once()
    assert window.tabs.count() == before


def test_open_path_loads_file_into_tab(window, tmp_path):
    """A real file is loaded and its path recorded on the tab."""
    doc = tmp_path / "doc.md"
    doc.write_text("# Hello\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    assert tab is not None
    assert tab.path is not None
    assert tab.path.resolve() == doc.resolve()


def test_open_path_focuses_already_open_tab(window, tmp_path):
    """Re-opening the same path focuses the existing tab, no duplicate."""
    doc = tmp_path / "dup.md"
    doc.write_text("# Dup\n", encoding="utf-8")
    window.open_path(doc)
    count_after_first = window.tabs.count()
    window._new_tab()
    window.open_path(doc)
    assert window.tabs.count() == count_after_first + 1  # only the new_tab
    assert window._current_tab().path.resolve() == doc.resolve()


def test_close_tab_reopens_welcome_when_last(window):
    """Closing the only tab repopulates a welcome tab."""
    while window.tabs.count() > 1:
        window.tabs.removeTab(0)
    window._close_tab_at(0)
    assert window.tabs.count() == 1


# ---------------------------------------------------------------------------
# File save / reload (dialogs patched)
# ---------------------------------------------------------------------------


def test_save_current_as_writes_file(window, tmp_path):
    """``_save_current_as`` writes the buffer to the chosen path."""
    tab = window._current_tab()
    tab.editor.setPlainText("# Saved content\n")
    target = tmp_path / "out.md"
    with patch.object(
        app_mod.QFileDialog,
        "getSaveFileName",
        return_value=(str(target), ""),
    ):
        assert window._save_current_as() is True
    assert target.read_text(encoding="utf-8").startswith("# Saved content")


def test_save_current_as_appends_md_suffix(window, tmp_path):
    """A path without a suffix gets ``.md`` appended."""
    tab = window._current_tab()
    tab.editor.setPlainText("body\n")
    target = tmp_path / "nosuffix"
    with patch.object(
        app_mod.QFileDialog,
        "getSaveFileName",
        return_value=(str(target), ""),
    ):
        window._save_current_as()
    assert (tmp_path / "nosuffix.md").exists()


def test_save_current_as_cancel_returns_false(window):
    """Cancelling the Save As dialog returns False."""
    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
    ):
        assert window._save_current_as() is False


def test_save_current_falls_back_to_save_as(window, tmp_path):
    """An untitled tab routes Save through Save As."""
    tab = window._current_tab()
    tab.set_initial_text("# Untitled body\n", path=None)
    target = tmp_path / "viasave.md"
    with patch.object(
        app_mod.QFileDialog,
        "getSaveFileName",
        return_value=(str(target), ""),
    ):
        assert window._save_current() is True
    assert target.exists()


def test_reload_current_discards_changes(window, tmp_path):
    """Reload restores on-disk content after a confirmed discard."""
    doc = tmp_path / "reload.md"
    doc.write_text("original\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    tab.editor.setPlainText("dirty edit")
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Yes,
    ):
        window._reload_current()
    assert tab.text().strip() == "original"


# ---------------------------------------------------------------------------
# Front-matter writing commands
# ---------------------------------------------------------------------------


def test_set_page_size_writes_front_matter(window):
    """``_set_page_size`` injects ``page-size`` into the buffer."""
    tab = window._new_tab()
    tab.editor.setPlainText("# Title\n")
    window._set_page_size("a4")
    assert "page-size: a4" in tab.editor.toPlainText()


def test_set_csl_style_writes_front_matter(window):
    """``_set_csl_style`` injects the ``csl`` field."""
    tab = window._new_tab()
    tab.editor.setPlainText("# Title\n")
    window._set_csl_style("apa")
    assert "csl: apa" in tab.editor.toPlainText()


def test_set_csl_style_refuses_a_short_name(window):
    """A short alias is refused by name, never translated."""
    tab = window._new_tab()
    tab.editor.setPlainText("# Title\n")
    with pytest.raises(ValueError, match="chicago"):
        window._set_csl_style("chicago")


def test_csl_menu_offers_declared_ids_only(window):
    from epy_export.epy_suite_connect import citation_style_names

    assert tuple(window.csl_actions) == citation_style_names()


def test_current_csl_key_reads_a_declared_id(window):
    from epy_export.epy_suite_connect import CitationStyleError

    tab = window._new_tab()
    tab.editor.setPlainText("---\ncsl: chicago-author-date\n---\n\nB\n")
    assert window._current_csl_key_from_tab(tab) == "chicago-author-date"
    tab.editor.setPlainText("---\ncsl: chicago\n---\n\nB\n")
    with pytest.raises(CitationStyleError, match="'chicago'"):
        window._current_csl_key_from_tab(tab)


def test_current_csl_key_of_a_csl_file_checks_no_item(window, tmp_path):
    house = tmp_path / "house.csl"
    house.write_text("<style/>", encoding="utf-8")
    tab = window._new_tab()
    tab.editor.setPlainText(f"---\ncsl: {house}\n---\n\nB\n")
    assert window._current_csl_key_from_tab(tab) is None


def test_the_style_submenu_names_an_undeclared_value_in_the_status_bar(window):
    tab = window._new_tab()
    tab.editor.setPlainText("---\ncsl: chicago\n---\n\nB\n")
    window._populate_references_menu()
    assert "'chicago'" in window.statusBar().currentMessage()
    assert not any(act.isChecked() for act in window.csl_actions.values())


def test_current_page_size_reads_front_matter(window):
    """The current page size reflects the document front matter."""
    tab = window._new_tab()
    tab.editor.setPlainText("---\npage-size: legal\n---\n\nBody\n")
    assert window._current_page_size_from_tab() == "legal"


def test_current_csl_key_defaults_to_ieee(window):
    """A document without a csl field reports the IEEE default."""
    from epy_export.epy_suite_connect import citation_style

    tab = window._new_tab()
    tab.editor.setPlainText("# No csl here\n")
    assert window._current_csl_key_from_tab(tab) == citation_style(None, None)


def test_insert_cross_ref_name_inserts_at_caret(window):
    """Selecting a reference inserts ``@name`` into the editor."""
    tab = window._new_tab()
    tab.editor.setPlainText("")
    window._insert_cross_ref_name("fig-foo")
    assert "@fig-foo" in tab.editor.toPlainText()


# ---------------------------------------------------------------------------
# References menu population
# ---------------------------------------------------------------------------


def test_references_menu_lists_labels(window):
    """Buffer labels are grouped into the References menu."""
    tab = window._new_tab()
    tab.editor.setPlainText(
        "## Section {#sec-intro}\n\n![cap](x.png){#fig-one}\n"
    )
    window._populate_references_menu()
    titles = [
        m.title()
        for m in window.references_menu.findChildren(
            type(window.references_menu)
        )
    ]
    # At least the Figures and Sections submenus exist.
    assert any("Fig" in t or "Sec" in t for t in titles)


def test_references_menu_placeholder_when_no_labels(window):
    """An empty buffer shows the no-labels placeholder (disabled)."""
    i18n.set_language("en")
    tab = window._new_tab()
    tab.editor.setPlainText("plain text, no labels\n")
    window._populate_references_menu()
    texts = [a.text() for a in window.references_menu.actions()]
    assert any("no labels" in t.lower() for t in texts)


# ---------------------------------------------------------------------------
# Theme switching
# ---------------------------------------------------------------------------


def test_apply_theme_switches_current(window):
    """Applying a theme updates the active theme reference."""
    from epy_reports._core._exporters import _themes as themes

    target = next(iter(themes.THEMES))
    window._apply_theme(target, persist=False)
    assert window._current_theme.id == target


def test_sync_page_size_menu_checks_radio(window):
    """The page-size submenu syncs the radio to the document."""
    tab = window._new_tab()
    tab.editor.setPlainText("---\npage-size: a4\n---\n\nBody\n")
    window._sync_page_size_menu()
    assert window.page_size_actions["a4"].isChecked()


# ---------------------------------------------------------------------------
# Language switching
# ---------------------------------------------------------------------------


def test_set_language_switches_and_retranslates(window):
    """Switching to Spanish relabels a known action."""
    window._set_language("es")
    assert i18n.current_language() == "es"
    assert window.act_new.text() == "Nuevo"
    window._set_language("en")
    assert window.act_new.text() == "New"


def test_sync_language_menu_checks_active(window):
    """The language radio reflects the active language."""
    window._set_language("en")
    window._sync_language_menu()
    assert window.lang_actions["en"].isChecked()


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def test_save_and_apply_template(window, tmp_path, monkeypatch):
    """A saved template round-trips through apply (theme + front matter)."""

    base = tmp_path / "templates"
    monkeypatch.setattr(_DOOR_BASE, lambda app: base)

    tab = window._new_tab()
    tab.editor.setPlainText("---\ncsl: apa\nfooter: ACME\n---\n\nBody\n")
    with patch(
        "PySide6.QtWidgets.QInputDialog.getText",
        return_value=("House Style", True),
    ):
        window._save_template()
    assert "House Style" in _tpl_list_templates(APP_NAME, base_dir=base)

    # Apply onto a fresh, bare buffer.
    fresh = window._new_tab()
    fresh.editor.setPlainText("# Fresh\n")
    window._apply_template("House Style")
    assert "csl: apa" in fresh.editor.toPlainText()
    assert "footer: ACME" in fresh.editor.toPlainText()


def test_delete_template_confirmed(window, tmp_path, monkeypatch):
    """A confirmed delete removes the template file."""

    base = tmp_path / "templates"
    monkeypatch.setattr(_DOOR_BASE, lambda app: base)
    _tpl_save_template(APP_NAME, "Temp", {"theme": "corporate"}, base_dir=base)

    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Yes,
    ):
        window._delete_template("Temp")
    assert _tpl_list_templates(APP_NAME, base_dir=base) == []


# ---------------------------------------------------------------------------
# Document properties + bibliography (dialogs patched)
# ---------------------------------------------------------------------------


def test_edit_document_properties_writes_updates(window):
    """Accepting the properties dialog writes the front matter."""
    tab = window._new_tab()
    tab.editor.setPlainText("# Doc\n")

    class _FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def updates(self):
            return [("title", "My Title", False), ("page-size", "a4", False)]

    with patch(
        "epy_reports._design._widgets.document_properties_dialog"
        ".DocumentPropertiesDialog",
        _FakeDialog,
    ):
        window._edit_document_properties()
    text = tab.editor.toPlainText()
    assert "title: My Title" in text
    assert "page-size: a4" in text


def test_link_bibliography_writes_field(window, tmp_path):
    """Linking a .bib writes the bibliography front-matter field."""
    bib_file = tmp_path / "refs.bib"
    bib_file.write_text("@article{a,\n title={A}\n}\n", encoding="utf-8")
    tab = window._new_tab()
    tab.editor.setPlainText("# Doc\n")
    with patch.object(
        app_mod.QFileDialog,
        "getOpenFileName",
        return_value=(str(bib_file), ""),
    ):
        window._link_bibliography()
    assert tab.bib_path() is not None
    assert tab.bib_path().resolve() == bib_file.resolve()


def test_localize_asset_copies_into_figures(window, tmp_path):
    """A picked image is copied into the document's figures/ folder."""
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\n")
    rel = MarkdownWindow._localize_asset(tab, str(logo))
    assert rel == "figures/logo.png"
    assert (tmp_path / "figures" / "logo.png").exists()


def test_localize_asset_passthrough_for_relative(window):
    """A relative value is returned unchanged."""
    tab = window._new_tab()
    assert MarkdownWindow._localize_asset(tab, "figures/x.png") == (
        "figures/x.png"
    )


# ---------------------------------------------------------------------------
# Export helpers
# ---------------------------------------------------------------------------


def test_resolve_reference_doc_returns_path_or_none(window):
    """The DOCX reference template resolves for a bundled theme."""
    result = window._resolve_reference_doc("corporate")
    assert result is None or isinstance(result, Path)


def test_export_html_writes_file(window, tmp_path):
    """``_export_html`` renders the buffer to a standalone HTML file."""
    tab = window._new_tab()
    tab.editor.setPlainText("# HTML export\n\nBody.\n")
    target = tmp_path / "out.html"
    with patch.object(
        app_mod.QFileDialog,
        "getSaveFileName",
        return_value=(str(target), ""),
    ):
        window._export_html()
    html = target.read_text(encoding="utf-8")
    assert "HTML export" in html


def test_export_html_failure_is_reported_not_swallowed(window, tmp_path):
    """A render failure pops a modal and reports it in the status bar."""
    tab = window._new_tab()
    tab.editor.setPlainText("# HTML export\n")
    target = tmp_path / "out.html"
    # What breaks: a failed export looks exactly like a successful one.
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(
            app_mod,
            "render_markdown",
            side_effect=RuntimeError("boom"),
        ),
        patch.object(
            app_mod.QMessageBox,
            "critical",
        ) as crit,
    ):
        window._export_html()

    assert crit.call_count == 1
    title = crit.call_args.args[1]
    assert "failed" in title.lower()
    assert "Export failed" in window.statusBar().currentMessage()
    assert not target.exists()
    assert window._exports_in_flight == 0


def test_export_docx_failure_reaches_the_status_bar(window, tmp_path):
    """A DOCX failure shows up on the status bar after the modal."""
    tab = window._new_tab()
    tab.editor.setPlainText("# DOCX export\n")
    target = tmp_path / "out.docx"
    # What breaks: a failed export looks exactly like a successful one.
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(
            app_mod,
            "export_docx",
            side_effect=OSError("read-only"),
        ),
        patch.object(
            app_mod.QMessageBox,
            "critical",
        ) as crit,
    ):
        window._export_docx()

    assert crit.call_count == 1
    assert "Export failed" in window.statusBar().currentMessage()
    assert window._exports_in_flight == 0


def test_export_html_success_says_nothing_about_failure(window, tmp_path):
    """A successful HTML export stays away from failure language."""
    tab = window._new_tab()
    tab.editor.setPlainText("# HTML export\n\nBody.\n")
    target = tmp_path / "ok.html"
    # What breaks: the success path would show a failure notice.
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(
            app_mod.QMessageBox,
            "critical",
        ) as crit,
    ):
        window._export_html()

    assert target.exists()
    status = window.statusBar().currentMessage()
    assert "failed" not in status.lower()
    crit.assert_not_called()


def test_export_html_cancel_writes_nothing(window, tmp_path):
    """Cancelling the HTML dialog produces no file."""
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
    ):
        window._export_html()
    assert not list(tmp_path.glob("*.html"))


def test_export_docx_invokes_export(window, tmp_path):
    """``_export_docx`` calls export_docx with the chosen target."""
    tab = window._new_tab()
    tab.editor.setPlainText("# DOCX\n")
    target = tmp_path / "out.docx"
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(app_mod, "export_docx") as exp,
    ):
        window._export_docx()
    exp.assert_called_once()
    assert exp.call_args.args[1] == target


def test_on_pdf_done_success_and_failure(window):
    """The PDF-done callback handles both outcomes without raising."""
    window._on_pdf_done(Path("ok.pdf"), True)
    with patch.object(QMessageBox, "warning") as warn:
        window._on_pdf_done(Path("bad.pdf"), False)
    warn.assert_called_once()


# ---------------------------------------------------------------------------
# Autosave
# ---------------------------------------------------------------------------


def test_autosave_off_default_does_not_write(window, tmp_path):
    """Autosave is off by default; firing the slot leaves disk unchanged."""
    doc = tmp_path / "autosave_off.md"
    doc.write_text("original\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    assert tab is not None
    tab.editor.setPlainText("# edited\n")
    assert tab.dirty

    assert not window.act_autosave.isChecked()
    window._autosave_current()

    assert doc.read_text(encoding="utf-8") == "original\n"
    assert tab.dirty


def test_autosave_skips_a_clean_tab_even_when_enabled(window, tmp_path):
    """A tab with no unsaved changes is left alone -- autosave has
    nothing to write, and must not touch the file's mtime/content."""
    doc = tmp_path / "clean.md"
    doc.write_text("already saved\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    assert tab is not None
    assert tab.dirty is False
    window.act_autosave.setChecked(True)

    window._autosave_current()  # must return early, not touch the file

    assert doc.read_text(encoding="utf-8") == "already saved\n"


def test_autosave_writes_dirty_tab_with_path(window, tmp_path):
    """With autosave on, a dirty saved tab is written and marked clean."""
    doc = tmp_path / "autosave_on.md"
    doc.write_text("# before\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    assert tab is not None
    tab.editor.setPlainText("# after\n")
    window.act_autosave.setChecked(True)

    window._autosave_current()

    assert doc.read_text(encoding="utf-8") == "# after\n"
    assert tab.dirty is False


def test_autosave_untitled_never_opens_dialog(window):
    """Untitled dirty buffers autosave silently without a Save As dialog."""
    tab = window._new_tab()
    tab.editor.setPlainText("# unsaved\n")
    window.act_autosave.setChecked(True)

    def _fail_dialog(*args, **kwargs):
        raise AssertionError("a dialog opened")

    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", side_effect=_fail_dialog
    ):
        window._autosave_current()

    assert tab.dirty is True


def test_autosave_skips_when_export_in_flight(window, tmp_path):
    """Autosave yields while an export is in flight."""
    doc = tmp_path / "inflight.md"
    doc.write_text("original\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    assert tab is not None
    tab.editor.setPlainText("# edited\n")
    window.act_autosave.setChecked(True)
    window._exports_in_flight = 1

    try:
        window._autosave_current()
    finally:
        window._exports_in_flight = 0

    assert doc.read_text(encoding="utf-8") == "original\n"
    assert tab.dirty is True


def test_exports_in_flight_decrements_after_docs_error(window):
    """A failed epy_docs export releases the autosave counter."""
    window._exports_in_flight = 1
    with patch.object(QMessageBox, "critical"):
        window._on_docs_done_err("boom")
    assert window._exports_in_flight == 0


def test_autosave_preference_persists(window, qapp):
    """The Autosave checkable preference is restored from settings."""
    window.act_autosave.setChecked(True)

    second = None
    try:
        second = MarkdownWindow()
        assert second.act_autosave.isChecked() is True
    finally:
        if second is not None:
            second.deleteLater()
            from PySide6.QtCore import QEvent

            qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            qapp.processEvents()


# ---------------------------------------------------------------------------
# _load_manual_text: Spanish screenshot resolution + broken placeholder
# ---------------------------------------------------------------------------


def test_load_manual_text_spanish_uses_localized_screenshots():
    """The Spanish manual swaps in *_es.png screenshots where they exist."""
    text = app_mod._load_manual_text("welcome_es.md")
    assert "__EPY_LOGO__" not in text
    assert "__SHOT_EDITOR__" not in text
    assert "file://" in text


def test_load_manual_text_broken_placeholder_becomes_empty(monkeypatch):
    """A resource that cannot be turned into a URI degrades to an empty
    string instead of crashing the manual load."""

    def _raise(self):
        raise ValueError("cannot resolve")

    monkeypatch.setattr(Path, "as_uri", _raise)
    text = app_mod._load_manual_text("welcome.md")
    assert "__EPY_LOGO__" not in text
    assert "file://" not in text


# ---------------------------------------------------------------------------
# Actions requiring no current tab (window starts with the welcome tab, so
# every one of these closes it first to reach the "no tab" guard).
# ---------------------------------------------------------------------------


def _close_every_tab(window) -> None:
    """Drop every open tab WITHOUT the confirm-close / welcome-reopen
    logic, so _current_tab() genuinely returns None."""
    while window.tabs.count() > 0:
        window.tabs.removeTab(0)


def test_on_active_tab_noop_without_a_tab(window):
    _close_every_tab(window)
    window._on_active_tab("set_heading_level", 1)  # must not raise


def test_insert_cross_ref_name_noop_without_a_tab(window):
    _close_every_tab(window)
    window._insert_cross_ref_name("fig-x")  # must not raise


def test_apply_paged_noop_without_a_tab(window):
    _close_every_tab(window)
    window._apply_paged(True)  # must not raise (empty loop)


def test_current_page_size_defaults_without_a_tab(window):
    from epy_reports._core._exporters._renderer import DEFAULT_PAGE_SIZE

    _close_every_tab(window)
    assert window._current_page_size_from_tab() == DEFAULT_PAGE_SIZE


def test_set_page_size_noop_without_a_tab(window):
    _close_every_tab(window)
    window._set_page_size("a4")  # must not raise


def test_set_page_size_no_change_shows_status(window):
    """Re-applying the same page size is a no-op that still reports it."""
    tab = window._new_tab()
    tab.editor.setPlainText("---\npage-size: a4\n---\n\nBody\n")
    window._set_page_size("a4")
    assert "no change" in window.statusBar().currentMessage().lower()


def test_current_csl_key_defaults_without_a_tab(window):
    from epy_export.epy_suite_connect import citation_style

    assert window._current_csl_key_from_tab(None) == citation_style(None, None)


def test_set_csl_style_noop_without_a_tab(window):
    _close_every_tab(window)
    window._set_csl_style("apa")  # must not raise


def test_set_csl_style_no_change_shows_status(window):
    tab = window._new_tab()
    tab.editor.setPlainText("---\ncsl: apa\n---\n\nBody\n")
    window._set_csl_style("apa")
    assert "no change" in window.statusBar().currentMessage().lower()


def test_edit_document_properties_noop_without_a_tab(window):
    _close_every_tab(window)
    window._edit_document_properties()  # must not raise


def test_link_bibliography_noop_without_a_tab(window):
    _close_every_tab(window)
    window._link_bibliography()  # must not raise


def test_link_bibliography_cancelled_leaves_buffer(window):
    tab = window._new_tab()
    tab.editor.setPlainText("# Doc\n")
    with patch.object(
        app_mod.QFileDialog, "getOpenFileName", return_value=("", "")
    ):
        window._link_bibliography()
    assert tab.editor.toPlainText() == "# Doc\n"


def test_export_docx_noop_without_a_tab(window):
    _close_every_tab(window)
    window._export_docx()  # must not raise
    assert window._exports_in_flight == 0


def test_export_docx_cancel_writes_nothing(window, tmp_path):
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
    ):
        window._export_docx()
    assert not list(tmp_path.glob("*.docx"))
    assert window._exports_in_flight == 0


def test_export_docx_appends_suffix_when_missing(window, tmp_path):
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    target = tmp_path / "nosuffix"
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(app_mod, "export_docx") as exp,
    ):
        window._export_docx()
    assert exp.call_args.args[1] == tmp_path / "nosuffix.docx"


def test_export_html_noop_without_a_tab(window):
    _close_every_tab(window)
    window._export_html()  # must not raise
    assert window._exports_in_flight == 0


def test_export_pdf_noop_without_a_tab(window):
    _close_every_tab(window)
    window._export_pdf()  # must not raise
    assert window._exports_in_flight == 0


def test_export_pdf_cancel_starts_nothing(window):
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
    ):
        window._export_pdf()
    assert window._exports_in_flight == 0


def test_export_pdf_appends_suffix_when_missing(window, tmp_path):
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    target = tmp_path / "nosuffix"
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(MarkdownTab, "export_pdf") as exp,
    ):
        window._export_pdf()
    assert exp.call_args.args[0] == tmp_path / "nosuffix.pdf"
    # export "started" (on_done was never invoked by the mock).
    assert window._exports_in_flight == 1


def test_export_pdf_bad_attachment_warns_and_stops(window, tmp_path):
    """A cover/annex path that resolve_pdf_attachments rejects is shown
    to the user verbatim instead of the generic failure message."""
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    target = tmp_path / "out.pdf"
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(
            MarkdownTab,
            "export_pdf",
            side_effect=FileNotFoundError("ghost.pdf"),
        ),
        patch.object(app_mod.QMessageBox, "warning") as warn,
    ):
        window._export_pdf()
    warn.assert_called_once()
    assert window._exports_in_flight == 0


def test_reload_current_noop_without_a_path(window):
    window._new_tab()
    window._reload_current()  # untitled tab: must not raise


def test_reload_current_declined_keeps_dirty_buffer(window, tmp_path):
    doc = tmp_path / "reload.md"
    doc.write_text("original\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    tab.editor.setPlainText("dirty edit")
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.No,
    ):
        window._reload_current()
    assert tab.text() == "dirty edit"


def test_save_current_writes_directly_when_path_is_set(window, tmp_path):
    """A tab that already has a path saves without opening Save As."""
    doc = tmp_path / "existing.md"
    doc.write_text("old\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    tab.editor.setPlainText("new content\n")

    def _fail_dialog(*args, **kwargs):
        raise AssertionError("Save As should not open")

    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", side_effect=_fail_dialog
    ):
        assert window._save_current() is True
    assert doc.read_text(encoding="utf-8") == "new content\n"
    assert "Saved" in window.statusBar().currentMessage()


def test_save_current_as_noop_without_a_tab(window):
    _close_every_tab(window)
    assert window._save_current_as() is False


def test_new_bib_entry_noop_without_a_tab(window):
    _close_every_tab(window)
    window._new_bib_entry()  # must not raise


def test_new_bib_entry_links_a_fresh_bib_when_none_set(window, tmp_path):
    """No linked .bib yet: the save-target dialog runs, and its choice
    becomes the new bibliography: link."""
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    bib_target = tmp_path / "new.bib"

    class _FakeBibDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected  # stop right after linking

    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(bib_target), ""),
        ),
        patch(
            "epy_reports._design._widgets.bib_dialog.BibEntryDialog",
            _FakeBibDialog,
        ),
    ):
        window._new_bib_entry()
    assert tab.bib_path() is not None
    assert tab.bib_path().resolve() == bib_target.resolve()


def test_new_bib_entry_cancelled_target_picker_is_a_noop(window, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    with patch.object(
        app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
    ):
        window._new_bib_entry()
    assert tab.bib_path() is None


def test_new_bib_entry_dialog_cancelled_appends_nothing(window, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    bib_file = tmp_path / "refs.bib"
    bib_file.write_text("@misc{a, title={A}}\n", encoding="utf-8")
    tab.link_bibliography(bib_file)

    class _FakeBibDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    with patch(
        "epy_reports._design._widgets.bib_dialog.BibEntryDialog",
        _FakeBibDialog,
    ):
        window._new_bib_entry()
    assert bib_file.read_text(encoding="utf-8") == "@misc{a, title={A}}\n"


def test_resolve_reference_doc_refuses_when_epy_docs_is_unreachable(
    window, monkeypatch
):
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    def _absent(module: str, *, why: str) -> object:
        raise BackendUnavailableError(f"{why} needs {module}")

    monkeypatch.setattr(docs_bridge, "load_backend", _absent)
    with pytest.raises(BackendUnavailableError):
        window._resolve_reference_doc("corporate")


def test_export_docx_reports_an_unreachable_epy_docs(
    window, tmp_path, monkeypatch
):
    from epy_reports.epy_suite_connect._adapters import docs_bridge

    def _absent(module: str, *, why: str) -> object:
        raise BackendUnavailableError(f"{why} needs {module}")

    monkeypatch.setattr(docs_bridge, "load_backend", _absent)
    tab = window._new_tab()
    tab.editor.setPlainText("# Doc\n")
    target = tmp_path / "out.docx"
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(app_mod.QMessageBox, "critical") as critical,
    ):
        window._export_docx()
    critical.assert_called_once()
    assert not target.exists()


# ---------------------------------------------------------------------------
# Themes: gallery / design-block picker / editor / delete
# ---------------------------------------------------------------------------


def _exec_choosing(item_id, result):
    """A stand-in for ``QDialog.exec`` that picks a thumbnail first."""

    def fake_exec(self):
        self._gallery.set_current_id(item_id)
        return result

    return fake_exec


def test_identity_gallery_applies_the_chosen_identity_and_persists_it(window):
    from epy_export.epy_suite_connect import identity_ids

    target = next(i for i in identity_ids() if i != window._current_theme.id)
    with patch.object(
        AppearanceDialog,
        "exec",
        _exec_choosing(target, QDialog.DialogCode.Accepted),
    ):
        window._open_appearance_gallery("identity")
    assert window._current_theme.id == target
    assert _ScratchSettings._store["theme"] == target


def test_identity_gallery_previews_on_chosen_and_cancel_restores(window):
    from epy_export.epy_suite_connect import identity_ids

    before = window._current_theme.id
    target = next(i for i in identity_ids() if i != before)
    during: list[str] = []

    def fake_exec(self):
        self._gallery.set_current_id(target)
        during.append(window._current_theme.id)
        return QDialog.DialogCode.Rejected

    with patch.object(AppearanceDialog, "exec", fake_exec):
        window._open_appearance_gallery("identity")
    assert during == [target]
    assert window._current_theme.id == before
    assert "theme" not in _ScratchSettings._store


def test_identity_gallery_opens_on_the_first_thumbnail_for_a_custom_theme(
    window, monkeypatch
):
    """A custom theme has no thumbnail; the gallery still opens."""
    from epy_reports._core._exporters import _themes as themes

    monkeypatch.setattr(
        themes, "user_theme_ids", lambda: {window._current_theme.id}
    )
    shown: list[str] = []

    def fake_exec(self):
        shown.append(self.selected_id())
        return QDialog.DialogCode.Rejected

    with patch.object(AppearanceDialog, "exec", fake_exec):
        window._open_appearance_gallery("identity")
    assert shown == [next(iter(themes.THEMES))]


def test_format_gallery_applies_the_chosen_format_and_persists_it(window):
    with patch.object(
        AppearanceDialog,
        "exec",
        _exec_choosing("magazine", QDialog.DialogCode.Accepted),
    ):
        window._open_appearance_gallery("format")
    assert window._page_format == "magazine"
    assert _ScratchSettings._store["page_format"] == "magazine"
    assert "column-count" in window._document_theme.structure
    assert "column-count" not in window._current_theme.structure


def test_format_gallery_cancel_restores_the_page_format(window):
    during: list[str] = []

    def fake_exec(self):
        self._gallery.set_current_id("memo")
        during.append(window._page_format)
        return QDialog.DialogCode.Rejected

    with patch.object(AppearanceDialog, "exec", fake_exec):
        window._open_appearance_gallery("format")
    assert during == ["memo"]
    assert window._page_format == STANDARD_FORMAT
    assert "page_format" not in _ScratchSettings._store


def test_the_page_format_reaches_every_open_tab(window):
    tab = window._current_tab()
    seen: list[str] = []
    tab.set_theme_css = lambda css, bg: seen.append(css)
    window._apply_page_format("magazine", persist=False)
    assert seen
    assert "column-count" in seen[-1]


def test_a_custom_theme_is_used_as_it_is_and_disables_the_format_chooser(
    window, monkeypatch
):
    from epy_reports._core._exporters import _themes as themes

    monkeypatch.setattr(
        themes, "user_theme_ids", lambda: {window._current_theme.id}
    )
    window._page_format = "magazine"
    window._refresh_document_theme()
    assert window._document_theme is window._current_theme
    assert not window.act_format_gallery.isEnabled()
    monkeypatch.setattr(themes, "user_theme_ids", lambda: set())
    window._refresh_document_theme()
    assert window.act_format_gallery.isEnabled()
    assert window._document_theme is not window._current_theme


def test_the_startup_choice_prefers_the_default_then_the_last_choice():
    store = {"k_default": "b", "k": "c"}
    settings = _ScratchSettings()
    settings._store = store
    assert app_mod._startup_choice(settings, "k", ["a", "b", "c"], "a") == "b"
    store["k_default"] = "gone"
    assert app_mod._startup_choice(settings, "k", ["a", "b", "c"], "a") == "c"
    store["k"] = "gone"
    assert app_mod._startup_choice(settings, "k", ["a", "b", "c"], "a") == "a"


def test_the_window_starts_on_the_stored_choices(qapp, monkeypatch):
    monkeypatch.setattr(app_mod, "QSettings", _ScratchSettings)
    _ScratchSettings._store.clear()
    _ScratchSettings._store.update(
        {"theme_default": "minimal", "page_format_default": "memo"}
    )
    win = MarkdownWindow()
    try:
        assert win._current_theme.id == "minimal"
        assert win._page_format == "memo"
    finally:
        _teardown_window(win, qapp)


def test_apply_template_with_an_unknown_theme_warns(window):

    before = window._current_theme.id
    with (
        patch(
            "epy_reports._design._widgets.app.load_template",
            return_value={"theme": "ghost-theme"},
        ),
        patch.object(app_mod.QMessageBox, "warning") as warn,
    ):
        window._apply_template("ghost")
    warn.assert_called_once()
    assert "ghost-theme" in warn.call_args.args[2]
    assert window._current_theme.id == before


def _composed_format():
    """Return a published page format that is not the standard page."""
    from epy_export.epy_suite_connect import format_ids

    return next(f for f in format_ids() if f != STANDARD_FORMAT)


def test_a_template_stores_and_restores_the_page_format(
    window, tmp_path, monkeypatch
):
    """Saving stores the page format; applying puts it back."""

    base = tmp_path / "templates"
    monkeypatch.setattr(_DOOR_BASE, lambda app: base)
    chosen = _composed_format()
    window._apply_page_format(chosen, persist=False)
    with patch(
        "PySide6.QtWidgets.QInputDialog.getText",
        return_value=("Laid out", True),
    ):
        window._save_template()
    assert (
        _tpl_load_template(APP_NAME, "Laid out", base_dir=base)["page_format"]
        == chosen
    )

    window._apply_page_format(STANDARD_FORMAT, persist=False)
    window._apply_template("Laid out")
    assert window._page_format == chosen
    assert window._settings.value("page_format") == chosen


def test_apply_template_with_an_unknown_page_format_warns(window):
    """An id the catalogue lacks is reported and the format stays."""

    before = window._page_format
    with (
        patch(
            "epy_reports._design._widgets.app.load_template",
            return_value={"page_format": "ghost-fmt"},
        ),
        patch.object(app_mod.QMessageBox, "warning") as warn,
    ):
        window._apply_template("ghost")
    warn.assert_called_once()
    assert "ghost-fmt" in warn.call_args.args[2]
    assert window._page_format == before


def test_apply_template_without_a_page_format_keeps_the_current_one(window):
    """A template from before the page format existed leaves it alone."""

    chosen = _composed_format()
    window._apply_page_format(chosen, persist=False)
    with (
        patch(
            "epy_reports._design._widgets.app.load_template",
            return_value={"theme": window._current_theme.id},
        ),
        patch.object(app_mod.QMessageBox, "warning") as warn,
    ):
        window._apply_template("old")
    warn.assert_not_called()
    assert window._page_format == chosen


def test_open_design_block_picker_inserts_the_chosen_block(window):
    tab = window._new_tab()
    tab.editor.setPlainText("")

    class _FakePicker:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_kind(self):
            return "stat"

    with patch(
        "epy_reports._design._widgets.design_block_dialog.DesignBlockDialog",
        _FakePicker,
    ):
        window._open_design_block_picker()
    assert "::: {.stat}" in tab.editor.toPlainText()


def test_open_design_block_picker_cancelled_inserts_nothing(window):
    tab = window._new_tab()
    tab.editor.setPlainText("")

    class _FakePicker:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    with patch(
        "epy_reports._design._widgets.design_block_dialog.DesignBlockDialog",
        _FakePicker,
    ):
        window._open_design_block_picker()
    assert tab.editor.toPlainText() == ""


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def test_populate_apply_template_menu_lists_saved_templates(
    window, tmp_path, monkeypatch
):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    _tpl_save_template(APP_NAME, "My Template", {"theme": "corporate"})
    window._build_templates_menu()
    window._populate_apply_template_menu()
    texts = [a.text() for a in window.apply_template_menu.actions()]
    assert "My Template" in texts


def test_populate_apply_template_menu_empty_shows_placeholder(
    window, tmp_path, monkeypatch
):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    window._build_templates_menu()
    window._populate_apply_template_menu()
    texts = [a.text() for a in window.apply_template_menu.actions()]
    assert any("no templates" in t.lower() for t in texts)


def test_populate_delete_template_menu_lists_saved_templates(
    window, tmp_path, monkeypatch
):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    _tpl_save_template(APP_NAME, "Deletable", {"theme": "corporate"})
    window._build_templates_menu()
    window._populate_delete_template_menu()
    texts = [a.text() for a in window.delete_template_menu.actions()]
    assert "Deletable" in texts


def test_populate_delete_template_menu_empty_shows_placeholder(
    window, tmp_path, monkeypatch
):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    window._build_templates_menu()
    window._populate_delete_template_menu()
    texts = [a.text() for a in window.delete_template_menu.actions()]
    assert any("no templates" in t.lower() for t in texts)


def test_save_template_cancelled_saves_nothing(window, tmp_path, monkeypatch):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    with patch(
        "PySide6.QtWidgets.QInputDialog.getText",
        return_value=("", False),
    ):
        window._save_template()
    assert _tpl_list_templates(APP_NAME) == []


def test_save_template_failure_warns(window, tmp_path, monkeypatch):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    with (
        patch(
            "PySide6.QtWidgets.QInputDialog.getText",
            return_value=("Bad", True),
        ),
        patch(
            "epy_reports._design._widgets.app.save_template",
            side_effect=OSError("disk full"),
        ),
        patch.object(app_mod.QMessageBox, "warning") as warn,
    ):
        window._save_template()
    warn.assert_called_once()


def test_apply_template_load_failure_warns(window, monkeypatch):

    with (
        patch(
            "epy_reports._design._widgets.app.load_template",
            side_effect=FileNotFoundError("no such template"),
        ),
        patch.object(app_mod.QMessageBox, "warning") as warn,
    ):
        window._apply_template("ghost")
    warn.assert_called_once()


def test_apply_template_noop_without_a_tab(window, tmp_path, monkeypatch):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    _tpl_save_template(APP_NAME, "NoTab", {"theme": "corporate"})
    _close_every_tab(window)
    window._apply_template("NoTab")  # must not raise past the theme switch


def test_apply_template_writes_header_as_raw_flow_sequence(
    window, tmp_path, monkeypatch
):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    _tpl_save_template(
        APP_NAME,
        "WithHeader",
        {"theme": "corporate", "header": '["Left", "Right"]'},
    )
    tab = window._new_tab()
    tab.editor.setPlainText("# Body\n")
    window._apply_template("WithHeader")
    assert 'header: ["Left", "Right"]' in tab.editor.toPlainText()


def test_delete_template_declined_keeps_it(window, tmp_path, monkeypatch):

    monkeypatch.setattr(_DOOR_BASE, lambda app: tmp_path)
    _tpl_save_template(APP_NAME, "Keep", {"theme": "corporate"})
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.No,
    ):
        window._delete_template("Keep")
    assert "Keep" in _tpl_list_templates(APP_NAME)


# ---------------------------------------------------------------------------
# epy_docs export path
# ---------------------------------------------------------------------------


def test_docs_export_action_disabled_without_epy_docs(qapp, monkeypatch):
    """_build_actions disables the docs-export action and sets a tooltip
    when the optional epy_docs package is not installed."""
    monkeypatch.setattr(app_mod, "QSettings", _ScratchSettings)
    monkeypatch.setattr(app_mod, "epy_docs_available", lambda: False)
    win = MarkdownWindow()
    try:
        assert win.act_docs_export.isEnabled() is False
        assert win.act_docs_export.toolTip() == (
            "Requires the epy-docs package"
        )
    finally:
        _teardown_window(win, qapp)


def test_export_via_docs_noop_without_a_tab(window):
    _close_every_tab(window)
    window._export_via_docs()  # must not raise
    assert window._exports_in_flight == 0


def test_export_via_docs_prompts_to_save_dirty_untitled_buffer(window):
    """A dirty/untitled buffer prompts Save before the docs dialog opens;
    declining aborts without ever building the dialog."""
    tab = window._new_tab()
    tab.editor.setPlainText("# dirty\n")
    with (
        patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Cancel,
        ),
        patch(
            "epy_reports._design._widgets.docs_export_dialog.DocsExportDialog"
        ) as dlg_cls,
    ):
        window._export_via_docs()
    dlg_cls.assert_not_called()
    assert window._exports_in_flight == 0


def test_export_via_docs_dialog_cancelled(window, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)

    class _FakeDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    with patch(
        "epy_reports._design._widgets.docs_export_dialog.DocsExportDialog",
        _FakeDialog,
    ):
        window._export_via_docs()
    assert window._exports_in_flight == 0


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------


def test_print_document_noop_without_a_tab(window):
    _close_every_tab(window)
    window._print_document()  # must not raise


def test_print_document_cancelled_dialog_does_not_print(window):
    from PySide6.QtPrintSupport import QPrintDialog

    with patch.object(
        QPrintDialog,
        "exec",
        return_value=QPrintDialog.DialogCode.Rejected,
    ):
        window._print_document()
    assert getattr(window, "_active_printer", None) is None


def test_print_document_accepted_starts_an_async_print(window):
    """Accepting the print dialog starts an async print and remembers the
    QPrinter until the completion callback fires.

    The tab's REAL QWebEnginePage.print(...) is patched directly (rather
    than swapping out MarkdownTab.view, a real QWebEngineView) so this
    stays a behavioural test of the window's own async bookkeeping.
    """
    from PySide6.QtPrintSupport import QPrintDialog

    printed = []
    tab = window._current_tab()
    real_page = tab.view.page()
    with (
        patch.object(
            QPrintDialog,
            "exec",
            return_value=QPrintDialog.DialogCode.Accepted,
        ),
        patch.object(
            type(real_page),
            "print",
            lambda self, printer, cb: printed.append((printer, cb)),
            create=True,  # QWebEnginePage.print is a runtime-only Qt addon
            # method (registered when QtPrintSupport loads); it is not a
            # real class attribute until then, so plain patch.object would
            # refuse it with AttributeError.
        ),
    ):
        window._print_document()
    assert len(printed) == 1
    assert window._active_printer is not None
    # Simulate Qt invoking the completion callback.
    printed[0][1](True)
    assert window._active_printer is None


# ---------------------------------------------------------------------------
# Tab lifecycle: close / closeEvent / drag-drop
# ---------------------------------------------------------------------------


def test_close_tab_at_non_tab_widget_is_a_noop(window):
    """An index whose widget is not a MarkdownTab (defensive) is ignored."""
    before = window.tabs.count()
    window.tabs.addTab(app_mod.QMainWindow(), "not a tab")
    last_index = window.tabs.count() - 1
    window._close_tab_at(last_index)
    assert window.tabs.count() == before + 1  # untouched, only appended


def test_close_tab_at_declined_confirm_keeps_the_tab(window):
    tab = window._current_tab()
    tab.editor.setPlainText("dirty")
    index = window.tabs.indexOf(tab)
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Cancel,
    ):
        window._close_tab_at(index)
    assert window.tabs.indexOf(tab) == index  # still there


def test_close_current_tab_with_no_selection_is_a_noop(window):
    window.tabs.setCurrentIndex(-1)
    before = window.tabs.count()
    window._close_current_tab()
    assert window.tabs.count() == before


def test_close_event_accepts_when_every_tab_is_clean(window):
    tab = window._current_tab()
    assert tab.dirty is False

    class _FakeEvent:
        def __init__(self):
            self.accepted = False
            self.ignored = False

        def accept(self):
            self.accepted = True

        def ignore(self):
            self.ignored = True

    event = _FakeEvent()
    window.closeEvent(event)
    assert event.accepted is True
    assert event.ignored is False


def test_close_event_ignores_when_a_tab_declines_close(window):
    tab = window._current_tab()
    tab.editor.setPlainText("dirty")

    class _FakeEvent:
        def __init__(self):
            self.accepted = False
            self.ignored = False

        def accept(self):
            self.accepted = True

        def ignore(self):
            self.ignored = True

    event = _FakeEvent()
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Cancel,
    ):
        window.closeEvent(event)
    assert event.ignored is True
    assert event.accepted is False


def test_confirm_close_save_choice_delegates_to_save_current(window, tmp_path):
    doc = tmp_path / "confirm.md"
    doc.write_text("old\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    tab.editor.setPlainText("new\n")
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Save,
    ):
        assert window._confirm_close(tab) is True
    assert doc.read_text(encoding="utf-8") == "new\n"


def test_drag_enter_event_accepts_url_drags(window):
    class _FakeMime:
        def hasUrls(self):  # noqa: N802 - Qt API name
            return True

    class _FakeEvent:
        def __init__(self):
            self.accepted = False

        def mimeData(self):  # noqa: N802 - Qt API name
            return _FakeMime()

        def acceptProposedAction(self):  # noqa: N802 - Qt API name
            self.accepted = True

    event = _FakeEvent()
    window.dragEnterEvent(event)
    assert event.accepted is True


def test_drag_enter_event_ignores_non_url_drags(window):
    class _FakeMime:
        def hasUrls(self):  # noqa: N802 - Qt API name
            return False

    class _FakeEvent:
        def __init__(self):
            self.accepted = False

        def mimeData(self):  # noqa: N802 - Qt API name
            return _FakeMime()

        def acceptProposedAction(self):  # noqa: N802 - Qt API name
            self.accepted = True

    event = _FakeEvent()
    window.dragEnterEvent(event)
    assert event.accepted is False


def test_drop_event_opens_supported_files_only(window, tmp_path):
    md = tmp_path / "dropped.md"
    md.write_text("# Dropped\n", encoding="utf-8")
    other = tmp_path / "ignored.txt"
    other.write_text("nope", encoding="utf-8")

    from PySide6.QtCore import QUrl

    class _FakeMime:
        def urls(self):
            return [
                QUrl.fromLocalFile(str(md)),
                QUrl.fromLocalFile(str(other)),
            ]

    class _FakeEvent:
        def mimeData(self):  # noqa: N802 - Qt API name
            return _FakeMime()

    window.dropEvent(_FakeEvent())
    tab = window._current_tab()
    assert tab.path is not None
    assert tab.path.resolve() == md.resolve()


# ---------------------------------------------------------------------------
# refresh_tab_title: stale index guard
# ---------------------------------------------------------------------------


def test_refresh_tab_title_ignores_a_removed_tab(window):
    tab = window._new_tab()
    window.tabs.removeTab(window.tabs.indexOf(tab))
    window._refresh_tab_title(tab)  # must not raise (index < 0)


# ---------------------------------------------------------------------------
# CLI entry points
# ---------------------------------------------------------------------------


def test_build_parser_accepts_files_and_flags():
    """The argparse parser exposes the documented options."""
    parser = app_mod._build_parser()
    args = parser.parse_args(["a.md", "--register", "--as-default"])
    assert args.files == ["a.md"]
    assert args.register is True
    assert args.as_default is True


def test_main_dispatches_to_register(monkeypatch):
    """``main --register`` routes to the register runner."""
    called = {}

    def _fake(make_default):
        called["default"] = make_default
        return 0

    monkeypatch.setattr(app_mod, "_run_register", _fake)
    assert app_mod.main(["--register", "--as-default"]) == 0
    assert called["default"] is True


def test_main_dispatches_to_unregister(monkeypatch):
    """``main --unregister`` routes to the unregister runner."""
    monkeypatch.setattr(app_mod, "_run_unregister", lambda: 7)
    assert app_mod.main(["--unregister"]) == 7


def test_main_dispatches_to_set_default(monkeypatch):
    """``main --set-default`` routes to the set-default runner."""
    monkeypatch.setattr(app_mod, "_run_set_default", lambda: 3)
    assert app_mod.main(["--set-default"]) == 3


def test_main_dispatches_to_gui(monkeypatch):
    """Bare ``main`` routes to the GUI runner with the file list."""
    seen = {}

    def _fake(files):
        seen["files"] = files
        return 0

    monkeypatch.setattr(app_mod, "_run_gui", _fake)
    assert app_mod.main(["x.md", "y.qmd"]) == 0
    assert seen["files"] == ["x.md", "y.qmd"]


def test_run_register_uses_the_door(monkeypatch):
    """``_run_register`` prints the changes returned by the door."""
    from epy_export.epy_suite_connect import file_association

    monkeypatch.setattr(
        file_association,
        "register",
        lambda assoc, make_default: ["did a thing"],
    )
    monkeypatch.setattr(
        file_association, "open_default_apps_settings", lambda assoc: True
    )
    assert app_mod._run_register(make_default=False) == 0


def test_run_unregister_reports_nothing(monkeypatch):
    """``_run_unregister`` reports when there was nothing to remove."""
    from epy_export.epy_suite_connect import file_association

    monkeypatch.setattr(file_association, "unregister", lambda assoc: [])
    assert app_mod._run_unregister() == 0


def test_run_set_default_failure_returns_2(monkeypatch):
    """A failed Settings launch returns exit code 2."""
    from epy_export.epy_suite_connect import file_association

    monkeypatch.setattr(
        file_association, "open_default_apps_settings", lambda assoc: False
    )
    assert app_mod._run_set_default() == 2


def test_run_set_default_success_returns_0(monkeypatch):
    from epy_export.epy_suite_connect import file_association

    monkeypatch.setattr(
        file_association, "open_default_apps_settings", lambda assoc: True
    )
    assert app_mod._run_set_default() == 0


def test_run_register_make_default_opens_settings(monkeypatch):
    """--register --as-default also opens the Default apps Settings page."""
    from epy_export.epy_suite_connect import file_association

    opened = []
    monkeypatch.setattr(
        file_association,
        "register",
        lambda assoc, make_default: ["did a thing"],
    )
    monkeypatch.setattr(
        file_association,
        "open_default_apps_settings",
        lambda assoc: opened.append(1),
    )
    assert app_mod._run_register(make_default=True) == 0
    assert opened == [1]


def test_run_register_runtime_error_returns_2(monkeypatch, capsys):
    from epy_export.epy_suite_connect import file_association

    def _raise(assoc, make_default):
        raise RuntimeError("Windows only")

    monkeypatch.setattr(file_association, "register", _raise)
    assert app_mod._run_register(make_default=False) == 2
    assert "error:" in capsys.readouterr().err


def test_run_unregister_runtime_error_returns_2(monkeypatch, capsys):
    from epy_export.epy_suite_connect import file_association

    def _raise(assoc):
        raise RuntimeError("Windows only")

    monkeypatch.setattr(file_association, "unregister", _raise)
    assert app_mod._run_unregister() == 2
    assert "error:" in capsys.readouterr().err


def test_run_unregister_prints_each_removed_change(monkeypatch, capsys):
    from epy_export.epy_suite_connect import file_association

    monkeypatch.setattr(
        file_association,
        "unregister",
        lambda assoc: ["Removed X", "Removed Y"],
    )
    assert app_mod._run_unregister() == 0
    out = capsys.readouterr().out
    assert "Removed X" in out
    assert "Removed Y" in out


def test_the_association_names_this_app_and_its_document_extensions():
    assoc = app_mod.FILE_ASSOCIATION
    assert assoc.app_name == "epy_reports"
    assert assoc.extensions == (".md", ".markdown", ".qmd")
    assert assoc.launch_module == "epy_reports._design._widgets.app"


def test_the_door_receives_this_apps_association(monkeypatch):
    from epy_export.epy_suite_connect import file_association

    seen = []
    monkeypatch.setattr(
        file_association,
        "register",
        lambda assoc, make_default: seen.append(assoc) or ["did a thing"],
    )
    assert app_mod._run_register(make_default=False) == 0
    assert seen == [app_mod.FILE_ASSOCIATION]


def test_run_gui_boots_app_shows_window_and_opens_existing_files(
    monkeypatch, tmp_path
):
    """_run_gui's own orchestration: build the QApplication, set its
    icon, create+show the window, open only the files that exist, and
    return app.exec()'s value. QApplication and MarkdownWindow are both
    replaced with lightweight fakes -- a second real QApplication cannot
    coexist with the session's real one, and a real MarkdownWindow is
    exercised at length elsewhere in this file.
    """
    calls: dict[str, object] = {}

    class _FakeApp:
        def __init__(self, argv):
            calls["argv"] = argv

        def setWindowIcon(self, icon):  # noqa: N802 - Qt API name
            calls["icon"] = icon

        def setStyleSheet(self, sheet):  # noqa: N802 - Qt API name
            calls["sheet"] = sheet

        def exec(self):
            return 42

    class _FakeWindow:
        def __init__(self):
            self.opened: list[Path] = []
            calls["window_created"] = True

        def show(self):
            calls["shown"] = True

        def open_path(self, path):
            self.opened.append(path)

    windows: list[_FakeWindow] = []

    def _make_window():
        w = _FakeWindow()
        windows.append(w)
        return w

    monkeypatch.setattr(app_mod, "QApplication", _FakeApp)
    monkeypatch.setattr(app_mod, "MarkdownWindow", _make_window)

    existing = tmp_path / "a.md"
    existing.write_text("x", encoding="utf-8")
    missing = tmp_path / "ghost.md"

    result = app_mod._run_gui([str(existing), str(missing)])

    assert result == 42
    assert calls["shown"] is True
    assert windows[0].opened == [existing]


# ---------------------------------------------------------------------------
# _ensure_utf8_streams: streams with no reconfigure / a None stream
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# _load_manual_text: OSError from the Spanish-screenshot existence check
# ---------------------------------------------------------------------------


def test_load_manual_text_es_screenshot_check_absorbs_oserror(monkeypatch):
    """A resource backend that raises OSError on is_file() (e.g. a broken
    frozen bundle) is absorbed; the manual still loads (English
    screenshots are kept when the Spanish existence check itself fails).

    ``importlib.resources.files(...)`` resolves to a plain
    ``pathlib.WindowsPath`` for a real source install (verified directly:
    its ``is_file`` IS ``pathlib.Path.is_file``), so that is the method
    patched here -- scoped to only ``*_es.png`` targets so every other
    ``is_file()`` call in the same test (fixtures, Qt internals) still
    behaves normally.
    """
    real_is_file = Path.is_file

    def _fake_is_file(self):
        if self.name.endswith("_es.png"):
            raise OSError("broken bundle")
        return real_is_file(self)

    monkeypatch.setattr(Path, "is_file", _fake_is_file)
    text = app_mod._load_manual_text("welcome_es.md")
    assert "__EPY_LOGO__" not in text


# ---------------------------------------------------------------------------
# Window construction: persisted Spanish language preference
# ---------------------------------------------------------------------------


def test_window_restores_persisted_spanish_language(qapp, monkeypatch):
    class _SpanishSettings(_ScratchSettings):
        def value(self, key, default=None, _type=None):
            if key == "language":
                return "es"
            return super().value(key, default, _type)

    monkeypatch.setattr(app_mod, "QSettings", _SpanishSettings)
    win = MarkdownWindow()
    try:
        assert i18n.current_language() == "es"
        assert win.act_new.text() == "Nuevo"
    finally:
        _teardown_window(win, qapp)


# ---------------------------------------------------------------------------
# References menu: citations from a linked, non-empty bibliography
# ---------------------------------------------------------------------------


def test_references_menu_lists_citations_from_linked_bib(window, tmp_path):
    tab = window._new_tab()
    doc = tmp_path / "doc.md"
    tab.set_initial_text("Body\n", path=doc)
    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(
        "@article{smith2020, title={A Title}, author={Smith}}\n",
        encoding="utf-8",
    )
    tab.link_bibliography(bib_file)
    window._populate_references_menu()
    titles = [
        m.title()
        for m in window.references_menu.findChildren(
            type(window.references_menu)
        )
    ]
    assert any("Citations" in t for t in titles)


# ---------------------------------------------------------------------------
# Theme submenu language sync + edit-current-theme
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Page view / autosave toggles
# ---------------------------------------------------------------------------


def test_toggle_page_view_on_applies_to_open_tabs(window):
    tab = window._current_tab()
    window._toggle_page_view(True)
    assert window._paged_enabled is True
    assert tab._paged is True
    assert "on" in window.statusBar().currentMessage().lower()


def test_toggle_page_view_off_applies_to_open_tabs(window):
    window._toggle_page_view(True)
    window._toggle_page_view(False)
    assert window._paged_enabled is False
    assert "off" in window.statusBar().currentMessage().lower()


def test_toggle_autosave_off_stops_the_timer(window):
    window._toggle_autosave(True)
    assert window._autosave_timer.isActive()
    window._toggle_autosave(False)
    assert not window._autosave_timer.isActive()


# ---------------------------------------------------------------------------
# About dialog
# ---------------------------------------------------------------------------


def test_show_about_opens_and_execs_the_dialog(window):
    from epy_reports._design._widgets.about_dialog import AboutDialog

    with patch.object(AboutDialog, "exec", return_value=0) as exec_mock:
        window._show_about()
    exec_mock.assert_called_once()


# ---------------------------------------------------------------------------
# Document properties: cancel + logo localization
# ---------------------------------------------------------------------------


def test_edit_document_properties_cancelled_writes_nothing(window):
    tab = window._new_tab()
    tab.editor.setPlainText("# Doc\n")

    class _FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    with patch(
        "epy_reports._design._widgets.document_properties_dialog"
        ".DocumentPropertiesDialog",
        _FakeDialog,
    ):
        window._edit_document_properties()
    assert tab.editor.toPlainText() == "# Doc\n"


def test_edit_document_properties_localizes_an_absolute_logo(window, tmp_path):
    doc = tmp_path / "doc.md"
    doc.parent.mkdir(exist_ok=True)
    tab = window._new_tab()
    tab.set_initial_text("# Doc\n", path=doc)
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\n")

    class _FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def updates(self):
            return [("logo", str(logo), False)]

    with patch(
        "epy_reports._design._widgets.document_properties_dialog"
        ".DocumentPropertiesDialog",
        _FakeDialog,
    ):
        window._edit_document_properties()
    assert "logo: figures/logo.png" in tab.editor.toPlainText()
    assert (tmp_path / "figures" / "logo.png").is_file()


# ---------------------------------------------------------------------------
# _new_bib_entry: the accepted-dialog success path
# ---------------------------------------------------------------------------


def test_new_bib_entry_accepted_appends_and_refreshes_menu(window, tmp_path):
    from epy_export.epy_suite_connect import bibtex as bib  # noqa: PLC0415

    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    bib_file = tmp_path / "refs.bib"
    bib_file.write_text("@misc{old, title={Old}}\n", encoding="utf-8")
    tab.link_bibliography(bib_file)

    draft = bib.BibEntryDraft(type="misc", key="new2024", title="New Entry")

    class _FakeBibDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def build_draft(self):
            return draft

    with patch(
        "epy_reports._design._widgets.bib_dialog.BibEntryDialog",
        _FakeBibDialog,
    ):
        window._new_bib_entry()
    content = bib_file.read_text(encoding="utf-8")
    assert "new2024" in content
    assert "Added @new2024" in window.statusBar().currentMessage()


# ---------------------------------------------------------------------------
# Export HTML: suffix appended when missing
# ---------------------------------------------------------------------------


def test_export_html_appends_suffix_when_missing(window, tmp_path):
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    target = tmp_path / "nosuffix"
    with patch.object(
        app_mod.QFileDialog,
        "getSaveFileName",
        return_value=(str(target), ""),
    ):
        window._export_html()
    assert (tmp_path / "nosuffix.html").exists()


# ---------------------------------------------------------------------------
# _open_manual
# ---------------------------------------------------------------------------


def test_open_manual_reuses_the_manual_tab(window):
    before = window.tabs.count()
    window._open_manual("welcome.md")
    assert window.tabs.count() == before
    tab = window._current_tab()
    assert tab is window._manual_tab
    assert tab.path is None
    assert tab.text() == app_mod.WELCOME_TEXT


def test_open_manual_load_failure_warns_and_opens_no_tab(window, monkeypatch):
    before = window.tabs.count()
    monkeypatch.setattr(
        app_mod,
        "_load_manual_text",
        lambda filename: (_ for _ in ()).throw(FileNotFoundError("gone")),
    )
    with patch.object(app_mod.QMessageBox, "warning") as warn:
        window._open_manual("welcome_es.md")
    warn.assert_called_once()
    assert window.tabs.count() == before


# ---------------------------------------------------------------------------
# _open_dialog
# ---------------------------------------------------------------------------


def test_open_dialog_opens_every_selected_file(window, tmp_path):
    a = tmp_path / "a.md"
    b = tmp_path / "b.md"
    a.write_text("# A\n", encoding="utf-8")
    b.write_text("# B\n", encoding="utf-8")
    with patch.object(
        app_mod.QFileDialog,
        "getOpenFileNames",
        return_value=([str(a), str(b)], ""),
    ):
        window._open_dialog()
    paths = {
        window.tabs.widget(i).path.resolve()
        for i in range(window.tabs.count())
        if isinstance(window.tabs.widget(i), MarkdownTab)
        and window.tabs.widget(i).path is not None
    }
    assert a.resolve() in paths
    assert b.resolve() in paths


def test_open_dialog_cancelled_opens_nothing(window):
    before = window.tabs.count()
    with patch.object(
        app_mod.QFileDialog, "getOpenFileNames", return_value=([], "")
    ):
        window._open_dialog()
    assert window.tabs.count() == before


# ---------------------------------------------------------------------------
# _save_current: no-tab guard
# ---------------------------------------------------------------------------


def test_save_current_noop_without_a_tab(window):
    _close_every_tab(window)
    assert window._save_current() is False


# ---------------------------------------------------------------------------
# _export_via_docs: save-before-export branches + success path
# ---------------------------------------------------------------------------


def test_export_via_docs_save_declined_by_dialog_aborts(window):
    """The user agrees to save, but the Save As dialog itself is
    cancelled -- _save_current() returns False, and export aborts."""
    tab = window._new_tab()
    tab.editor.setPlainText("# dirty untitled\n")
    with (
        patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Save,
        ),
        patch.object(
            app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
        ),
        patch(
            "epy_reports._design._widgets.docs_export_dialog.DocsExportDialog"
        ) as dlg_cls,
    ):
        window._export_via_docs()
    dlg_cls.assert_not_called()
    assert window._exports_in_flight == 0


def test_export_via_docs_defensive_recheck_after_a_saveless_save(window):
    """Defensive guard: if _save_current() ever reports success WITHOUT
    actually giving the tab a path (a future refactor bug, not today's
    real behaviour -- today's _save_current() only returns True once
    tab.path is set), _export_via_docs must still refuse rather than
    open the docs dialog against no file."""
    tab = window._new_tab()
    tab.editor.setPlainText("# dirty untitled\n")
    assert tab.path is None

    with (
        patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Save,
        ),
        patch.object(
            window,
            "_save_current",
            return_value=True,
        ),
        patch(
            "epy_reports._design._widgets.docs_export_dialog.DocsExportDialog"
        ) as dlg_cls,
    ):
        window._export_via_docs()
    dlg_cls.assert_not_called()
    assert window._exports_in_flight == 0


def test_export_via_docs_full_success_starts_a_worker(window, tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)

    class _FakeDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def persist_settings(self):
            pass

        layout_name = "default"
        document_type = "report"
        output_dir = tmp_path
        export_pdf = True
        export_html = False
        export_docx = False

    class _FakeWorker:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.finished_ok = _FakeTabSignalForWorker()
            self.finished_err = _FakeTabSignalForWorker()

        def start(self):
            pass

    class _FakeTabSignalForWorker:
        def connect(self, slot):
            pass

    with (
        patch(
            "epy_reports._design._widgets.docs_export_dialog.DocsExportDialog",
            _FakeDialog,
        ),
        patch(
            "epy_reports._design._widgets.docs_export_dialog._RenderWorker",
            _FakeWorker,
        ),
    ):
        window._export_via_docs()
    assert window._exports_in_flight == 1  # started; worker never finished
    assert isinstance(window._docs_worker, _FakeWorker)
    assert window._docs_worker.kwargs["source_path"] == doc.resolve()


def test_on_docs_done_ok_shows_status_and_releases_counter(window):
    window._exports_in_flight = 1
    window._on_docs_done_ok("out/docs")
    assert window._exports_in_flight == 0
    assert "out/docs" in window.statusBar().currentMessage()


def test_the_guide_walks_the_document_steps(window, monkeypatch) -> None:
    """The guide names the report route and each step has an action."""
    calls: list[str] = []
    window._new_tab()
    window._focus_active_editor()
    monkeypatch.setattr(window, "_new_tab", lambda: calls.append("new"))
    monkeypatch.setattr(
        window, "_focus_active_editor", lambda: calls.append("write")
    )
    monkeypatch.setattr(
        window.act_ins_figure, "trigger", lambda: calls.append("elements")
    )
    monkeypatch.setattr(
        window,
        "_edit_document_properties",
        lambda: calls.append("review"),
    )
    monkeypatch.setattr(window, "_export_pdf", lambda: calls.append("export"))
    assert window.guide.step_names() == [
        "Document",
        "Write",
        "Elements",
        "Review",
        "Export",
    ]
    for index in range(5):
        window._go_to_guide_step(index)  # noqa: SLF001
    assert calls == ["new", "write", "elements", "review", "export"]
    assert window.guide.current() == 4


def test_the_guide_is_on_the_right_and_can_be_hidden(window) -> None:
    """The arrow hides it and the View action brings it back."""
    from PySide6.QtCore import Qt

    window.show()
    assert window.guide_action in window.view_menu.actions()
    assert window.dockWidgetArea(window.guide_dock) == (
        Qt.DockWidgetArea.RightDockWidgetArea
    )
    window.guide._collapse_button.click()  # noqa: SLF001
    assert not window.guide_dock.isVisible()
    window.guide_action.trigger()
    assert window.guide_dock.isVisible()


# ---------------------------------------------------------------------------
# Demo report materialization and commands around it
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("language", "name"),
    [("en", "demo.md"), ("es", "demo_es.md")],
)
def test_demo_report_path_materializes_the_bundled_demo(
    tmp_path, monkeypatch, language, name
):
    """The demo is written once under LOCALAPPDATA and reused afterwards."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(i18n, "current_language", lambda: language)
    path = app_mod.demo_report_path()
    expected = tmp_path / "ePy Suite" / "demo" / "epy_reports" / name
    assert path == expected
    assert path.is_file()
    bundled = (
        importlib.resources.files("epy_reports._config._templates")
        .joinpath(name)
        .read_text(encoding="utf-8")
    )
    assert path.read_text(encoding="utf-8") == bundled
    path.write_text("edited", encoding="utf-8")
    assert app_mod.demo_report_path() == path
    assert path.read_text(encoding="utf-8") == "edited"


def test_open_demo_project_opens_the_materialized_file(
    window, tmp_path, monkeypatch
):
    """The demo action loads the writable copy into a tab."""
    doc = tmp_path / "demo.md"
    doc.write_text("# Demo\n", encoding="utf-8")
    monkeypatch.setattr(app_mod, "demo_report_path", lambda: doc)
    window._open_demo_project()
    tab = window._current_tab()
    assert tab is not None
    assert tab.path is not None
    assert tab.path.resolve() == doc.resolve()


def test_open_demo_project_warns_when_the_demo_is_unavailable(
    window, monkeypatch
):
    """A missing demo warns and adds no tab."""

    def _unavailable():
        raise FileNotFoundError("gone")

    monkeypatch.setattr(app_mod, "demo_report_path", _unavailable)
    before = window.tabs.count()
    with patch.object(QMessageBox, "warning") as warn:
        window._open_demo_project()
    warn.assert_called_once()
    assert window.tabs.count() == before


def test_open_updates_opens_the_release_page(window, monkeypatch):
    """Check for updates delegates to epy_export's release opener."""
    calls = []
    monkeypatch.setattr(
        "epy_export.epy_suite_connect.open_releases",
        lambda app_id, parent: calls.append((app_id, parent)),
    )
    window._open_updates()
    assert calls == [("epy_reports", window)]


# ---------------------------------------------------------------------------
# Language header and manual tab creation
# ---------------------------------------------------------------------------


def test_set_language_updates_an_installed_header(window):
    """When the header exists, a language switch relabels it too."""

    class _Header:
        def __init__(self):
            self.calls = []

        def set_language(self, code):
            self.calls.append(("language", code))

        def set_texts(self, title, subtitle):
            self.calls.append(("texts", title, subtitle))

    header = _Header()
    window.header = header
    window._set_language("es")
    assert header.calls[0] == ("language", "es")
    kind, title, subtitle = header.calls[1]
    assert kind == "texts"
    assert title == "ePy Reports"
    assert subtitle == i18n.tr(
        "Reports, written and exported from one source."
    )


def test_open_manual_creates_a_new_tab_when_the_manual_is_gone(window):
    """With no manual tab left, the manual opens in a fresh tab."""
    _close_every_tab(window)
    window._open_manual("welcome.md")
    assert window.tabs.count() == 1
    tab = window._current_tab()
    assert tab is window._manual_tab
    assert tab.path is None
    assert tab.text() == app_mod.WELCOME_TEXT


# ---------------------------------------------------------------------------
# Assistant: capability door, context provider and apply callback
# ---------------------------------------------------------------------------


def test_build_assistant_does_nothing_when_unavailable(window, monkeypatch):
    """No epy_draft panel means no dock and no panel construction."""
    import epy_export.epy_suite_connect as assistant_mod

    monkeypatch.setattr(assistant_mod, "assistant_available", lambda: False)
    monkeypatch.setattr(
        assistant_mod,
        "create_assistant_panel",
        lambda **kwargs: pytest.fail("create_panel must not be reached"),
    )
    window._build_assistant()  # must return before building the dock


def test_build_assistant_swallows_a_panel_construction_error(
    window, monkeypatch
):
    """A broken panel constructor is an optional capability, not a crash."""
    import epy_export.epy_suite_connect as assistant_mod

    def _broken_panel(**kwargs):
        raise RuntimeError("assistant exploded")

    monkeypatch.setattr(assistant_mod, "assistant_available", lambda: True)
    monkeypatch.setattr(assistant_mod, "create_assistant_panel", _broken_panel)
    window._build_assistant()  # must not raise


def test_assistant_context_is_empty_without_a_tab(window):
    """With every tab closed the context carries empty document fields."""
    _close_every_tab(window)
    context = window._assistant_context()
    for key in ("steps", "stages", "current_step"):
        context.pop(key)
    assert context == {
        "title": "",
        "document": "",
        "selection": "",
        "language": i18n.current_language(),
    }


def test_assistant_context_reports_the_active_document(window, tmp_path):
    """The context carries the title, text, selection and path of the tab."""
    doc = tmp_path / "report.md"
    doc.write_text("Hello world\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    cursor = tab.editor.textCursor()
    cursor.select(cursor.SelectionType.Document)
    tab.editor.setTextCursor(cursor)
    context = window._assistant_context()
    assert context["title"] == tab.title()
    assert context["document"] == "Hello world\n"
    assert "Hello world" in context["selection"]
    assert "\u2029" not in context["selection"]
    assert context["notes"] == str(tab.path)


def test_assistant_context_carries_the_declared_guide(window, monkeypatch):
    """The assistant gets the guide's own steps, stages and current step."""
    from epy_reports._design._widgets import app as _app

    monkeypatch.setattr(i18n, "tr", lambda text: text)
    context = window._assistant_context()
    assert context["steps"] == list(_app._GUIDE_STEPS)  # noqa: SLF001
    assert context["stages"] == list(_app._GUIDE_STAGES)  # noqa: SLF001
    assert [title for title, _ in context["steps"]] == (
        window.guide.step_names()
    )
    assert context["current_step"] == window.guide.current()


def test_assistant_context_follows_the_current_step(window, monkeypatch):
    """Moving through the guide moves the step the assistant is told."""
    monkeypatch.setattr(window, "_current_tab", lambda: None)
    for index in range(5):
        window.guide.set_current(index)
        assert window._assistant_context()["current_step"] == index


def test_every_guide_step_is_translated_to_spanish():
    """Each declared step and stage has its Spanish catalogue entry."""
    from epy_reports._design._widgets import app as _app

    for title, hint in _app._GUIDE_STEPS:  # noqa: SLF001
        assert title in i18n._ES and hint in i18n._ES  # noqa: SLF001
    for _first, name in _app._GUIDE_STAGES:  # noqa: SLF001
        assert name in i18n._ES  # noqa: SLF001


def test_assistant_apply_refuses_without_a_tab(window):
    """The apply callback reports failure when no tab is open."""
    _close_every_tab(window)
    assert window._assistant_apply("proposal") is False


def test_assistant_apply_inserts_at_the_caret(window):
    """The apply callback inserts the proposal into the active buffer."""
    tab = window._new_tab()
    assert window._assistant_apply("Proposed text.") is True
    assert "Proposed text." in tab.editor.toPlainText()


# ---------------------------------------------------------------------------
# open_path: .zepy packages
# ---------------------------------------------------------------------------


def test_open_path_reads_the_markdown_inside_a_zepy_package(
    window, tmp_path, monkeypatch
):
    """A .zepy is resolved to its first Markdown document before opening."""
    from epy_export import zepy

    inner = tmp_path / "inside.md"
    inner.write_text("# Inside\n", encoding="utf-8")
    package = tmp_path / "bundle.zepy"
    package.write_bytes(b"not a real package")
    monkeypatch.setattr(zepy, "first_markdown", lambda path: inner)
    window.open_path(package)
    tab = window._current_tab()
    assert tab is not None
    assert tab.path is not None
    assert tab.path.resolve() == inner.resolve()
    assert tab.text() == "# Inside\n"


def test_open_path_warns_when_a_zepy_package_is_broken(
    window, tmp_path, monkeypatch
):
    """A package without Markdown warns and adds no tab."""
    from epy_export import zepy

    package = tmp_path / "broken.zepy"
    package.write_bytes(b"broken")

    def _broken(path):
        raise ValueError("no markdown inside")

    monkeypatch.setattr(zepy, "first_markdown", _broken)
    before = window.tabs.count()
    with patch.object(QMessageBox, "warning") as warn:
        window.open_path(package)
    warn.assert_called_once()
    assert window.tabs.count() == before


# ---------------------------------------------------------------------------
# _run_gui: the Studio door is the shared launcher
# ---------------------------------------------------------------------------


def test_run_gui_studio_door_uses_the_shared_launcher(monkeypatch):
    """The header's Studio callback is the shared launcher of its window."""
    captured = {}

    class _FakeApp:
        def __init__(self, argv):
            pass

        def setWindowIcon(self, icon):  # noqa: N802 - Qt API name
            pass

        def setStyleSheet(self, sheet):  # noqa: N802 - Qt API name
            pass

        def exec(self):
            return 0

    class _FakeWindow:
        def __init__(self):
            pass

        def show(self):
            pass

        def open_path(self, path):
            pass

    def _fake_install_header(parent, **kwargs):
        captured["on_studio"] = kwargs["on_studio"]
        return object()

    monkeypatch.setattr(app_mod, "QApplication", _FakeApp)
    monkeypatch.setattr(app_mod, "MarkdownWindow", _FakeWindow)
    import epy_export.epy_suite_connect as studio_connect

    monkeypatch.setattr(studio_connect, "install_header", _fake_install_header)

    sentinel = object()
    made = []

    def _fake_launcher(window):
        made.append(window)
        return sentinel

    monkeypatch.setattr(studio_connect, "studio_launcher", _fake_launcher)
    assert app_mod._run_gui([]) == 0
    assert captured["on_studio"] is sentinel
    assert len(made) == 1 and isinstance(made[0], _FakeWindow)


# ---------------------------------------------------------------------------
# Theme editor + custom-theme management
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Manuals + about
# ---------------------------------------------------------------------------


def test_open_manual_reuses_the_english_manual_tab(window):
    """Opening the English manual reuses its single tab."""
    before = window.tabs.count()
    window._open_manual("welcome.md")
    assert window.tabs.count() == before
    assert window._current_tab() is window._manual_tab


def test_open_manual_missing_warns(window):
    """A missing manual file warns and adds no tab."""
    before = window.tabs.count()
    with (
        patch.object(
            app_mod, "_load_manual_text", side_effect=FileNotFoundError
        ),
        patch.object(QMessageBox, "warning") as warn,
    ):
        window._open_manual("nope.md")
    warn.assert_called_once()
    assert window.tabs.count() == before


def test_show_about_execs_dialog(window):
    """The About action opens and execs the dialog."""
    fake = MagicMock()
    with patch(
        "epy_reports._design._widgets.about_dialog.AboutDialog",
        return_value=fake,
    ):
        window._show_about()
    fake.exec.assert_called_once()


# ---------------------------------------------------------------------------
# Bibliography entry creation
# ---------------------------------------------------------------------------


def test_new_bib_entry_appends_to_linked_file(window, tmp_path):
    """Accepting the bib dialog appends the draft to the linked file."""
    from epy_export.epy_suite_connect import bibtex as bib  # noqa: PLC0415

    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    bib_file = tmp_path / "refs.bib"
    tab.link_bibliography(bib_file)

    draft = bib.BibEntryDraft(
        type="misc",
        key="newkey",
        title="A note",
    )

    class _FakeBibDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def build_draft(self):
            return draft

    with patch(
        "epy_reports._design._widgets.bib_dialog.BibEntryDialog",
        _FakeBibDialog,
    ):
        window._new_bib_entry()
    assert "newkey" in bib_file.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# PDF export
# ---------------------------------------------------------------------------


def test_export_pdf_invokes_tab_export(window, tmp_path):
    """``_export_pdf`` forwards the target to the tab's exporter."""
    tab = window._new_tab()
    tab.editor.setPlainText("# PDF\n")
    target = tmp_path / "out.pdf"
    with (
        patch.object(
            app_mod.QFileDialog,
            "getSaveFileName",
            return_value=(str(target), ""),
        ),
        patch.object(tab, "export_pdf") as exp,
    ):
        window._export_pdf()
    exp.assert_called_once()
    assert exp.call_args.args[0] == target


def test_export_pdf_cancel_noop(window):
    """Cancelling the PDF dialog does not call the exporter."""
    tab = window._new_tab()
    tab.editor.setPlainText("# x\n")
    with (
        patch.object(
            app_mod.QFileDialog, "getSaveFileName", return_value=("", "")
        ),
        patch.object(tab, "export_pdf") as exp,
    ):
        window._export_pdf()
    exp.assert_not_called()


# ---------------------------------------------------------------------------
# epy_docs export wiring
# ---------------------------------------------------------------------------


def test_export_via_docs_starts_worker(window, tmp_path, monkeypatch):
    """A saved doc + accepted dialog starts a render worker."""
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    tab._set_dirty(False) if hasattr(tab, "_set_dirty") else None

    class _FakeDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def persist_settings(self):
            pass

        layout_name = "corporate"
        document_type = "report"
        output_dir = tmp_path / "out"
        export_pdf = True
        export_html = False
        export_docx = False

    started = {}

    class _FakeWorker:
        def __init__(self, **kw):
            started["kw"] = kw
            self.finished_ok = MagicMock()
            self.finished_err = MagicMock()

        def start(self):
            started["started"] = True

    monkeypatch.setattr(
        "epy_reports._design._widgets.docs_export_dialog.DocsExportDialog",
        _FakeDialog,
    )
    monkeypatch.setattr(
        "epy_reports._design._widgets.docs_export_dialog._RenderWorker",
        _FakeWorker,
    )
    window._export_via_docs()
    assert started.get("started") is True
    assert started["kw"]["layout"] == "corporate"


def test_on_docs_done_err_shows_error(window):
    """The docs-done error handler surfaces a critical message box."""
    with patch.object(QMessageBox, "critical") as crit:
        window._on_docs_done_err("boom")
    crit.assert_called_once()


# ---------------------------------------------------------------------------
# Close handling + drag/drop
# ---------------------------------------------------------------------------


def test_confirm_close_clean_tab_returns_true(window):
    """A clean tab closes without prompting."""
    tab = window._new_tab()
    tab.set_initial_text("clean", path=None)
    assert window._confirm_close(tab) is True


def test_confirm_close_discard_returns_true(window):
    """Choosing Discard on a dirty tab allows the close."""
    tab = window._new_tab()
    tab.set_initial_text("body", path=None)
    tab.editor.setPlainText("dirty")
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Discard,
    ):
        assert window._confirm_close(tab) is True


def test_confirm_close_cancel_returns_false(window):
    """Choosing Cancel aborts the close."""
    tab = window._new_tab()
    tab.set_initial_text("body", path=None)
    tab.editor.setPlainText("dirty")
    with patch.object(
        QMessageBox,
        "question",
        return_value=QMessageBox.StandardButton.Cancel,
    ):
        assert window._confirm_close(tab) is False


def test_drop_event_opens_supported_files(window, tmp_path):
    """A dropped .md file is opened in a tab."""
    doc = tmp_path / "dropped.md"
    doc.write_text("# Dropped\n", encoding="utf-8")
    from PySide6.QtCore import QMimeData, QPointF, Qt
    from PySide6.QtGui import QDropEvent

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(doc))])

    event = QDropEvent(
        QPointF(0, 0),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    opened = {}
    with patch.object(
        window,
        "open_path",
        lambda p: opened.setdefault("path", p),
    ):
        window.dropEvent(event)
    assert opened["path"].name == "dropped.md"


def test_on_active_tab_forwards_to_tab(window):
    """``_on_active_tab`` forwards a named action to the active tab."""
    tab = window._new_tab()
    tab.set_initial_text("", path=None)
    window._on_active_tab("insert_page_break")
    assert "[[pagebreak]]" in tab.text()


# ---------------------------------------------------------------------------
# gui-script entry point (replaces the former ``python -m epy_reports``)
# ---------------------------------------------------------------------------

_PACKAGE_ROOT = Path(app_mod.__file__).resolve().parents[2]
_REPO_ROOT = _PACKAGE_ROOT.parents[1]


def _gui_scripts() -> dict[str, str]:
    with (_REPO_ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["project"]["gui-scripts"]


def test_gui_script_is_declared_for_the_application_main():
    expected = {"epy_reports": "epy_reports._design._widgets.app:main"}
    assert _gui_scripts() == expected


@pytest.mark.parametrize(("name", "target"), sorted(_gui_scripts().items()))
def test_every_gui_script_resolves_to_a_callable(name, target):
    module_name, _, attr = target.partition(":")
    resolved = getattr(importlib.import_module(module_name), attr)
    assert callable(resolved), f"gui-script {name!r} is not callable"
    assert resolved is app_mod.main


def test_package_has_no_dunder_main_module():
    assert not (_PACKAGE_ROOT / "__main__.py").exists()


@pytest.mark.parametrize(
    "filename", ["welcome.md", "welcome_es.md", "demo.md", "demo_es.md"]
)
def test_manual_documents_resolve_every_bundled_image_placeholder(filename):
    """No ``__NAME__`` image placeholder survives in any bundled document."""
    text = app_mod._load_manual_text(filename)
    assert text.strip()
    assert "__EPY_LOGO__" not in text
    assert "__SHOT_" not in text


def test_the_elements_menu_offers_insert_diagram(window):
    assert window.act_insert_diagram in window.elements_menu.actions()
    assert window.act_insert_diagram.text() == "Insert diagram…"


def test_insert_diagram_in_spanish_is_labelled_in_spanish(window):
    i18n.set_language("es")
    try:
        assert window.act_insert_diagram.text() == "Insertar diagrama…"
    finally:
        i18n.set_language("en")


def test_insert_diagram_forwards_to_the_active_tab(window, monkeypatch):
    tab = window._new_tab()
    called = []
    monkeypatch.setattr(tab, "insert_diagram", lambda: called.append("go"))
    window.act_insert_diagram.trigger()
    assert called == ["go"]


def test_insert_diagram_reports_an_owner_that_cannot_be_reached(
    window, monkeypatch
):
    from epy_export.epy_suite_connect import DiagramError

    tab = window._new_tab()
    shown = []
    monkeypatch.setattr(
        app_mod.QMessageBox,
        "warning",
        staticmethod(lambda *args: shown.append(str(args[2]))),
    )

    def refuse():
        raise DiagramError("the diagram owner cannot be imported")

    monkeypatch.setattr(tab, "insert_diagram", refuse)
    window._insert_diagram()
    assert shown == ["the diagram owner cannot be imported"]


def test_applying_a_theme_sets_the_diagram_identity(window, monkeypatch):
    seen = []
    monkeypatch.setattr(app_mod, "set_diagram_identity", seen.append)
    window._refresh_document_theme()
    assert seen == [window._current_theme.id]


# ---------------------------------------------------------------------------
# Themes: the shared menu, browser and editor over this app's own store
# ---------------------------------------------------------------------------


@pytest.fixture
def user_dir(tmp_path, monkeypatch):
    """Keep the custom themes of a test in its own folder."""
    from epy_reports._core._exporters import _epyson

    target = tmp_path / "themes"
    monkeypatch.setattr(_epyson, "user_themes_dir", lambda: target)
    return target


def _accepting_editor(name: str | None):
    """Return a stand-in for the editor's ``exec`` that accepts it.

    Args:
        name: Typed into the name field first; ``None`` leaves it as is.
    """

    def fake_exec(self):
        if name is not None:
            self.name_edit.setText(name)
        return QDialog.DialogCode.Accepted

    return fake_exec


def test_the_theme_menu_lists_no_radio_for_the_identities(window):
    """The appearance gallery replaces the radio list of identities."""
    assert window.theme_controller.actions == {}


def test_choosing_a_theme_applies_it_and_ticks_nothing_else(window):
    target = next(i for i in identity_ids() if i != window._current_theme.id)
    window.theme_controller.apply(target)
    assert window._current_theme.id == target
    assert window.theme_controller.current() == target


def test_the_appearance_actions_head_the_theme_menu(window):
    actions = window.theme_menu.actions()
    assert actions[:2] == [
        window.act_identity_gallery,
        window.act_format_gallery,
    ]
    window.theme_controller.populate()
    assert window.theme_menu.actions()[:2] == actions[:2]
    assert window.theme_menu.menuAction() in window.view_menu.actions()


def test_a_new_theme_is_saved_by_the_shared_editor_and_selected(
    window, user_dir
):
    from epy_export.epy_suite_connect import ThemeEditorDialog

    from epy_reports._core._exporters import _themes as themes

    editor = _accepting_editor("My Theme")
    with patch.object(ThemeEditorDialog, "exec", editor):
        window.theme_controller.create()
    assert (user_dir / "my-theme.epyson").is_file()
    assert "my-theme" in themes.THEMES
    assert window._current_theme.id == "my-theme"
    assert window._current_theme.display_name == "My Theme"
    assert "my-theme" in window.theme_controller.store.ids()


def test_a_cancelled_editor_saves_nothing(window, user_dir):
    from epy_export.epy_suite_connect import ThemeEditorDialog

    before = window._current_theme.id
    with patch.object(
        ThemeEditorDialog, "exec", lambda self: QDialog.DialogCode.Rejected
    ):
        window.theme_controller.create()
    assert not user_dir.exists()
    assert window._current_theme.id == before


def test_a_save_that_cannot_be_written_is_shown(window, user_dir, monkeypatch):
    from epy_export.epy_suite_connect import ThemeEditorDialog

    from epy_reports._core._exporters import _themes as themes

    def refuse(*args, **kwargs):
        raise OSError("the folder is read-only")

    shown = []
    monkeypatch.setattr(themes, "save_user_theme", refuse)
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        staticmethod(lambda *a: shown.append(str(a[2]))),
    )
    with patch.object(ThemeEditorDialog, "exec", _accepting_editor("Any")):
        window.theme_controller.create()
    assert shown == ["the folder is read-only"]


def test_a_custom_theme_is_edited_in_place(window, user_dir):
    from epy_export.epy_suite_connect import ThemeEditorDialog

    from epy_reports._core._exporters import _themes as themes

    store = window.theme_controller.store
    first = next(iter(identity_ids()))
    store.save(
        "Mine",
        store.palette(first),
        theme_id=None,
        document_layout=first,
        typography=None,
        callouts=None,
    )
    editor = _accepting_editor("Mine Renamed")
    with patch.object(ThemeEditorDialog, "exec", editor):
        window.theme_controller.edit("mine")
    assert themes.get("mine").display_name == "Mine Renamed"
    assert window._current_theme.id == "mine"
    assert sorted(p.name for p in user_dir.glob("*.epyson")) == ["mine.epyson"]


def test_a_custom_theme_is_deleted_only_when_confirmed(window, user_dir):
    from epy_reports._core._exporters import _themes as themes

    store = window.theme_controller.store
    first = next(iter(identity_ids()))
    store.save(
        "Gone",
        store.palette(first),
        theme_id=None,
        document_layout=first,
        typography=None,
        callouts=None,
    )
    with patch.object(
        QMessageBox, "question", return_value=QMessageBox.StandardButton.No
    ):
        window.theme_controller.delete("gone")
    assert "gone" in themes.THEMES
    with patch.object(
        QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
    ):
        window.theme_controller.delete("gone")
    assert "gone" not in themes.THEMES
    assert not (user_dir / "gone.epyson").exists()


def test_the_one_default_entry_remembers_theme_and_page_format(window):
    window.theme_controller.set_default()
    controller = window.theme_controller
    assert controller.default() == window._current_theme.id
    assert controller.default_action.isChecked()
    assert _ScratchSettings._store["page_format_default"] == (
        window._page_format
    )


def test_the_theme_menu_follows_the_language(window):
    english = window.theme_menu.title()
    window._set_language("es")
    assert window.theme_controller.language == "es"
    assert window.theme_menu.title() != english


def test_closing_the_window_leaves_no_preview_directory(window, qapp):
    """A window closed by the user removes every tab's preview directory."""
    tab = window._new_tab()
    tab.editor.setPlainText("# Close me\n")
    tab._render_now()
    folder = tab._preview_tmp_dir
    assert folder is not None and folder.is_dir()
    for index in range(window.tabs.count()):
        window.tabs.widget(index)._dirty = False
    assert window.close()
    # A folder the engine still held is removed by the view's destroyed
    # hook, so the views queued by ``deleteLater`` are destroyed first.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
    assert not folder.exists()


# ---------------------------------------------------------------------------
# Branch coverage of the window: absent pieces and non-document tabs
# ---------------------------------------------------------------------------


def test_per_tab_loops_skip_a_tab_that_is_not_a_document(window):
    from PySide6.QtWidgets import QWidget

    extra = QWidget()
    index = window.tabs.addTab(extra, "plain")
    try:
        window._retranslate_ui()
        window._refresh_document_theme()
        window._apply_paged(True)
    finally:
        window.tabs.removeTab(index)
        extra.deleteLater()


def test_sync_language_menu_ignores_a_language_without_an_action(
    window, monkeypatch
):
    monkeypatch.setattr(i18n, "current_language", lambda: "zz")
    window._sync_language_menu()


def test_apply_theme_without_a_running_application_skips_the_palette(
    window, monkeypatch
):
    class _NoApplication:
        @staticmethod
        def instance():
            return None

    monkeypatch.setattr(app_mod, "QApplication", _NoApplication)
    window._apply_theme(window._current_theme.id, persist=False)
    assert window._current_theme is not None


def test_design_block_picker_accepted_with_no_kind_inserts_nothing(
    window, monkeypatch
):
    from epy_reports._design._widgets import design_block_dialog as dbd

    calls: list[tuple] = []
    monkeypatch.setattr(
        window,
        "_on_active_tab",
        lambda name, *args: calls.append((name, args)),
    )
    monkeypatch.setattr(
        dbd.DesignBlockDialog,
        "exec",
        lambda self: QDialog.DialogCode.Accepted,
    )
    monkeypatch.setattr(
        dbd.DesignBlockDialog, "selected_kind", lambda self: ""
    )
    window._open_design_block_picker()
    assert calls == []


def test_edit_document_properties_without_changes_keeps_the_buffer(window):
    tab = window._new_tab()
    tab.set_initial_text("# Doc\n")

    class _FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def updates(self):
            return []

    with patch(
        "epy_reports._design._widgets.document_properties_dialog"
        ".DocumentPropertiesDialog",
        _FakeDialog,
    ):
        window._edit_document_properties()
    assert tab.editor.toPlainText() == "# Doc\n"


def test_build_assistant_without_a_view_menu_adds_no_toggle(
    window, monkeypatch
):
    import epy_export.epy_suite_connect as assistant
    from PySide6.QtWidgets import QWidget

    monkeypatch.setattr(assistant, "assistant_available", lambda: True)
    monkeypatch.setattr(
        assistant, "create_assistant_panel", lambda **options: QWidget()
    )
    monkeypatch.delattr(window, "view_menu")
    window._build_assistant()
    window.removeDockWidget(window.assistant_dock)
    window.assistant_dock.deleteLater()


def test_current_tab_change_without_a_references_menu_is_quiet(
    window, monkeypatch
):
    monkeypatch.delattr(window, "references_menu")
    window._on_current_changed(0)


def test_guide_step_beyond_the_known_ones_only_moves_the_guide(window):
    window._go_to_guide_step(5)


def test_focus_active_editor_ignores_a_tab_without_an_editor(
    window, monkeypatch
):
    monkeypatch.setattr(window.tabs, "currentWidget", lambda: object())
    window._focus_active_editor()


def test_reload_a_clean_tab_does_not_ask(window, tmp_path):
    doc = tmp_path / "clean.md"
    doc.write_text("# Clean\n", encoding="utf-8")
    window.open_path(doc)
    tab = window._current_tab()
    with patch.object(
        app_mod.QMessageBox,
        "question",
        side_effect=AssertionError("a clean tab must not ask"),
    ):
        window._reload_current()
    assert tab.path == doc


def test_close_current_tab_with_no_tab_is_a_noop(window, monkeypatch):
    monkeypatch.setattr(window.tabs, "currentIndex", lambda: -1)
    window._close_current_tab()
    assert window.tabs.count() == 1


def test_window_without_a_branding_pixmap_keeps_the_default_icon(
    qapp, monkeypatch
):
    from PySide6.QtGui import QPixmap

    monkeypatch.setattr(app_mod, "QSettings", _ScratchSettings)
    monkeypatch.setattr(
        app_mod, "_load_branding_pixmap", lambda name: QPixmap()
    )
    win = MarkdownWindow()
    try:
        assert win.tabs.count() == 1
    finally:
        _teardown_window(win, qapp)


def test_run_gui_without_a_branding_pixmap_sets_no_icon(monkeypatch):
    from PySide6.QtGui import QPixmap

    icons: list[object] = []

    class _FakeApp:
        def __init__(self, argv):
            pass

        def setWindowIcon(self, icon):  # noqa: N802 - Qt API name
            icons.append(icon)

        def setStyleSheet(self, sheet):  # noqa: N802 - Qt API name
            pass

        def exec(self):
            return 7

    class _FakeWindow:
        def show(self):
            pass

    monkeypatch.setattr(app_mod, "QApplication", _FakeApp)
    monkeypatch.setattr(app_mod, "MarkdownWindow", _FakeWindow)
    monkeypatch.setattr(
        app_mod, "_load_branding_pixmap", lambda name: QPixmap()
    )
    assert app_mod._run_gui([]) == 7
    assert icons == []


def test_the_spanish_manual_keeps_the_english_screenshot_without_a_variant(
    monkeypatch,
):
    real_files = importlib.resources.files

    class _Entry:
        def __init__(self, name):
            self._name = name

        def is_file(self):
            return False

        def __str__(self):
            return self._name

    class _Root:
        def joinpath(self, name):
            return _Entry(name)

    def _files(package):
        if package == "epy_reports._config._media":
            return _Root()
        return real_files(package)

    monkeypatch.setattr(importlib.resources, "files", _files)
    text = app_mod._load_manual_text("welcome_es.md")
    assert "__SHOT_EDITOR__" not in text


def test_the_module_run_as_a_script_dispatches_the_command_line(monkeypatch):
    import runpy

    monkeypatch.setattr(sys, "argv", ["epy_reports", "--help"])
    with pytest.raises(SystemExit) as raised:
        runpy.run_path(str(Path(app_mod.__file__)), run_name="__main__")
    assert raised.value.code == 0
