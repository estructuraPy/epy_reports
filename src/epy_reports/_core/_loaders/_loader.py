"""Canonical ``.epyson`` loader for epy_reports's bundled theme assets.

Every raw read of a user-saved theme
``.epyson`` file goes through this module -- no other module should
hand-build a ``Path``/``importlib.resources`` lookup and call
``json.load``/``read_text`` directly for these assets. Business logic
(Theme construction, color math, Qt styling) lives in
``epy_reports._core._export._epyson``, which consumes these loaders.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _emit(value: Any, level: int) -> str:
    """Serialize ``value`` indented, keeping each leaf object on one line.

    A leaf object holds only scalars, so it is written inline; any object
    that holds another object is expanded, one member per line.
    """
    if not isinstance(value, dict) or not any(
        isinstance(item, dict | list) for item in value.values()
    ):
        return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
    pad = "  " * (level + 1)
    members = [
        f"{pad}{json.dumps(key, ensure_ascii=False)}: "
        f"{_emit(item, level + 1)}"
        for key, item in value.items()
    ]
    return "{\n" + ",\n".join(members) + "\n" + "  " * level + "}"


def write_user_theme_json(path: Path, payload: dict[str, Any]) -> None:
    """Serialize ``payload`` as JSON, leaf objects inline, to ``path``."""
    path.write_text(_emit(payload, 0) + "\n", encoding="utf-8")


def list_user_theme_files(directory: Path) -> list[Path]:
    """Return user theme ``.epyson`` file paths under ``directory``.

    Returns an empty list (not an error) when ``directory`` does not
    exist yet -- "no user themes saved" is a genuinely optional state,
    unlike a missing bundled asset.
    """
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.epyson"))
