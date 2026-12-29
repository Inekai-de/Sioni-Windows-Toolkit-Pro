from __future__ import annotations

from .recovery_log import note as _note_fallback
from dataclasses import dataclass
from pathlib import Path
import html
import os
import shutil
import socket
import subprocess
from typing import Any

from .admin_tools import is_admin, is_windows
from .command_catalog import CommandSpec
from .winget_prerequisite import WINGET_COMMAND_IDS, winget_executable
from .console_encoding import decode_console_output
from .windows_process_isolation import hidden_subprocess_kwargs
from .os_compat import (
    STATUS_FULL,
    STATUS_PARTIAL,
    STATUS_UNSUPPORTED,
    STATUS_WINRE,
    WindowsProfile,
    compatibility_for,
    short_status,
)


def _t(translator: Any | None, key: str, default: str = "", **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return str(translator.text(key, default, **values))
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else (default or key)
    except Exception:
        return default or key


DISK_CATEGORY = _t(None, "category.disk", "Datenträger")
BOOT_RECOVERY_CATEGORY = _t(None, "category.boot_recovery", "Boot & Wiederherstellung")


def _localize_recommendation(text: str, translator: Any | None = None) -> str:
    mapping = {
        "Nicht starten, bevor die kritischen Punkte geklärt sind.": "preflight.recommendation.do_not_start",
        "Start nur bewusst fortsetzen. Hinweise vorher prüfen.": "preflight.recommendation.continue_carefully",
        "Preflight ohne kritische Auffälligkeiten.": "preflight.recommendation.no_critical_findings",
    }
    key = mapping.get(str(text or ""))
    return _t(translator, key, text) if key else str(text or "")


def _localize_detail_text(text: str, translator: Any | None = None) -> str:
    mapping = {
        "Die App läuft mit Administratorrechten.": "preflight.detail.admin_ok",
        "Dieser Befehl braucht Administratorrechte. Starte die App als Administrator.": "preflight.detail.admin_missing",
        "Administratorrechte sind nur unter Windows sinnvoll prüfbar.": "preflight.detail.admin_windows_only",
        "Dieser Eintrag benötigt laut Katalog keine Administratorrechte.": "preflight.detail.admin_not_required",
        "Für das erkannte Windows passend.": "preflight.detail.compat_ok",
        "Für dieses Windows nicht geeignet.": "preflight.detail.compat_unsupported",
        "Nur eingeschränkt bzw. in Recovery-Szenarien verwenden.": "preflight.detail.compat_limited",
        "Kompatibilität unklar.": "preflight.detail.compat_unknown",
        "App-Laufzeit für dieses Windows grundsätzlich passend.": "preflight.detail.runtime_ok",
        "Diese App-Linie ist primär für Windows 10/11 gedacht.": "preflight.detail.runtime_windows_10_11",
        "Für DISM/Update-/Store-Reparaturen scheint eine Verbindung erreichbar zu sein.": "preflight.detail.internet_required_ok",
        "Internet konnte nicht erreicht werden. DISM/Store/Update-Reparaturen können dadurch fehlschlagen.": "preflight.detail.internet_required_unreachable",
        "Internetstatus konnte nicht eindeutig geprüft werden.": "preflight.detail.internet_required_unknown",
        "Keine aktiven Energieanforderungen erkannt.": "preflight.detail.no_power_requests_short",
        "Aktive Energieanforderungen können Standby/Energiesparen verhindern.": "preflight.detail.power_requests_may_block_sleep",
        "Ausgabe von powercfg /requests sollte bei Energie-/Standby-Problemen geprüft werden.": "preflight.detail.power_requests_energy_review",
        "BitLocker-Schutz für C: scheint nicht aktiv zu sein.": "preflight.detail.bitlocker_inactive_c",
        "BitLocker-Status nicht eindeutig.": "preflight.detail.bitlocker_unclear",
        "Wiederherstellungspunkte/Computerschutz scheinen grundsätzlich verfügbar zu sein.": "preflight.detail.restore_points_seem_available",
        "Computerschutz/Systemschutz wirkt deaktiviert oder nicht nutzbar. Wiederherstellungspunkte können fehlschlagen.": "preflight.detail.system_protection_problem",
        "Vor mittleren/hohen Reparaturen ist ein Wiederherstellungspunkt oder Backup sinnvoll. Die App kann dies je nach Einstellung automatisch oder per Nachfrage anstoßen.": "preflight.detail.restore_point_recommended",
    }
    key = mapping.get(str(text or ""))
    return _t(translator, key, text) if key else str(text or "")


def _localize_report_item(item: PreflightItem, translator: Any | None = None) -> tuple[str, str, str]:
    name_keys = {
        "Administratorrechte": "check.admin_rights",
        "Windows-Kompatibilität": "check.windows_compatibility",
        "App-Laufzeit": "check.app_runtime",
        "Freier Speicherplatz": "check.free_space",
        "Internetverbindung": "check.internet_connection",
        "Stromversorgung": "check.power_source",
        "Update-/Systemdienste": "check.update_system_services",
        "Update-Richtlinien": "check.update_policies",
        "Ausstehender Neustart": "check.pending_reboot",
        "Dirty Bit C:": "check.dirty_bit_c",
        "Energieanforderungen": "check.power_requests",
        "BitLocker / Laufwerksschutz": "check.bitlocker_drive_protection",
        "Computerschutz / Wiederherstellung": "check.system_protection_restore",
        "Wiederherstellungspunkt": "check.restore_point",
    }
    status_keys = {
        "OK": "status.ok",
        "Fehler": "status.error",
        "Warnung": "status.warning",
        "Hinweis": "status.info",
        "Ja": "status.yes",
        "Nein": "status.no",
        "Unklar": "status.unknown",
        "Nicht nötig": "status.not_required",
        "Fehlen": "status.missing",
        "Kritisch": "status.critical",
        "Knapp": "status.low",
        "Nicht erreichbar": "status.unreachable",
        "Desktop/Netz": "status.desktop_ac",
        "Akkubetrieb": "status.battery_power",
        "Netzbetrieb": "status.ac_power",
        "Deaktiviert": "status.disabled",
        "Teilweise unklar": "status.partly_unclear",
        "Vorhanden": "status.present",
        "Aktiv": "status.active",
        "Empfohlen": "status.recommended",
        "Problem": "status.problem",
        "Keine gefunden": "status.none_found",
    }
    name = _t(translator, name_keys.get(item.name, ""), item.name) if item.name in name_keys else item.name
    status = _t(translator, status_keys.get(item.status, ""), item.status) if item.status in status_keys else item.status
    detail = _localize_detail_text(item.detail, translator)
    return name, status, detail


@dataclass(frozen=True)
class PreflightItem:
    name: str
    status: str
    severity: str  # ok, info, warning, error
    detail: str


@dataclass(frozen=True)
class PreflightReport:
    command_title: str
    items: tuple[PreflightItem, ...]
    recommendation: str

    @property
    def has_errors(self) -> bool:
        return any(item.severity == "error" for item in self.items)

    @property
    def has_warnings(self) -> bool:
        return any(item.severity == "warning" for item in self.items)

    @property
    def should_show_before_run(self) -> bool:
        return self.has_errors or self.has_warnings


def _run_quiet(command: list[str], timeout: float = 3.0) -> str:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            timeout=timeout,
            **hidden_subprocess_kwargs(enabled=os.name == "nt"),
        )
        return decode_console_output((completed.stdout or b"") + (completed.stderr or b""))
    except Exception:
        return ""


