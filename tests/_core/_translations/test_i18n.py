"""Tests for ``epy_reports._core._translations``."""

from __future__ import annotations

import re
from importlib.resources import files

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from epy_reports._core import _translations as i18n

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


@pytest.fixture(autouse=True)
def _restore_language():
    """Ensure each test starts and ends in English."""
    i18n.set_language("en")
    yield
    i18n.set_language("en")


# ---------------------------------------------------------------------------
# tr / set_language / current_language
# ---------------------------------------------------------------------------


def test_tr_identity_in_english():
    """In English, tr is the identity function."""
    assert i18n.tr("Save") == "Save"


def test_dead_widget_observer_dropped_on_language_switch():
    """An observer whose Qt object died is removed instead of raising.

    Windows register relabel callbacks but nothing unregisters them on
    destruction; the registry must self-heal on the shiboken
    'already deleted' failure and keep notifying the healthy observers.
    """
    calls = []

    def dead_observer():
        raise RuntimeError(
            "libshiboken: Internal C++ object (QAction) already deleted."
        )

    def live_observer():
        calls.append(i18n.current_language())

    i18n.TRANSLATOR.observers.append(dead_observer)
    i18n.TRANSLATOR.observers.append(live_observer)
    try:
        i18n.set_language("es")
        assert dead_observer not in i18n.TRANSLATOR.observers
        assert calls == ["es"]
        i18n.set_language("en")
        assert calls == ["es", "en"]
    finally:
        for cb in (dead_observer, live_observer):
            if cb in i18n.TRANSLATOR.observers:
                i18n.TRANSLATOR.observers.remove(cb)


def test_other_runtime_errors_still_propagate():
    """Only the shiboken already-deleted failure is absorbed."""

    def broken_observer():
        raise RuntimeError("boom")

    i18n.TRANSLATOR.observers.append(broken_observer)
    try:
        with pytest.raises(RuntimeError, match="boom"):
            i18n.set_language("es")
        assert broken_observer in i18n.TRANSLATOR.observers
    finally:
        i18n.TRANSLATOR.observers.remove(broken_observer)
        i18n.set_language("en")


def test_tr_translates_in_spanish():
    """In Spanish, known keys are translated."""
    i18n.set_language("es")
    assert i18n.tr("Save") == "Guardar"


def test_tr_unknown_key_falls_back():
    """An unknown key passes through unchanged in Spanish."""
    i18n.set_language("es")
    assert i18n.tr("Totally unknown phrase") == "Totally unknown phrase"


def test_current_language_reflects_switch():
    """``current_language`` reports the active code."""
    i18n.set_language("es")
    assert i18n.current_language() == "es"


def test_set_language_ignores_unknown_code():
    """An unsupported code is a no-op."""
    i18n.set_language("fr")
    assert i18n.current_language() == "en"


def test_set_language_same_code_is_noop():
    """Setting the already-active language does not fire observers."""
    fired: list[int] = []
    i18n.on_language_changed(lambda: fired.append(1))
    i18n.set_language("en")  # already en
    assert fired == []


# ---------------------------------------------------------------------------
# observers
# ---------------------------------------------------------------------------


def test_observer_fires_on_change():
    """A registered observer runs when the language changes."""
    fired: list[str] = []
    i18n.on_language_changed(lambda: fired.append(i18n.current_language()))
    i18n.set_language("es")
    assert fired == ["es"]


# ---------------------------------------------------------------------------
# translate_widget
# ---------------------------------------------------------------------------


def test_translate_widget_noop_in_english(qapp):
    """In English the widget tree is untouched."""
    w = QWidget()
    lbl = QLabel("Save", w)
    i18n.translate_widget(w)
    assert lbl.text() == "Save"


def test_translate_widget_relabels_children(qapp):
    """In Spanish, labels / buttons / group titles / placeholders change."""
    i18n.set_language("es")
    w = QWidget()
    w.setWindowTitle("Document properties")
    layout = QVBoxLayout(w)
    label = QLabel("Title:", w)
    button = QPushButton("Cancel", w)
    box = QGroupBox("Footer", w)
    edit = QLineEdit(w)
    edit.setPlaceholderText("Figure caption")
    for child in (label, button, box, edit):
        layout.addWidget(child)

    i18n.translate_widget(w)

    assert w.windowTitle() == "Propiedades del documento"
    assert label.text() == "Título:"
    assert button.text() == "Cancelar"
    assert box.title() == "Pie de página"
    assert edit.placeholderText() == "Título de la figura"


