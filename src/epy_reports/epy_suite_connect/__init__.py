"""The single contract with ePy Studio and the sibling libraries.

This package speaks to the LAUNCHER and to the other LIBRARIES: it is
the one boundary an application carries. Where ``epy_studio``'s own
``apps.epyson`` says WHICH applications a bundle carries, this package
says, from the application's own side, HOW it connects to Studio --
which document types it claims, which entry point it opens with, and what
hint it wants on launch.

Studio reads nothing here at run time yet; ``apps.epyson`` remains the
single source of the application list. This package is the contract every
sibling now carries, so the knowledge stops living only in the launcher's
catalog, and ``epy_suite_connect.manifest()`` is the one place an
application states its own Studio identity.

Nothing here imports Qt: registration runs on a machine where nothing
needs a display, before any toolkit loads.
"""

from __future__ import annotations

from epy_reports.epy_suite_connect._studio._entry_points import (
    __getattr__ as __getattr__,  # lazy ``Report``
)
from epy_reports.epy_suite_connect._studio._manifest import (
    StudioManifest,
    manifest,
)
from epy_reports.epy_suite_connect._studio._registration import (
    launch_hint,
    register,
    unregister,
)

__all__ = [
    "Report",  # pyright: ignore[reportUnsupportedDunderAll]  # PEP 562 lazy name served by __getattr__, a dynamic boundary
    "version_diff",
    "content",
    "diff",
    "restore",
    "versions",
    "StudioManifest",
    "launch_hint",
    "manifest",
    "register",
    "unregister",
]
from ._studio import content, diff, restore, version_diff, versions