def _run_powershell_quiet(script: str, timeout: float = 4.0) -> str:
    if not is_windows():
        return ""
    return _run_quiet([
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ], timeout=timeout)


def _free_space_c() -> tuple[int | None, str]:
    try:
        target = "C:\\" if is_windows() else str(Path.home())
        _total, _used, free = shutil.disk_usage(target)
        gb = int(free / (1024 ** 3))
        return gb, _t(None, "preflight.free_space.detail", "{gb} GB frei auf {target}", gb=gb, target=target)
    except Exception as exc:
        return None, _t(None, "preflight.free_space.failed", "Speicherplatz konnte nicht geprüft werden: {error}", error=exc)


def _internet_reachable(timeout: float = 2.0) -> bool | None:
    try:
        socket.create_connection(("www.microsoft.com", 80), timeout=timeout).close()
        return True
    except OSError:
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=timeout).close()
            return True
        except OSError:
            return False
    except Exception:
        return None


def _pending_reboot() -> tuple[bool | None, str]:
    if not is_windows():
        return None, "Nur unter Windows prüfbar."
    try:
        import winreg  # type: ignore

        hard_checks = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending", None, "CBS/RebootPending"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired", None, "Windows Update/RebootRequired"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Updates", "UpdateExeVolatile", "UpdateExeVolatile"),
        ]
        soft_checks = [
            (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager", "PendingFileRenameOperations", "PendingFileRenameOperations"),
        ]

        def has_value(value: object) -> bool:
            if value is None:
                return False
            if isinstance(value, int):
                return value != 0
            if isinstance(value, (list, tuple)):
                return any(str(v).strip() for v in value)
            return bool(str(value).strip())

        hard_hits: list[str] = []
        soft_hits: list[str] = []
        for root, key_path, value_name, label in hard_checks:
            try:
                with winreg.OpenKey(root, key_path) as key:
                    if value_name is None:
                        hard_hits.append(label)
                    else:
                        value, _typ = winreg.QueryValueEx(key, value_name)
                        if has_value(value):
                            hard_hits.append(label)
            except FileNotFoundError:
                continue
            except OSError as exc:
                return None, str(exc)
        for root, key_path, value_name, label in soft_checks:
            try:
                with winreg.OpenKey(root, key_path) as key:
                    value, _typ = winreg.QueryValueEx(key, value_name)
                    if has_value(value):
                        soft_hits.append(label)
            except FileNotFoundError:
                continue
            except OSError:
                continue

        if hard_hits:
            detail = "Belastbarer ausstehender Neustart erkannt: " + "; ".join(hard_hits[:3])
            if soft_hits:
                detail += ". Zusätzlich offene Datei-Umbenennungen vorhanden."
            return True, detail
        if soft_hits:
            return None, "Nur PendingFileRenameOperations gefunden. Das kann ein Installer-/Update-Rest sein und bedeutet nicht zwingend, dass Windows aktiv einen Neustart verlangt."
        return False, "Kein belastbarer RebootPending-Hinweis gefunden."
    except Exception as exc:
        return None, f"Neustartstatus konnte nicht geprüft werden: {exc}"



def _dirty_bit_c() -> tuple[str, str, str]:
    if not is_windows():
        return "Unklar", "info", "Nur unter Windows prüfbar."
    out = _run_quiet(["fsutil", "dirty", "query", "C:"], timeout=3.0).strip()
    low = out.lower().replace("ä", "ae")
    if not out:
        return "Unklar", "info", "fsutil lieferte keine auswertbare Ausgabe."
    if "is not dirty" in low or "nicht fehlerhaft" in low or "nicht als fehlerhaft" in low:
        return "Nein", "ok", "C: ist nicht als fehlerhaft markiert."
    if "is dirty" in low or "fehlerhaft" in low:
        return "Ja", "warning", "C: ist als fehlerhaft markiert. Vor CHKDSK-Reparaturen Backup/Neustart einplanen."
    return "Unklar", "info", out[:300]


def _update_policy_status() -> tuple[str, str, str]:
    if not is_windows():
        return "Unklar", "info", "Nur unter Windows prüfbar."
    try:
        import winreg  # type: ignore
        hits: list[str] = []
        for path in (
            r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate",
            r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU",
        ):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                    for value_name in ("WUServer", "UseWUServer", "DisableWindowsUpdateAccess", "NoAutoUpdate"):
                        try:
                            value, _ = winreg.QueryValueEx(key, value_name)
                            hits.append(f"{value_name}={value}")
                        except OSError:
                            pass
            except OSError:
                pass
        if hits:
            return "Vorhanden", "warning", "Windows-Update-/WSUS-Richtlinien erkannt: " + "; ".join(hits[:5]) + ". DISM/Update-Reparaturen können dadurch beeinflusst werden."
        return "Keine", "ok", "Keine typischen Windows-Update-/WSUS-Richtlinien gefunden."
    except Exception as exc:
        return "Unklar", "info", f"Update-Richtlinien konnten nicht geprüft werden: {exc}"


def _power_requests_status() -> tuple[str, str, str]:
    if not is_windows():
        return "Unklar", "info", "Nur unter Windows prüfbar."
    out = _run_quiet(["powercfg", "/requests"], timeout=4.0).strip()
    low = out.lower()
    if not out:
        return "Unklar", "info", "powercfg /requests lieferte keine auswertbare Ausgabe."
    if (low.count("none") >= 3 or low.count("keine") >= 3) and "system" in low:
        return "Keine", "ok", "Keine aktiven Energieanforderungen erkannt."
    if "[driver]" in low or "[process]" in low or "[service]" in low or "treiber" in low or "prozess" in low:
        return "Vorhanden", "warning", "Aktive Energieanforderungen können Standby/Energiesparen verhindern."
    return "Unklar", "info", "Ausgabe von powercfg /requests sollte bei Energie-/Standby-Problemen geprüft werden."

def _bitlocker_status() -> tuple[bool | None, str]:
    # Nutzt denselben verbesserten Mehrpfad-Check wie das Systemstatus-Dashboard.
    try:
        from .status_dashboard import _bitlocker_status as dashboard_bitlocker_status
        item = dashboard_bitlocker_status()
        if item.status in {"Aktiv", "Angehalten"}:
            return True, item.detail
        if item.status in {"Nicht aktiv", "Nicht verfügbar"}:
            return False, item.detail
        return None, item.detail
    except Exception:
        if not is_windows():
            return None, "Nur unter Windows prüfbar."
        output = _run_quiet(["manage-bde", "-status", "C:"], timeout=4.0)
        low = output.lower()
        if "protection on" in low or "schutzstatus" in low and "aktiv" in low:
            return True, "BitLocker/Schutz scheint für C: aktiv zu sein. Recovery-Schlüssel bereithalten."
        if "fully decrypted" in low or "vollständig entschlüsselt" in low or "protection off" in low:
            return False, "BitLocker-Schutz für C: scheint nicht aktiv zu sein."
        return None, "BitLocker-Status nicht eindeutig."


def _system_protection_status() -> tuple[str, str, str]:
    if not is_windows():
        return "Unklar", "info", "Nur unter Windows prüfbar."
    if not is_admin():
        return "Admin nötig", "warning", "Für eine belastbare Prüfung des Computerschutzes sind Administratorrechte sinnvoll."

    script = """
$ErrorActionPreference = 'Stop'
try {
    $points = Get-ComputerRestorePoint -ErrorAction Stop | Select-Object -First 1
    if ($null -eq $points) { 'NO_POINTS_LISTED' } else { 'POINTS_AVAILABLE' }
} catch {
    'ERROR:' + $_.Exception.Message
}
"""
    out = _run_powershell_quiet(script, timeout=5.0).strip()
    low = out.lower()
    if "points_available" in low:
        return "OK", "ok", "Wiederherstellungspunkte/Computerschutz scheinen grundsätzlich verfügbar zu sein."
    if "no_points_listed" in low:
        return "Keine gefunden", "warning", "Es wurden keine vorhandenen Wiederherstellungspunkte gefunden. Das kann normal sein, kann aber auch auf deaktivierten Computerschutz hinweisen."
    if "system protection" in low or "computerschutz" in low or "systemschutz" in low or "disabled" in low or "deaktiv" in low:
        return "Problem", "warning", "Computerschutz/Systemschutz wirkt deaktiviert oder nicht nutzbar. Wiederherstellungspunkte können fehlschlagen."
    if out:
        return "Unklar", "info", "Computerschutz konnte nicht eindeutig bewertet werden: " + out[:300]
    return "Unklar", "info", "Computerschutz konnte nicht eindeutig geprüft werden."


def _battery_status() -> tuple[str, str, str]:
    if not is_windows():
        return "Unklar", "info", "Nur unter Windows prüfbar."
    script = """
$b = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -eq $b) { 'NO_BATTERY' } else { 'STATUS=' + $b.BatteryStatus + ';CHARGE=' + $b.EstimatedChargeRemaining }
"""
    out = _run_powershell_quiet(script, timeout=3.5).strip()
    low = out.lower()
    if "no_battery" in low:
        return "Desktop/Netz", "ok", "Kein Akku erkannt. Stromversorgung wirkt nicht kritisch."
    if "status=1" in low:
        return "Akkubetrieb", "warning", "Gerät läuft offenbar auf Akku. Längere Reparaturen besser am Netzteil ausführen. " + out
    if any(token in low for token in ("status=2", "status=6", "status=7", "status=8", "status=9")):
        return "Netzbetrieb", "ok", "Akku/Netzstatus wirkt unkritisch. " + out
    if out:
        return "Unklar", "info", "Akkustatus nicht eindeutig: " + out
    return "Unklar", "info", "Akkustatus konnte nicht gelesen werden."


def _service_start_type(service_name: str) -> tuple[str, str]:
    out = _run_quiet(["sc", "qc", service_name], timeout=2.5)
    low = out.lower()
    if not out.strip():
        return "unknown", _t(None, "preflight.service_start.no_sc_output", "Keine Ausgabe von sc qc.")
    if "disabled" in low or "deaktiviert" in low or (("start_type" in low or "starttyp" in low) and ("disabled" in low or "deaktiv" in low)):
        return "disabled", out.strip().replace("\r", "")[:300]
    if "auto_start" in low or "demand_start" in low or "delayed_auto_start" in low:
        return "available", out.strip().replace("\r", "")[:300]
    return "unknown", out.strip().replace("\r", "")[:300]


def _update_services_status() -> tuple[str, str, str]:
    if not is_windows():
        return "Unklar", "info", "Nur unter Windows prüfbar."
    services = {
        "wuauserv": "Windows Update",
        "bits": "BITS",
        "cryptsvc": "Kryptografiedienst",
    }
    disabled: list[str] = []
    unknown: list[str] = []
    for name, label in services.items():
        state, _detail = _service_start_type(name)
        if state == "disabled":
            disabled.append(label)
        elif state == "unknown":
            unknown.append(label)
    if disabled:
        return "Deaktiviert", "warning", "Folgende Dienste wirken deaktiviert: " + ", ".join(disabled) + ". DISM/Windows-Update-Reparaturen können dadurch scheitern."
    if unknown:
        return "Teilweise unklar", "info", "Dienststatus nicht vollständig eindeutig für: " + ", ".join(unknown) + "."
    return "OK", "ok", "Windows-Update-nahe Dienste wirken nicht deaktiviert."


def _needs_internet(spec: CommandSpec) -> bool:
    from .repair_source import source_for
    source = source_for(spec)
    if source is not None and source.limit_access:
        return False
    hay = "\n".join(spec.commands).lower()
    return any(token in hay for token in ("restorehealth", "windows update", "get-appxpackage")) or spec.id in {"standard_repair_sequence", "update_repair_sequence"}


def _needs_space_check(spec: CommandSpec) -> bool:
    hay = "\n".join(spec.commands).lower()
    return any(token in hay for token in ("dism", "sfc", "chkdsk", "softwaredistribution", "catroot2", "systemreset"))


def _required_free_space_gb(spec: CommandSpec) -> int:
    hay = "\n".join(spec.commands).lower()
    if "systemreset" in hay:
        return 20
    if spec.id in {"dism_restorehealth", "standard_repair_sequence", "update_repair_sequence", "update_reset"} or "restorehealth" in hay:
        return 10
    if "chkdsk" in hay:
        return 5
    return 5


def _needs_update_service_check(spec: CommandSpec) -> bool:
    from .repair_source import source_for
    source = source_for(spec)
    if source is not None and source.limit_access and spec.category != "Windows Update":
        return False
    hay = "\n".join(spec.commands).lower()
    return spec.category == "Windows Update" or "restorehealth" in hay or spec.id in {"standard_repair_sequence", "update_repair_sequence"}


def _needs_power_check(spec: CommandSpec) -> bool:
    return spec.risk in {"mittel", "hoch"} or spec.estimated_time not in {"wenige Sekunden", "wenige Minuten"}


def _needs_bitlocker_check(spec: CommandSpec) -> bool:
    return spec.risk == "hoch" or spec.category in {DISK_CATEGORY, BOOT_RECOVERY_CATEGORY} or "chkdsk" in "\n".join(spec.commands).lower()


def run_preflight(spec: CommandSpec, profile: WindowsProfile) -> PreflightReport:
    items: list[PreflightItem] = []

    if spec.admin_required:
        if is_windows() and is_admin():
            items.append(PreflightItem("Administratorrechte", "OK", "ok", "Die App läuft mit Administratorrechten."))
        elif is_windows():
            items.append(PreflightItem("Administratorrechte", "Fehlen", "warning", "Dieser Befehl braucht Administratorrechte. Starte die App als Administrator."))
        else:
            items.append(PreflightItem("Administratorrechte", "Unklar", "warning", "Administratorrechte sind nur unter Windows sinnvoll prüfbar."))
    else:
        items.append(PreflightItem("Administratorrechte", "Nicht nötig", "ok", "Dieser Eintrag benötigt laut Katalog keine Administratorrechte."))

    compat = compatibility_for(spec.id, profile.key)
    if spec.id in WINGET_COMMAND_IDS and compat.status == STATUS_PARTIAL and winget_executable():
        items.append(PreflightItem("Windows-Kompatibilität", "OK", "ok", "WinGet"))
    elif compat.status == STATUS_FULL:
        items.append(PreflightItem("Windows-Kompatibilität", short_status(compat.status), "ok", compat.note or "Für das erkannte Windows passend."))
    elif compat.status == STATUS_UNSUPPORTED:
        items.append(PreflightItem("Windows-Kompatibilität", short_status(compat.status), "error", compat.note or "Für dieses Windows nicht geeignet."))
    elif compat.status in (STATUS_PARTIAL, STATUS_WINRE):
        items.append(PreflightItem("Windows-Kompatibilität", short_status(compat.status), "warning", compat.note or "Nur eingeschränkt bzw. in Recovery-Szenarien verwenden."))
    else:
        items.append(PreflightItem("Windows-Kompatibilität", short_status(compat.status), "warning", compat.note or "Kompatibilität unklar."))

    if profile.supported_runtime:
        items.append(PreflightItem("App-Laufzeit", "OK", "ok", profile.note or "App-Laufzeit für dieses Windows grundsätzlich passend."))
    else:
        items.append(PreflightItem("App-Laufzeit", "Hinweis", "warning", profile.note or "Diese App-Linie ist primär für Windows 10/11 gedacht."))

    if spec.id == "winget_list":
        # Listing installed applications changes no system state. Keep the
        # compatibility/admin checks; do not query unrelated repair conditions.
        severe = any(item.severity == "error" for item in items)
        warning = any(item.severity == "warning" for item in items)
        recommendation = ("Nicht starten, bevor die kritischen Punkte geklärt sind." if severe else
                          "Start nur bewusst fortsetzen. Hinweise vorher prüfen." if warning else
                          "Preflight ohne kritische Auffälligkeiten.")
        return PreflightReport(spec.title, tuple(items), recommendation)

    if _needs_space_check(spec):
        free_gb, detail = _free_space_c()
        required_gb = _required_free_space_gb(spec)
        if free_gb is None:
            items.append(PreflightItem("Freier Speicherplatz", "Unklar", "warning", detail))
        elif free_gb < 5:
            items.append(PreflightItem("Freier Speicherplatz", "Kritisch", "error", detail + ". Für Windows-Reparaturen ist das zu wenig."))
        elif free_gb < required_gb:
            items.append(PreflightItem("Freier Speicherplatz", "Knapp", "warning", detail + f". Für diesen Schritt werden mindestens ca. {required_gb} GB freier Speicher empfohlen."))
        else:
            items.append(PreflightItem("Freier Speicherplatz", "OK", "ok", detail + f". Empfohlener Mindestwert für diesen Schritt: {required_gb} GB."))

    if _needs_internet(spec):
        net = _internet_reachable()
        if net is True:
            items.append(PreflightItem("Internetverbindung", "OK", "ok", "Für DISM/Update-/Store-Reparaturen scheint eine Verbindung erreichbar zu sein."))
        elif net is False:
            items.append(PreflightItem("Internetverbindung", "Nicht erreichbar", "warning", "Internet konnte nicht erreicht werden. DISM/Store/Update-Reparaturen können dadurch fehlschlagen."))
        else:
            items.append(PreflightItem("Internetverbindung", "Unklar", "warning", "Internetstatus konnte nicht eindeutig geprüft werden."))

    if _needs_power_check(spec):
        power_status, power_severity, power_detail = _battery_status()
        items.append(PreflightItem("Stromversorgung", power_status, power_severity, power_detail))

    if _needs_update_service_check(spec):
        svc_status, svc_severity, svc_detail = _update_services_status()
        items.append(PreflightItem("Update-/Systemdienste", svc_status, svc_severity, svc_detail))
        pol_status, pol_severity, pol_detail = _update_policy_status()
        items.append(PreflightItem("Update-Richtlinien", pol_status, pol_severity, pol_detail))

    pending, pending_detail = _pending_reboot()
    from . import repair_safety as safety
    if is_windows() and safety.needs_check(spec.id):
        reason = safety.block_reason(spec.id, pending is True or
            (pending is None and not pending_detail.startswith("Nur PendingFileRenameOperations")))
        if reason:
            items.append(PreflightItem("Sicherheit / Safety", "STOP", "error", reason))
    if pending is True:
        items.append(PreflightItem("Ausstehender Neustart", "Ja", "warning", pending_detail + " Erst neu starten, wenn Updates/Reparaturen merkwürdig fehlschlagen."))
    elif pending is False:
        items.append(PreflightItem("Ausstehender Neustart", "Nein", "ok", pending_detail))
    else:
        items.append(PreflightItem("Ausstehender Neustart", "Unklar", "info", pending_detail))

    if spec.category == DISK_CATEGORY or "chkdsk" in "\n".join(spec.commands).lower():
        dirty_status, dirty_severity, dirty_detail = _dirty_bit_c()
        items.append(PreflightItem("Dirty Bit C:", dirty_status, dirty_severity, dirty_detail))

    if spec.category == "Energie & Akku" or "powercfg" in "\n".join(spec.commands).lower():
        req_status, req_severity, req_detail = _power_requests_status()
        items.append(PreflightItem("Energieanforderungen", req_status, req_severity, req_detail))

    if _needs_bitlocker_check(spec):
        bitlocker, bitlocker_detail = _bitlocker_status()
        if bitlocker is True:
            items.append(PreflightItem("BitLocker / Laufwerksschutz", "Aktiv", "warning", bitlocker_detail))
        elif bitlocker is False:
            items.append(PreflightItem("BitLocker / Laufwerksschutz", "OK", "ok", bitlocker_detail))
        else:
            items.append(PreflightItem("BitLocker / Laufwerksschutz", "Unklar", "info", bitlocker_detail))

    if spec.risk in {"mittel", "hoch"}:
        rp_status, rp_severity, rp_detail = _system_protection_status()
        items.append(PreflightItem("Computerschutz / Wiederherstellung", rp_status, rp_severity, rp_detail))
        items.append(PreflightItem(
            "Wiederherstellungspunkt",
            "Empfohlen",
            "info",
            "Vor mittleren/hohen Reparaturen ist ein Wiederherstellungspunkt oder Backup sinnvoll. Die App kann dies je nach Einstellung automatisch oder per Nachfrage anstoßen.",
        ))

    if any(i.severity == "error" for i in items):
        recommendation = "Nicht starten, bevor die kritischen Punkte geklärt sind."
    elif any(i.severity == "warning" for i in items):
        recommendation = "Start nur bewusst fortsetzen. Hinweise vorher prüfen."
    else:
        recommendation = "Preflight ohne kritische Auffälligkeiten."

    return PreflightReport(spec.title, tuple(items), recommendation)


def report_to_html(report: PreflightReport, *, dark: bool = False, translator: Any | None = None) -> str:
    if dark:
        css = """
        body { font-family: Segoe UI, Arial, sans-serif; color: #e6edf6; background: #101722; font-size: 9.5pt; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid #303b4d; padding: 7px 8px; vertical-align: top; }
        th { color: #9ed0ff; text-align: left; background: #151e2b; }
        .ok { color: #9be7b6; } .warning { color: #ffd98a; } .error { color: #ffb5b0; } .info { color: #b5c0cf; }
        .rec { border: 1px solid #344155; background: #121b28; padding: 8px; border-radius: 4px; }
        """
    else:
        css = """
        body { font-family: Segoe UI, Arial, sans-serif; color: #182234; background: #ffffff; font-size: 9.5pt; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid #d7dee8; padding: 7px 8px; vertical-align: top; }
        th { color: #12365a; text-align: left; background: #f1f5f9; }
        .ok { color: #146b37; } .warning { color: #875b00; } .error { color: #9b1c1c; } .info { color: #475569; }
        .rec { border: 1px solid #d7dee8; background: #f7f9fc; padding: 8px; border-radius: 4px; }
        """
    rows = []
    for item in report.items:
        cls = item.severity
        name, status, detail = _localize_report_item(item, translator)
        rows.append(
            f"<tr><td>{html.escape(name)}</td><td class='{cls}'><b>{html.escape(status)}</b></td><td>{html.escape(detail)}</td></tr>"
        )
    return f"""
    <html><head><style>{css}</style></head><body>
    <h2>{html.escape(_t(translator, 'preflight.report.title', 'Preflight-Prüfung: {command}', command=report.command_title))}</h2>
    <table><tr><th>{html.escape(_t(translator, 'preflight.report.check', 'Prüfung'))}</th><th>{html.escape(_t(translator, 'preflight.report.status', 'Status'))}</th><th>{html.escape(_t(translator, 'preflight.report.details', 'Details'))}</th></tr>{''.join(rows)}</table>
    <p class="rec"><b>{html.escape(_t(translator, 'preflight.report.recommendation', 'Empfehlung'))}:</b> {html.escape(_localize_recommendation(report.recommendation, translator))}</p>
    </body></html>
    """