def test_translate_widget_relabels_plain_text_edit_placeholder(qapp):
    """A QPlainTextEdit's placeholder text is translated too.

    The markdown editor pane uses QPlainTextEdit (not QLineEdit) for its
    placeholder, so translate_widget must walk that widget class as well.
    """
    i18n.set_language("es")
    w = QWidget()
    layout = QVBoxLayout(w)
    area = QPlainTextEdit(w)
    area.setPlaceholderText(
        "Type Markdown here. Preview updates on the right."
    )
    layout.addWidget(area)

    i18n.translate_widget(w)

    assert area.placeholderText() == i18n._ES[
        "Type Markdown here. Preview updates on the right."
    ]


def test_translate_widget_leaves_empty_plain_text_placeholder_alone(qapp):
    """A QPlainTextEdit with no placeholder text is skipped, not crashed on."""
    i18n.set_language("es")
    w = QWidget()
    area = QPlainTextEdit(w)
    assert area.placeholderText() == ""

    i18n.translate_widget(w)  # must not raise

    assert area.placeholderText() == ""


def test_new_spanish_ui_keys_are_present_and_translated():
    """UI strings newly wired to ``tr`` have real Spanish translations.

    A missing key (or one that maps to itself) would silently fall back
    to English, so a Spanish reader would still see English in that menu,
    dialog or status bar.
    """
    keys = [
        "Choose identity…",
        "Choose page format…",
        "Appearance",
        "Page format: {name}",
        "Design block…",
        "Disclosure",
        "Document properties updated",
        "Unsaved changes",
        "Requires the epy-docs package",
        "Discard unsaved changes and reload from disk?",
        "Exporting PDF...",
        "Exporting via epy_docs…",
        "Manual unavailable",
        "The document must be saved before exporting via epy_docs. Save now?",
        "Export DOCX failed",
        "Export HTML failed",
        "Design block",
        "Choose a design block:",
        "Logo:",
        "Type Markdown here. Preview updates on the right.",
        "Cross-reference",
        (
            "Nothing to cite yet. Add a figure / table / equation / "
            "section heading, or link a bibliography (.bib)."
        ),
        "Identities",
        "Page formats",
        "Choose an identity:",
        "Choose a page format:",
    ]
    for key in keys:
        assert key in i18n._ES
        assert i18n._ES[key] != key


# Owner rule: no spelling mistakes in any UI string, accents included.
# These are unaccented spellings of Spanish words that need an accent.
_UNACCENTED_FORMS = frozenset(
    {
        "ademas", "analisis", "analitico", "angulo", "ano", "anos",
        "aplicacion", "aqui", "articulo", "atras", "basico",
        "calculo", "capitulo", "capitulos", "codigo", "composicion",
        "configuracion", "contrasena", "creacion", "decision",
        "declaracion", "descripcion", "dialogo", "dialogos", "dias",
        "disenar", "diseno", "disenos", "ecuacion", "edicion",
        "ejecucion", "espanol", "exportacion", "facil", "formula",
        "funcion", "grafico", "graficos", "guia", "indice",
        "informacion", "ingenieria", "margenes", "maximo", "metodo",
        "metrica", "metricas", "minimo", "numero", "opcion",
        "operacion", "paginas", "practico", "presentacion",
        "produccion", "publicacion", "raiz", "rapido", "relacion",
        "revision", "seccion", "seleccion", "simbolo", "solucion",
        "tamano", "tambien", "tecnica", "tecnico", "titulo",
        "titulos", "ultima", "ultimo", "util", "vacio", "validacion",
        "version",
    }
)  # fmt: skip
_PLACEHOLDER = re.compile(r"\{[^}]*\}")
_WORD = re.compile(r"[^\W\d_]+")
_LOST_ACCENT = re.compile(r"[A-Za-z]\?[A-Za-z]|\ufffd")


def _orthography_offenders(text: str) -> list[str]:
    """Return the unaccented forms (or lost-accent marks) found in ``text``."""
    found = sorted(
        {w.lower() for w in _WORD.findall(_PLACEHOLDER.sub(" ", text))}
        & _UNACCENTED_FORMS
    )
    if _LOST_ACCENT.search(text):
        found.append("?")
    return found


def test_spanish_catalogue_has_no_unaccented_forms() -> None:
    offenders = {
        key: bad
        for key, value in i18n._ES.items()
        if isinstance(value, str) and (bad := _orthography_offenders(value))
    }
    assert offenders == {}


def test_spanish_templates_have_no_unaccented_forms() -> None:
    folder = files("epy_reports") / "_config" / "_templates"
    offenders = {
        entry.name: bad
        for entry in folder.iterdir()
        if "_es" in entry.name and entry.name.endswith((".md", ".json"))
        if (bad := _orthography_offenders(entry.read_text(encoding="utf-8")))
    }
    assert offenders == {}

