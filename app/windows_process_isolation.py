from __future__ import annotations

import subprocess
from typing import Any

# WinBase.h process-creation flags. Keeping managed child processes in their
# own hidden process group prevents unrelated console lifecycle/control events
# from propagating to them. The flags are shared by QProcess and subprocess
# call sites so the isolation contract applies app-wide rather than only to the
# interactive command runner.
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000
WINDOWS_PROCESS_ISOLATION_FLAGS = CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW


def configure_windows_process_isolation(process: object, *, enabled: bool) -> bool:
    """Attach the common Windows isolation flags to a QProcess instance.

    The loose object contract keeps the helper unit-testable on non-Windows
    build hosts. It returns ``False`` when the Qt binding does not expose the
    Windows process-arguments hook.
    """

    if not enabled:
        return False

    setter = getattr(process, "setCreateProcessArgumentsModifier", None)
    if not callable(setter):
        return False

    def apply_isolation(arguments: Any) -> None:
        arguments.flags |= WINDOWS_PROCESS_ISOLATION_FLAGS

    setter(apply_isolation)
    return True


def hidden_subprocess_kwargs(*, enabled: bool) -> dict[str, Any]:
    """Return the shared hidden/isolation settings for subprocess calls.

    Callers pass their platform decision explicitly, which keeps this helper
    deterministic in tests. On Windows every managed background/capture child
    receives the same process-group isolation as the QProcess command runner.
    Intentional user-facing GUI tools and terminals do not use this helper.
    """

    if not enabled:
        return {}

    kwargs: dict[str, Any] = {"creationflags": WINDOWS_PROCESS_ISOLATION_FLAGS}
    startupinfo_cls = getattr(subprocess, "STARTUPINFO", None)
    if startupinfo_cls is not None:
        startupinfo = startupinfo_cls()
        startupinfo.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 0)
        startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
        kwargs["startupinfo"] = startupinfo
    return kwargs
