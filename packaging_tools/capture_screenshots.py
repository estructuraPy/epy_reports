"""Refresh the epy_reports screenshots (editor and theme editor, en and es).

Renders the real Fluent-styled main window with a representative document
and the shared theme editor, so the bundled manual shows the current UI. Run it on the native platform
(the offscreen Qt plugin renders empty-font tofu on Windows)::

    python packaging_tools/capture_screenshots.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
os.environ.setdefault("QT_SCALE_FACTOR", "2")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu"
)

# Repo root: one level above this file (packaging_tools -> root).
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from epy_export.epy_suite_connect import pin_system_icu  # noqa: E402

pin_system_icu()

from epy_export.epy_suite_connect import ThemeEditorDialog  # noqa: E402
from PySide6.QtCore import (  # noqa: E402
    QElapsedTimer,
    QEventLoop,
    Qt,
    QTimer,
)
from PySide6.QtWidgets import QApplication  # noqa: E402

from epy_reports._core import _translations as i18n  # noqa: E402
from epy_reports._core._exporters import _themes as themes  # noqa: E402
from epy_reports._core._exporters._theme_store import (  # noqa: E402
    ReportsThemeStore,
)
from epy_reports._core._utils._design import document_css  # noqa: E402
from epy_reports._design._widgets.app import MarkdownWindow  # noqa: E402

OUT = ROOT / "src" / "epy_reports" / "_config" / "_media"

DEMO_DOC = """\
---
title: Structural design report
author: Ing. Angel Navarro-Mora M.Sc.
lang: en
---

# Materials

The characteristic strengths used throughout this report:

:::: {.stats}
::: {.stat}
**28 MPa**

[concrete f'c]{.stat-label}
:::
::: {.stat}
**420 MPa**

[steel fy]{.stat-label}
:::
::::

# Workflow

```mermaid
flowchart LR
    A[Load] --> B[Analyse]
    B --> C[Design]
```
"""


def pump(app: QApplication, ms: int) -> None:
    """Spin the event loop so async painting/rendering settles."""
    timer = QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)


def grab(app: QApplication, win: MarkdownWindow, name: str) -> None:
    """Save a grab of the laid-out (but hidden) main window."""
    pix = win.grab()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    pix.save(str(path))
    print(f"  {name:16s} {pix.width()}x{pix.height()}  "
          f"{path.stat().st_size:,} B")


def grab_theme_editor(
    app: QApplication, win: MarkdownWindow, name: str, language: str
) -> None:
    """Save a grab of the shared theme editor over this app's own store."""
    dialog = ThemeEditorDialog(
        win,
        base_theme_id=themes.first_id(),
        language=language,
        store=ReportsThemeStore(lambda: win._page_format),
    )
    dialog.setModal(False)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.show()
    pump(app, 400)
    pix = dialog.grab()
    path = OUT / name
    pix.save(str(path))
    print(f"  {name:16s} {pix.width()}x{pix.height()}  "
          f"{path.stat().st_size:,} B")
    dialog.close()
    dialog.deleteLater()
    pump(app, 50)


def main(identity_id: str | None = None) -> int:
    """Boot the window off-screen and refresh the editor screenshots.

    Args:
        identity_id: The identity to photograph; ``None`` takes the first
            one ePy Docs publishes.
    """
    instance = QApplication.instance()
    if isinstance(instance, QApplication):
        app = instance
    else:
        app = QApplication(sys.argv)
    theme = themes.get(themes.first_id() if identity_id is None else identity_id)
    themes.apply_palette(app, theme)
    app.setStyleSheet(themes.qss_for(theme))

    win = MarkdownWindow()
    win.resize(1280, 800)
    win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    tab = win._current_tab()
    if tab is not None:
        tab.set_initial_text(DEMO_DOC, path=None)
        tab.set_theme_css(document_css(theme))
    win.show()
    # The window restores the user's saved UI language from QSettings; force
    # English for the canonical shot before switching to Spanish.
    i18n.set_language("en")
    pump(app, 4000)

    print("English:")
    grab(app, win, "editor.png")
    grab_theme_editor(app, win, "dlg_theme.png", "en")
    print("Spanish:")
    i18n.set_language("es")
    pump(app, 400)
    grab(app, win, "editor_es.png")
    grab_theme_editor(app, win, "dlg_theme_es.png", "es")

    QTimer.singleShot(0, app.quit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
