from __future__ import annotations

from .recovery_log import note as _note_fallback
from dataclasses import dataclass
import platform
import subprocess
from typing import Any

from .admin_tools import is_admin, is_windows
from .command_catalog import CommandSpec
from .localization import DEFAULT_LANGUAGE, Translator, normalize_language
from .windows_process_isolation import hidden_subprocess_kwargs


@dataclass(frozen=True)
class RestorePointResult:
    attempted: bool
    success: bool
    title: str
    message: str
    details: str = ""


def should_offer_restore_point(spec: CommandSpec) -> bool:
    """Return True only for commands where a restore point is genuinely useful.

    The app used to ask too often for medium-risk utility actions. Restore
    points are now limited to real system-changing repair commands. Quick
    launchers, winget listing/updates, shutdown/restart and Explorer restart do
    not trigger this prompt.
    """
    if spec.id.startswith("quick_"):
        return False
    recommended_ids = {
        "dism_restorehealth",
        "component_cleanup",
        "sfc_scannow",
        "standard_repair_sequence",
        "chkdsk_f_terminal",
        "chkdsk_r_terminal",
        "update_reset",
        "update_repair_sequence",
        "store_reset_package",
        "apps_register_all",
        "system_reset",
    }
    return spec.id in recommended_ids


def _translator_from(value: Any = None) -> Any:
    if value is not None and hasattr(value, "text"):
        return value
    try:
        return Translator(normalize_language(value or DEFAULT_LANGUAGE))
    except Exception:
        return None


def _t(translator: Any, key: str, default: str = "", **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return str(translator.text(key, default, **values))
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else (default or key)
    except Exception:
        return default or key


def restore_point_supported_note(translator: Any = None) -> str | None:
    tr = _translator_from(translator)
    if not is_windows():
        return _t(tr, "restore.result.windows_only", "Wiederherstellungspunkte sind nur unter Windows verfügbar.")
    if not is_admin():
        return _t(tr, "restore.result.admin_required", "Für das Erstellen eines Wiederherstellungspunkts sind Administratorrechte erforderlich.")
    return None


def create_restore_point(description: str, timeout_seconds: int = 120, translator: Any = None) -> RestorePointResult:
    """Create a Windows restore point using Checkpoint-Computer.

    This intentionally uses Windows PowerShell because Checkpoint-Computer is a
    built-in administrative cmdlet. It may still fail if System Protection is
    disabled, restore point frequency throttling applies, or the system policy
    blocks restore points. Those cases are reported, not hidden.
    """
    tr = _translator_from(translator)
    unsupported = restore_point_supported_note(tr)
    if unsupported:
        return RestorePointResult(False, False, _t(tr, "restore.result.unavailable", "Nicht verfügbar"), unsupported)

    from .powershell_literals import single_quoted
    safe_description = single_quoted((description or "Sioni Windows Toolkit Pro")[:80])
    ps_command = (
        "Checkpoint-Computer "
        f"-Description {safe_description} "
        "-RestorePointType 'MODIFY_SETTINGS'"
    )
    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        ps_command,
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            **hidden_subprocess_kwargs(enabled=platform.system().lower() == "windows"),
        )
    except subprocess.TimeoutExpired:
        return RestorePointResult(
            True,
            False,
            _t(tr, "restore.result.timeout_title", "Zeitüberschreitung"),
            _t(tr, "restore.result.timeout_message", "Der Wiederherstellungspunkt konnte innerhalb der vorgesehenen Zeit nicht erstellt werden."),
            _t(tr, "restore.result.timeout_detail", "Timeout beim Aufruf von Checkpoint-Computer."),
        )
    except Exception as exc:
        return RestorePointResult(
            True,
            False,
            _t(tr, "restore.result.error_title", "Fehler"),
            _t(tr, "restore.result.error_message", "Der Wiederherstellungspunkt konnte nicht erstellt werden."),
            str(exc),
        )

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    details = "\n".join(part for part in (stdout, stderr) if part)
    if proc.returncode == 0:
        return RestorePointResult(
            True,
            True,
            _t(tr, "restore.result.created_title", "Erstellt"),
            _t(tr, "restore.result.created_message", "Wiederherstellungspunkt wurde erfolgreich angefordert."),
            details,
        )

    msg = _t(tr, "restore.result.error_message", "Der Wiederherstellungspunkt konnte nicht erstellt werden.")
    lower = details.lower()
    if "system protection" in lower or "computerschutz" in lower or "systemschutz" in lower:
        msg += " " + _t(tr, "restore.result.system_protection_reason", "Möglicher Grund: Systemschutz/Computerschutz ist deaktiviert.")
    elif "frequency" in lower or "häufigkeit" in lower or "24" in lower:
        msg += " " + _t(tr, "restore.result.frequency_reason", "Möglicher Grund: Windows begrenzt Wiederherstellungspunkte zeitlich.")
    return RestorePointResult(True, False, _t(tr, "restore.result.error_code", "Fehler {code}", code=proc.returncode), msg, details)
