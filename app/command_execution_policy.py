from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

_UPDATE_RESET_COMMAND_IDS = frozenset({"update_reset", "update_repair_sequence"})
_NET_STOP_PREFIX = "net stop "
_NET_START_PREFIX = "net start "
_CONFIRMATION_RE = re.compile(
    r"\(\s*([^\W\d_])\s*/\s*([^\W\d_])\s*\)\s*\[\s*([^\]]+)\s*\]\s*:?\s*$",
    re.IGNORECASE | re.UNICODE,
)
_AFFIRMATIVE_BY_LANGUAGE = {
    "de": "J",
    "en": "Y",
    "fr": "O",
    "es": "S",
    "it": "S",
    "pt": "S",
}


_UPDATE_CACHE_RENAME_PATHS = {
    r"ren c:\windows\softwaredistribution softwaredistribution.old": (
        r"C:\Windows\SoftwareDistribution",
        r"C:\Windows\SoftwareDistribution.old",
    ),
    r"ren c:\windows\system32\catroot2 catroot2.old": (
        r"C:\Windows\System32\catroot2",
        r"C:\Windows\System32\catroot2.old",
    ),
}


@dataclass(frozen=True, slots=True)
class UpdateCacheRenameDecision:
    action: str
    source: str
    target: str


def update_cache_rename_decision(
    command_id: str,
    command: str,
    *,
    path_exists: Callable[[str], bool] | None = None,
) -> UpdateCacheRenameDecision | None:
    """Classify the two static Windows Update cache rename steps.

    The catalog commands and their order stay unchanged. The runner uses this
    guard immediately before the matching ``ren`` command so an already
    completed reset is an idempotent no-op while an existing ``.old`` target is
    never deleted or overwritten.

    Actions:
    * ``run``: source exists, target does not -> execute the catalog command.
    * ``noop``: source is absent, target exists -> reset was already performed.
    * ``rotate``: source and target both exist -> preserve the existing target by
      rotating it to a unique timestamped sibling before the catalog rename runs.
    * ``missing``: neither path exists -> unusual state, do not fabricate data.
    """
    if command_id not in _UPDATE_RESET_COMMAND_IDS:
        return None
    paths = _UPDATE_CACHE_RENAME_PATHS.get((command or "").strip().lower())
    if paths is None:
        return None
    exists = path_exists or os.path.exists
    source, target = paths
    source_exists = bool(exists(source))
    target_exists = bool(exists(target))
    if source_exists and not target_exists:
        action = "run"
    elif not source_exists and target_exists:
        action = "noop"
    elif source_exists and target_exists:
        action = "rotate"
    else:
        action = "missing"
    return UpdateCacheRenameDecision(action=action, source=source, target=target)


def update_cache_rotation_target(
    target: str,
    *,
    timestamp: str | None = None,
    path_exists: Callable[[str], bool] | None = None,
) -> str:
    """Return a unique, non-destructive archive name for an existing ``.old`` target.

    The first candidate is ``<target>.YYYYMMDD-HHMMSS``. If that name already
    exists, ``-01``, ``-02`` ... are appended. Nothing is deleted or overwritten.
    """
    exists = path_exists or os.path.exists
    stamp = (timestamp or datetime.now().strftime("%Y%m%d-%H%M%S")).strip()
    if not stamp:
        raise ValueError("timestamp must not be empty")
    base = f"{target}.{stamp}"
    candidate = base
    suffix = 1
    while exists(candidate):
        candidate = f"{base}-{suffix:02d}"
        suffix += 1
    return candidate


def rotate_update_cache_backup(
    decision: UpdateCacheRenameDecision,
    *,
    timestamp: str | None = None,
    path_exists: Callable[[str], bool] | None = None,
    rename_path: Callable[[str, str], object] | None = None,
) -> str:
    """Rotate an existing cache backup without deleting or overwriting it.

    This helper is intentionally limited to a decision already classified as
    ``rotate``. The caller runs the unchanged catalog ``ren ... .old`` command
    only after this move succeeds.
    """
    if decision.action != "rotate":
        raise ValueError("cache backup rotation requires a rotate decision")
    archive = update_cache_rotation_target(
        decision.target, timestamp=timestamp, path_exists=path_exists
    )
    renamer = rename_path or os.rename
    renamer(decision.target, archive)
    return archive


def update_reset_preemptive_confirmation_response(
    command_id: str, command: str, windows_ui_locale: str | None
) -> str | None:
    """Return a safe pre-seeded affirmative response for known NET STOP workflows.

    ``net.exe`` may buffer its dependency prompt when stdout/stderr are redirected
    through a GUI process. Waiting for the visible prompt can therefore be too
    late: by the time Qt receives the prompt, ``net.exe`` may already have seen
    EOF/no input and exited. For the two static update-reset workflows we can
    safely queue the localized affirmative letter immediately after process
    start. The byte waits in the child's stdin pipe until ``net.exe`` requests
    confirmation. Commands outside the controlled reset workflows never receive
    synthetic input.

    The mapping is deliberately limited to the six Windows UI languages shipped
    by Toolkit Pro. Unknown locales fall back to the prompt-driven parser below.
    """
    if command_id not in _UPDATE_RESET_COMMAND_IDS:
        return None
    if not (command or "").strip().lower().startswith(_NET_STOP_PREFIX):
        return None
    locale_name = (windows_ui_locale or "").strip().lower().replace("_", "-")
    language = locale_name.split("-", 1)[0]
    return _AFFIRMATIVE_BY_LANGUAGE.get(language)



def update_reset_preemptive_confirmation_payload(
    command_id: str, command: str, windows_ui_locale: str | None, encoding: str
) -> bytes | None:
    response = update_reset_preemptive_confirmation_response(command_id, command, windows_ui_locale)
    if not response:
        return None
    return (response + "\r\n").encode(encoding or "utf-8", errors="replace")


def update_reset_confirmation_response(command_id: str, command: str, output_tail: str) -> str | None:
    """Return the localized affirmative letter for a NET STOP dependency prompt.

    The repair command catalog remains unchanged. Some Windows installations
    ask interactively before stopping services that depend on the requested
    service. The prompt itself exposes the localized yes/no letters, e.g.
    ``(J/N) [N]:`` or ``(Y/N) [N]:``. Only the two predefined update-reset
    workflows and only ``net stop`` commands are eligible for this response.
    """
    if command_id not in _UPDATE_RESET_COMMAND_IDS:
        return None
    if not (command or "").strip().lower().startswith(_NET_STOP_PREFIX):
        return None
    match = _CONFIRMATION_RE.search((output_tail or "").strip())
    if match is None:
        return None
    return match.group(1)


def command_step_succeeded(command: str, exit_code: int, output: str) -> bool:
    """Interpret a single captured command result conservatively.

    ``net stop``/``net start`` use exit code 2 both for useful no-op states and
    for other failures. NET HELPMSG numbers are language-independent enough for
    the two intended no-op cases:

    * 3521: service has not been started -> desired state for ``net stop``
    * 2182: requested service has already been started -> desired state for ``net start``
    """
    code = int(exit_code)
    if code == 0:
        return True

    normalized_command = (command or "").strip().lower()
    normalized_output = (output or "").replace("\x00", "").lower()
    if code == 2 and normalized_command.startswith(_NET_STOP_PREFIX) and re.search(r"\bnet\s+helpmsg\s+3521\b", normalized_output):
        return True
    if code == 2 and normalized_command.startswith(_NET_START_PREFIX) and re.search(r"\bnet\s+helpmsg\s+2182\b", normalized_output):
        return True
    return False


def aggregate_command_exit_code(current_code: int, command: str, exit_code: int, output: str) -> int:
    """Keep real failures visible across a multi-command workflow.

    Later successful steps must never erase an earlier failed step. A crash or
    explicit runner failure (negative exit code) has priority over a prior
    positive failure code. Semantically successful service no-ops do not make
    the aggregate fail. Success-with-reboot codes remain visible, but must not
    mask a real failure in a subsequent step.
    """
    if command_step_succeeded(command, exit_code, output):
        return int(current_code)

    code = int(exit_code)
    current = int(current_code)
    if code < 0:
        return code
    if current == 0 or (current in (3010, 1641) and code not in (3010, 1641)):
        return code
    return current
