from __future__ import annotations

from .recovery_log import note as _note_fallback
import json
import os
import platform
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from .app_info import APP_NAME, APP_VERSION, DATA_DIR, HISTORY_DB, LOG_DIR, REPORT_DIR
from .atomic_io import atomic_zip_output
from .console_encoding import decode_console_output
from .command_localization import localized_command_title
from .help_content import category_label
from .localization import Translator, load_language_setting
from .logging_core import RotatingTextLog, compact_log_context, format_exception_trace
from .report_paths import allocate_report_path
from .os_compat import (
    compatibility_for,
    detect_windows_profile,
    localized_compat_note,
    localized_compat_status,
    localized_os_label,
)


def _t(translator: object | None, key: str, default: str, **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return str(translator.text(key, default, **values))
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def _support_translator(translator: object | None = None) -> object | None:
    if translator is not None:
        return translator
    try:
        from .app_info import SETTINGS_FILE
        language = str(load_language_setting(SETTINGS_FILE))
        result: object = Translator(language)
        return result
    except Exception:
        return None


def _localized_risk(value: object, translator: object | None = None) -> str:
    text = str(value or "")
    mapping = {
        "niedrig": "risk.low",
        "mittel": "risk.medium",
        "hoch": "risk.high",
    }
    key = mapping.get(text.lower())
    return _t(translator, key, text) if key else text


def _localized_bool(value: object, translator: object | None = None) -> str:
    return _t(translator, "status.yes", "Ja") if bool(value) else _t(translator, "status.no", "Nein")


_CHECK_NAME_KEYS = {
    "Windows": "check.windows",
    "Windows-Edition": "check.windows_edition",
    "Windows-Version": "check.windows_version",
    "Administrator": "check.administrator",
    "Administratorrechte": "check.admin_rights",
    "Prozessor": "check.processor",
    "Arbeitsspeicher": "check.memory",
    "Grafikkarte": "check.graphics_card",
    "Speicher gesamt": "check.total_storage",
    "Freier Speicher C:": "check.free_space_c",
    "Freier Speicherplatz": "check.free_space",
    "Dateisystem C:": "check.filesystem_c",
    "Dirty Bit C:": "check.dirty_bit_c",
    "Laufwerks-SMART": "check.drive_smart",
    "Internet": "check.internet",
    "Internetverbindung": "check.internet_connection",
    "Ausstehender Neustart": "check.pending_reboot",
    "Update-Dienste": "check.update_services",
    "Update-/Systemdienste": "check.update_system_services",
    "Update-Richtlinien": "check.update_policies",
    "Computerschutz": "check.system_protection",
    "Computerschutz / Wiederherstellung": "check.system_protection_restore",
    "Wiederherstellungspunkt": "check.restore_point",
    "BitLocker": "check.bitlocker",
    "BitLocker / Laufwerksschutz": "check.bitlocker_drive_protection",
    "Stromversorgung": "check.power_source",
    "Energieanforderungen": "check.power_requests",
    "Letzter Neustart": "check.last_reboot",
    "Letzte Reparaturläufe": "check.recent_repair_runs",
}

_STATUS_TEXT_KEYS = {
    "OK": "status.ok",
    "Fehler": "status.error",
    "Warnung": "status.warning",
    "Warnungen": "status.warnings",
    "Hinweis": "status.info",
    "Unklar": "status.unknown",
    "Ja": "status.yes",
    "Nein": "status.no",
    "Online": "status.online",
    "Offline": "status.offline",
    "Eingeschränkt": "status.limited",
    "Nicht prüfbar": "status.not_checkable",
    "Nicht verfügbar": "status.not_available_title",
    "Nicht eindeutig": "status.not_clear",
    "Nicht aktiv": "status.inactive",
    "Aktiv": "status.active",
    "Netzbetrieb": "status.ac_power",
    "Netz": "status.ac_power_short",
    "Akku": "status.battery",
    "Vorhanden": "status.present",
    "Keine": "status.none",
    "Keine Punkte": "status.no_points",
    "Keine Einträge": "status.no_entries",
    "Keine gefunden": "status.none_found",
    "Gefunden": "status.found",
    "Teilweise unklar": "status.partly_unclear",
    "Möglich": "status.possible",
    "Admin nötig": "status.admin_required_short",
    "Nicht nötig": "status.not_required",
    "Kritisch": "status.critical",
    "Knapp": "status.low",
    "Nicht erreichbar": "status.unreachable",
    "Empfohlen": "status.recommended",
    "Problem": "status.problem",
    "Nicht-Windows": "status.non_windows",
}

_DETAIL_EXACT_KEYS = {
    "Nur unter Windows genauer prüfbar.": "dashboard.detail.only_windows_precise",
    "Nur unter Windows prüfbar.": "dashboard.detail.only_windows",
    "CPU konnte über CIM Win32_Processor nicht zuverlässig gelesen werden.": "dashboard.detail.cpu_read_failed",
    "CPU-Name über Windows-CIM gelesen.": "dashboard.detail.cpu_read_ok",
    "RAM-Größe konnte über CIM nicht zuverlässig gelesen werden.": "dashboard.detail.memory_read_failed",
    "Grafikkarte konnte über CIM/Registry nicht zuverlässig gelesen werden.": "dashboard.detail.gpu_read_failed",
    "Lokaler Gesamtspeicher konnte über CIM Win32_LogicalDisk nicht zuverlässig gelesen werden.": "dashboard.detail.storage_read_failed",
    "Dateisystem konnte über Get-Volume, CIM und fsutil nicht zuverlässig ermittelt werden.": "dashboard.detail.filesystem_read_failed",
    "fsutil lieferte keine auswertbare Ausgabe.": "dashboard.detail.fsutil_no_output",
    "C: ist laut fsutil nicht als fehlerhaft markiert.": "dashboard.detail.drive_c_not_dirty",
    "C: ist als fehlerhaft markiert. CHKDSK-Prüfung/Reparatur kann sinnvoll sein.": "dashboard.detail.drive_c_dirty",
    "SMART-FailurePredict kann nur unter Windows geprüft werden.": "dashboard.detail.smart_windows_only",
    "Windows meldet für mindestens ein Laufwerk eine mögliche Ausfallvorhersage. Backup und Herstellerdiagnose prüfen.": "dashboard.detail.smart_predict_failure",
    "Keine Failure-Predict-Warnung über den Windows-WMI-Pfad erkannt.": "dashboard.detail.smart_ok",
    "Windows liefert über den Standard-WMI-Pfad keine SMART-FailurePredict-Daten. Das ist bei NVMe-SSDs, USB-Laufwerken oder bestimmten Controllern normal und bedeutet nicht automatisch einen Fehler.": "dashboard.detail.smart_no_data",
    "Windows konnte über den Standardpfad keine eindeutige SMART-Ausfallwarnung lesen. Für eine genaue Laufwerksdiagnose Hersteller-/SSD-Tool verwenden.": "dashboard.detail.smart_unclear",
    "Kein Akku erkannt. Für längere Reparaturen unkritisch.": "dashboard.detail.no_battery",
    "Akkustatus konnte nicht gelesen werden.": "dashboard.detail.battery_read_failed",
    "powercfg /requests lieferte keine auswertbare Ausgabe.": "dashboard.detail.powercfg_no_output",
    "Keine aktiven Energieanforderungen erkannt, die Standby/Energiezustände blockieren.": "dashboard.detail.no_power_requests",
    "powercfg /requests meldet aktive Anforderungen. Das kann Standby oder Energiesparen verhindern.": "dashboard.detail.power_requests_found",
    "Ausgabe von powercfg /requests sollte bei Standby-Problemen geprüft werden.": "dashboard.detail.power_requests_review",
    "Keine typischen Windows-Update-/WSUS-Richtlinien gefunden.": "dashboard.detail.no_update_policies",
    "Edition laut Windows.": "dashboard.detail.edition_from_windows",
    "Windows-Version aus der Registry gelesen.": "dashboard.detail.windows_registry_read",
    "Microsoft ist erreichbar. DISM/Update-nahe Reparaturen haben grundsätzlich Netzverbindung.": "dashboard.detail.internet_ok",
    "Direkte Netzwerkverbindung wirkt vorhanden, Microsoft konnte aber nicht geprüft werden.": "dashboard.detail.internet_limited",
    "Keine schnelle Verbindung zu Microsoft/8.8.8.8 erkannt. DISM RestoreHealth kann dadurch scheitern.": "dashboard.detail.internet_offline",
    "Nur PendingFileRenameOperations gefunden. Das kann von Installern/Updates übrig bleiben und bedeutet nicht zwingend, dass Windows aktiv einen Neustart verlangt.": "dashboard.detail.reboot_pending_soft",
    "Keine belastbaren RebootPending-Hinweise gefunden.": "dashboard.detail.no_reboot_pending",
    "Windows-Update-nahe Dienste wirken nicht deaktiviert.": "dashboard.detail.update_services_ok",
    "Für eine belastbare Prüfung sind Administratorrechte sinnvoll.": "dashboard.detail.system_protection_admin",
    "Wiederherstellungspunkte/Computerschutz wirken verfügbar.": "dashboard.detail.restore_points_available",
    "Keine vorhandenen Wiederherstellungspunkte gefunden. Computerschutz ggf. prüfen.": "dashboard.detail.no_restore_points",
    "Computerschutz/Systemschutz wirkt nicht nutzbar oder deaktiviert.": "dashboard.detail.system_protection_disabled",
    "Computerschutz konnte nicht eindeutig geprüft werden.": "dashboard.detail.system_protection_unclear",
    "BitLocker/Geräteverschlüsselung kann nur unter Windows geprüft werden.": "dashboard.detail.bitlocker_windows_only",
    "Noch keine Verlaufseinträge vorhanden.": "dashboard.detail.no_history_entries",
    "Die Reparaturbefehle sind für Windows gedacht.": "dashboard.detail.windows_commands_target",
    "Viele Reparaturbefehle benötigen Administratorrechte.": "dashboard.detail.many_repairs_need_admin",
    "Ausreichend freier Speicher für normale Reparaturbefehle.": "dashboard.detail.free_space_ok",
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
    "Es wurden keine vorhandenen Wiederherstellungspunkte gefunden. Das kann normal sein, kann aber auch auf deaktivierten Computerschutz hinweisen.": "preflight.detail.no_restore_points_found",
    "Computerschutz/Systemschutz wirkt deaktiviert oder nicht nutzbar. Wiederherstellungspunkte können fehlschlagen.": "preflight.detail.system_protection_problem",
    "Vor mittleren/hohen Reparaturen ist ein Wiederherstellungspunkt oder Backup sinnvoll. Die App kann dies je nach Einstellung automatisch oder per Nachfrage anstoßen.": "preflight.detail.restore_point_recommended",
}

_DETAIL_REPLACEMENTS = (
    ("Installierter physischer Arbeitsspeicher laut Windows.", "dashboard.detail.memory_physical"),
    ("Geschwindigkeit:", "dashboard.detail.speed_label"),
    ("Primäre Grafikkarte laut Windows.", "dashboard.detail.primary_gpu"),
    ("Grafikspeicher:", "dashboard.detail.graphics_memory_label"),
    ("Treiber:", "dashboard.detail.driver_label"),
    ("Lokale Laufwerke:", "dashboard.detail.local_drives_label"),
    ("Die Reparaturbefehle sind für Windows gedacht.", "dashboard.detail.windows_commands_target"),
    ("Ausreichend freier Speicher für normale Reparaturbefehle.", "dashboard.detail.free_space_ok"),
    ("Version:", "dashboard.detail.version_label"),
    ("Frei:", "dashboard.detail.free_label"),
    ("Belegt:", "dashboard.detail.used_label"),
    ("belegt:", "dashboard.detail.used_label"),
    ("Gesamt:", "dashboard.detail.total_label"),
    ("Installiert seit", "dashboard.detail.installed_since"),
    ("Harte Neustart-Hinweise gefunden:", "dashboard.detail.reboot_hard_hits_prefix"),
    ("Zusätzlich offene Datei-Umbenennungen:", "dashboard.detail.reboot_soft_renames_prefix"),
    ("Deaktiviert wirkende Dienste:", "dashboard.detail.disabled_services_prefix"),
    ("Nicht eindeutig gelesen:", "dashboard.detail.unclear_services_prefix"),
    ("Windows-Update-/WSUS-Richtlinien erkannt:", "dashboard.detail.update_policies_prefix"),
    ("DISM/Update-Reparaturen können dadurch beeinflusst werden.", "dashboard.detail.update_repairs_affected"),
    ("Ein Neustart kann vor Reparaturen sinnvoll sein.", "dashboard.detail.restart_may_help"),
    ("GB frei auf", "preflight.detail.gb_free_on"),
    ("Für Windows-Reparaturen ist das zu wenig.", "preflight.detail.windows_repairs_too_little_space"),
    ("Für diesen Schritt werden mindestens ca.", "preflight.detail.min_space_prefix"),
    ("GB freier Speicher empfohlen.", "preflight.detail.free_space_recommended_suffix"),
    ("Empfohlener Mindestwert für diesen Schritt:", "preflight.detail.recommended_minimum_prefix"),
    ("Belastbarer ausstehender Neustart erkannt:", "preflight.detail.reboot_pending_hard_prefix"),
    ("Zusätzlich offene Datei-Umbenennungen vorhanden.", "preflight.detail.file_renames_pending"),
    ("Kein belastbarer RebootPending-Hinweis gefunden.", "preflight.detail.no_reboot_pending_strong"),
    ("Erst neu starten, wenn Updates/Reparaturen merkwürdig fehlschlagen.", "preflight.detail.restart_only_if_repairs_fail"),
    ("C: ist nicht als fehlerhaft markiert.", "preflight.detail.drive_c_not_dirty_short"),
    ("C: ist als fehlerhaft markiert. Vor CHKDSK-Reparaturen Backup/Neustart einplanen.", "preflight.detail.drive_c_dirty_backup"),
    ("Folgende Dienste wirken deaktiviert:", "preflight.detail.services_disabled_prefix"),
    ("DISM/Windows-Update-Reparaturen können dadurch scheitern.", "preflight.detail.dism_update_repairs_may_fail"),
    ("Dienststatus nicht vollständig eindeutig für:", "preflight.detail.service_status_unclear_prefix"),
    ("Kein Akku erkannt. Stromversorgung wirkt nicht kritisch.", "preflight.detail.no_battery_power_ok"),
    ("Gerät läuft offenbar auf Akku. Längere Reparaturen besser am Netzteil ausführen.", "preflight.detail.on_battery_use_ac"),
    ("Akku/Netzstatus wirkt unkritisch.", "preflight.detail.battery_ac_ok"),
    ("Akkustatus nicht eindeutig:", "preflight.detail.battery_unclear_prefix"),
    ("BitLocker/Schutz scheint für C: aktiv zu sein. Recovery-Schlüssel bereithalten.", "preflight.detail.bitlocker_active_keep_recovery_key"),
)


def _localized_check_name(value: object, translator: object | None = None) -> str:
    text = str(value or "")
    key = _CHECK_NAME_KEYS.get(text)
    return _t(translator, key, text) if key else text


def _localized_status_text(value: object, translator: object | None = None) -> str:
    text = str(value or "")
    key = _STATUS_TEXT_KEYS.get(text)
    if key:
        return _t(translator, key, text)
    if text.startswith("Akku") and len(text) > 4:
        return _t(translator, "status.battery_with_suffix", "Akku{suffix}", suffix=text[4:])
    if text.startswith("Netz") and len(text) > 4:
        return _t(translator, "status.ac_power_with_suffix", "Netz{suffix}", suffix=text[4:])
    if text.startswith("Unklar") and len(text) > 6:
        return _t(translator, "status.unknown_with_suffix", "Unklar{suffix}", suffix=text[6:])
    days_match = re.match(r"^vor (\d+) Tagen$", text)
    if days_match:
        return _t(translator, "status.days_ago", "vor {days} Tagen", days=days_match.group(1))
    if " von " in text:
        return text.replace(" von ", " " + _t(translator, "dashboard.status.of_connector", "von") + " ")
    return text


def _localized_detail_text(value: object, translator: object | None = None) -> str:
    from .hardware_inventory import localize_detail
    text = localize_detail(value, translator)
    if not text:
        return text
    key = _DETAIL_EXACT_KEYS.get(text)
    if key:
        return _t(translator, key, text)

    dynamic_patterns = [
        (r"^App läuft mit Administratorrechten\.$", lambda m: _t(translator, "dashboard.detail.app_running_as_admin", "App läuft mit Administratorrechten.")),
        (r"^Viele Reparaturbefehle benötigen Administratorrechte\.$", lambda m: _t(translator, "dashboard.detail.admin_required_many_commands", "Viele Reparaturbefehle benötigen Administratorrechte.")),
        (r"^Letzter Neustart: (.+)\. Ein Neustart kann vor Reparaturen sinnvoll sein\.$", lambda m: _t(translator, "dashboard.detail.last_boot_restart_recommended", "Letzter Neustart: {time}. Ein Neustart kann vor Reparaturen sinnvoll sein.", time=m.group(1))),
        (r"^Letzter Neustart: (.+)\.$", lambda m: _t(translator, "dashboard.detail.last_boot_time", "Letzter Neustart: {time}.", time=m.group(1))),
        (r"^Frei: (.+); verwendet: (.+); gesamt: (.+)\. Lokale Laufwerke: (\d+)\.$", lambda m: _t(translator, "dashboard.detail.storage_total_summary", "Frei: {free}; verwendet: {used}; gesamt: {total}.{count_text}", free=m.group(1), used=m.group(2), total=m.group(3), count_text=_t(translator, "dashboard.detail.local_drives_count_sentence", " Lokale Laufwerke: {count}.", count=m.group(4)))),
        (r"^Frei: (.+); verwendet: (.+); gesamt: (.+)\.$", lambda m: _t(translator, "dashboard.detail.storage_total_summary", "Frei: {free}; verwendet: {used}; gesamt: {total}.{count_text}", free=m.group(1), used=m.group(2), total=m.group(3), count_text="")),
        (r"^Ausreichend freier Speicher für normale Reparaturbefehle\. Frei: (.+); belegt: (.+); Gesamt: (.+)\.$", lambda m: _t(translator, "dashboard.detail.free_space_ok_full", "Ausreichend freier Speicher für normale Reparaturbefehle. Frei: {free}; belegt: {used}; Gesamt: {total}.", free=m.group(1), used=m.group(2), total=m.group(3))),
        (r"^Wenig freier Speicher\. Für DISM/Update-Reparaturen besser mindestens 10 GB frei halten\. Frei: (.+); belegt: (.+); Gesamt: (.+)\.$", lambda m: _t(translator, "dashboard.detail.free_space_low", "Wenig freier Speicher. Für DISM/Update-Reparaturen besser mindestens 10 GB frei halten. Frei: {free}; belegt: {used}; Gesamt: {total}.", free=m.group(1), used=m.group(2), total=m.group(3))),
        (r"^Dateisystem: (.+)\. Quelle: (.+)\. Laufwerkstyp: (.+)\.$", lambda m: _t(translator, "dashboard.detail.filesystem_source", "Dateisystem: {fs}. Quelle: {source}.", fs=m.group(1), source=m.group(2)) + _t(translator, "dashboard.detail.drive_type_sentence", " Laufwerkstyp: {drive_type}.", drive_type=m.group(3))),
        (r"^Dateisystem: (.+)\. Quelle: (.+)\.$", lambda m: _t(translator, "dashboard.detail.filesystem_source", "Dateisystem: {fs}. Quelle: {source}.", fs=m.group(1), source=m.group(2))),
        (r"^(\d+) Kerne · (\d+) logische Prozessoren · (.+)$", lambda m: _t(translator, "dashboard.detail.cpu_cores_logical_clock", "{cores} Kerne · {logical} logische Prozessoren · {clock}", cores=m.group(1), logical=m.group(2), clock=m.group(3))),
        (r"^(\d+) Kerne · (.+)$", lambda m: _t(translator, "dashboard.detail.cpu_cores_clock", "{cores} Kerne · {clock}", cores=m.group(1), clock=m.group(2))),
        (r"^(\d+) logische Prozessoren · (.+)$", lambda m: _t(translator, "dashboard.detail.cpu_logical_clock", "{logical} logische Prozessoren · {clock}", logical=m.group(1), clock=m.group(2))),
        (r"^Installierter physischer Arbeitsspeicher laut Windows\. · Geschwindigkeit: (.+) MHz · erkannte Module: (\d+)$", lambda m: _t(translator, "dashboard.detail.memory_detail_full", "Installierter physischer Arbeitsspeicher laut Windows. · Geschwindigkeit: {speed} MHz · erkannte Module: {modules}", speed=m.group(1), modules=m.group(2))),
        (r"^Primäre Grafikkarte laut Windows\. · Grafikspeicher: (.+) · Treiber: (.+)$", lambda m: _t(translator, "dashboard.detail.gpu_detail_full", "Primäre Grafikkarte laut Windows. · Grafikspeicher: {memory} · Treiber: {driver}", memory=m.group(1), driver=m.group(2))),
        (r"^Netzbetrieb/Ladevorgang wirkt aktiv\. (.+)$", lambda m: _t(translator, "dashboard.detail.ac_power_with_raw", "Netzbetrieb/Ladevorgang wirkt aktiv. {raw}", raw=m.group(1))),
        (r"^Gerät läuft offenbar auf Akku\. Längere Reparaturen besser mit Netzteil durchführen\. (.+)$", lambda m: _t(translator, "dashboard.detail.on_battery_with_raw", "Gerät läuft offenbar auf Akku. Längere Reparaturen besser mit Netzteil durchführen. {raw}", raw=m.group(1))),
        (r"^Akkustatus nicht eindeutig: (.+)$", lambda m: _t(translator, "dashboard.detail.battery_unclear_with_raw", "Akkustatus nicht eindeutig: {raw}", raw=m.group(1))),
    ]
    for pattern, repl in dynamic_patterns:
        match = re.match(pattern, text)
        if match:
            return repl(match)

    for phrase, repl_key in _DETAIL_REPLACEMENTS:
        if phrase in text:
            text = text.replace(phrase, _t(translator, repl_key, phrase))
    text = re.sub(
        r"erkannte Module: (\d+)",
        lambda m: _t(translator, "dashboard.detail.detected_modules", "erkannte Module: {count}", count=m.group(1)),
        text,
    )
    text = re.sub(
        r"^Windows-Version konnte nicht vollständig aus der Registry gelesen werden: (.+)$",
        lambda m: _t(translator, "dashboard.detail.windows_registry_failed", "Windows-Version konnte nicht vollständig aus der Registry gelesen werden: {error}", error=m.group(1)),
        text,
    )
    text = re.sub(
        r"^Neustartstatus konnte nicht geprüft werden: (.+)$",
        lambda m: _t(translator, "dashboard.detail.reboot_check_failed", "Neustartstatus konnte nicht geprüft werden: {error}", error=m.group(1)),
        text,
    )
    text = re.sub(
        r"^Update-Richtlinien konnten nicht geprüft werden: (.+)$",
        lambda m: _t(translator, "dashboard.detail.update_policies_failed", "Update-Richtlinien konnten nicht geprüft werden: {error}", error=m.group(1)),
        text,
    )
    text = re.sub(
        r"^Speicherplatz konnte nicht geprüft werden: (.+)$",
        lambda m: _t(translator, "preflight.detail.free_space_check_failed", "Speicherplatz konnte nicht geprüft werden: {error}", error=m.group(1)),
        text,
    )
    text = re.sub(
        r"^Computerschutz konnte nicht eindeutig bewertet werden: (.+)$",
        lambda m: _t(translator, "preflight.detail.system_protection_unclear_with_output", "Computerschutz konnte nicht eindeutig bewertet werden: {output}", output=m.group(1)),
        text,
    )
    return text


def _localized_severity(value: object, translator: object | None = None) -> str:
    mapping = {
        "ok": "status.ok",
        "warning": "status.warning",
        "error": "status.error",
        "info": "status.info",
    }
    text = str(value or "")
    key = mapping.get(text)
    return _t(translator, key, text) if key else text

class AppLogger:
    """Thread-safe bounded application log with structured context support."""

    def __init__(
        self,
        *,
        log_dir: Path | None = None,
        max_bytes: int = 4 * 1024 * 1024,
        backups: int = 4,
    ) -> None:
        folder = Path(log_dir) if log_dir is not None else LOG_DIR
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d")
        self.path = folder / f"swtpro_{stamp}.log"
        self._writer = RotatingTextLog(self.path, max_bytes=max_bytes, backups=backups)
        self.write("=" * 72)
        self.write(f"{APP_NAME} {APP_VERSION} gestartet")
        self.write(f"System: {platform.platform()}")
        self.write(f"Python: {platform.python_version()}")
        self.write(f"PID: {os.getpid()}")
        profile = detect_windows_profile()
        self.write(
            "Windows-Profil: "
            f"{profile.label} / {profile.version_text} / Runtime supported={profile.supported_runtime}"
        )

    def _append_line(self, text: str) -> None:
        line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {text}"
        self._writer.append(line)

    def write(self, text: str) -> None:
        lines = str(text).splitlines() or [""]
        for line in lines:
            self._append_line(line)

    def log_event(
        self,
        event: str,
        message: str = "",
        *,
        level: str = "INFO",
        context: dict[str, object] | None = None,
        **fields: object,
    ) -> None:
        payload = dict(context or {})
        payload.update(fields)
        try:
            context_text = compact_log_context(payload)
        except Exception as context_error:
            context_text = compact_log_context({"logging_context_error": str(context_error)})
        parts = [f"[{str(level).upper()}]", str(event).strip() or "EVENT"]
        if message:
            parts.append(str(message).strip())
        text = " ".join(parts)
        if context_text:
            text += f" | context={context_text}"
        self._append_line(text)

    def log_exception(
        self,
        event: str,
        exc: BaseException,
        message: str = "",
        **context: object,
    ) -> None:
        self.log_event(
            event,
            message or str(exc),
            level="ERROR",
            context={
                **context,
                "exception_type": type(exc).__name__,
                "exception_message": str(exc),
            },
        )
        try:
            trace = format_exception_trace(exc)
        except Exception as trace_error:
            trace = f"Traceback konnte nicht formatiert werden: {type(trace_error).__name__}: {trace_error}"
        for line in trace.splitlines():
            self._append_line(f"[TRACE] {event}: {line}")

    def log_command_start(self, title: str, command: str) -> None:
        self.write(f"COMMAND START: {title}")
        self.write(command)

    def log_command_output(self, text: str) -> None:
        stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self._writer.append_lines(f"[{stamp}] OUT: {line}" for line in text.splitlines())

    def log_command_end(self, title: str, returncode: int | None, status: str | None = None) -> None:
        suffix = f" / status={status}" if status else ""
        self.write(f"COMMAND END: {title} / returncode={returncode}{suffix}")


def _safe_write_text_to_zip(zf: zipfile.ZipFile, arcname: str, text: str) -> None:
    zf.writestr(arcname, text.encode("utf-8"))


def _safe_add_file(zf: zipfile.ZipFile, file_path: Path, arcname: str) -> bool:
    try:
        if file_path.exists() and file_path.is_file():
            zf.write(file_path, arcname)
            return True
    except Exception:
        _note_fallback()
    return False


def _tail_text(path: Path, *, max_chars: int = 30000, translator: object | None = None) -> str:
    try:
        limit = max(0, int(max_chars))
        with path.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(0, stream.tell() - limit))
            data = stream.read(limit)
        return decode_console_output(data)
    except Exception as exc:
        return _t(translator, "diagnostics.file_read_failed", "Konnte Datei nicht lesen: {path}\n{error}", path=path, error=exc)


def _latest_files(directory: Path, patterns: tuple[str, ...], *, limit: int = 5) -> list[Path]:
    files: list[Path] = []
    try:
        for pattern in patterns:
            files.extend([p for p in directory.glob(pattern) if p.is_file()])
    except Exception:
        return []
    unique = sorted(set(files), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return unique[:limit]


def _safe_disk_info() -> dict[str, object]:
    target = Path("C:/") if os.name == "nt" else Path.home()
    try:
        total, used, free = shutil.disk_usage(str(target))
        return {
            "target": str(target),
            "total_gb": round(total / (1024**3), 2),
            "used_gb": round(used / (1024**3), 2),
            "free_gb": round(free / (1024**3), 2),
        }
    except Exception as exc:
        return {"target": str(target), "error": str(exc)}


def _history_snapshot(limit: int = 20) -> list[dict[str, object]]:
    try:
        from .history_store import recent_history

        rows = []
        for entry in recent_history(limit=limit):
            rows.append(
                {
                    "id": entry.id,
                    "started_at": entry.started_at,
                    "finished_at": entry.finished_at,
                    "command": entry.title,
                    "category": entry.category,
                    "risk": entry.risk,
                    "exit_code": entry.exit_code,
                    "status": entry.status_text,
                    "analysis_title": entry.analysis_title,
                    "analysis_level": entry.analysis_level,
                    "recommendation": entry.recommendation,
                    "log_path": entry.log_path,
                    "report_txt_path": entry.report_txt_path,
                    "report_html_path": entry.report_html_path,
                }
            )
        return rows
    except Exception as exc:
        return [{"error": str(exc)}]


def _system_status_snapshot(translator: object | None = None) -> list[dict[str, str]]:
    try:
        from .status_dashboard import collect_system_status

        profile = detect_windows_profile()
        return [
            {
                "name": _localized_check_name(item.name, translator),
                "status": _localized_status_text(item.status, translator),
                "severity": item.severity,
                "severity_label": _localized_severity(item.severity, translator),
                "detail": _localized_detail_text(item.detail, translator),
            }
            for item in collect_system_status(profile)
        ]
    except Exception as exc:
        return [{
            "name": _t(translator, "system_status.short", "Systemstatus"),
            "status": _t(translator, "status.error", "Fehler"),
            "severity": "error",
            "severity_label": _t(translator, "status.error", "Fehler"),
            "detail": str(exc),
        }]


def create_diagnostic_package(session_output: str = "", translator: object | None = None) -> Path:
    """Create a support package with logs, reports, history and quick system status.

    No arbitrary personal folders are collected. The package stays inside the
    app's own data/log/report/history scope plus technical runtime metadata.
    """
    translator = _support_translator(translator)
    from .command_catalog import CATEGORIES, COMMANDS

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    diag_dir = DATA_DIR / "diagnosepakete"
    diag_dir.mkdir(parents=True, exist_ok=True)
    created_at = datetime.now()
    package_path = allocate_report_path(
        diag_dir,
        "Sioni_Windows_Toolkit_Pro_Diagnosepaket",
        ".zip",
        when=created_at,
    )

    profile = detect_windows_profile()
    history_rows = _history_snapshot(limit=20)
    system_status_rows = _system_status_snapshot(translator)

    system_info = {
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "created": created_at.isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "windows_profile": {
            "key": profile.key,
            "label": localized_os_label(profile.label, translator),
            "version_text": profile.version_text,
            "build": profile.build,
            "runtime_supported": profile.supported_runtime,
            "note": localized_compat_note(profile.note, translator),
        },
        "python_version": platform.python_version(),
        "executable": sys.executable,
        "pid": os.getpid(),
        "data_dir": str(DATA_DIR),
        "log_dir": str(LOG_DIR),
        "report_dir": str(REPORT_DIR),
        "history_db": str(HISTORY_DB),
        "disk": _safe_disk_info(),
        "system_status": system_status_rows,
        "history_snapshot_count": len(history_rows),
    }

    command_summary_lines = [
        f"{APP_NAME} {APP_VERSION}",
        _t(translator, "diagnostics.command_catalog.title", "Befehlskatalog"),
        "=" * 72,
        _t(translator, "diagnostics.command_catalog.categories", "Kategorien: {count}", count=len(CATEGORIES)),
        _t(translator, "diagnostics.command_catalog.commands", "Befehle: {count}", count=len(COMMANDS)),
        "",
    ]
    for spec in COMMANDS:
        command_summary_lines.append(f"[{category_label(spec.category, translator)}] {localized_command_title(spec, translator)}")
        command_summary_lines.append(f"  ID: {spec.id}")
        compat = compatibility_for(spec.id, profile.key)
        command_summary_lines.append(_t(
            translator,
            "diagnostics.command_catalog.meta",
            "  Risiko: {risk} / Modus: {mode} / Admin: {admin}",
            risk=_localized_risk(spec.risk, translator),
            mode=spec.run_mode,
            admin=_localized_bool(spec.admin_required, translator),
        ))
        command_summary_lines.append(_t(
            translator,
            "diagnostics.command_catalog.compatibility",
            "  OS-Kompatibilität aktuelles System: {profile}: {status} - {note}",
            profile=localized_os_label(profile.label, translator),
            status=localized_compat_status(compat.status, translator),
            note=localized_compat_note(compat.note, translator),
        ))
        command_summary_lines.append(_t(translator, "diagnostics.command_catalog.command_line", "  Befehle: {commands}", commands=" && ".join(spec.commands)))
        command_summary_lines.append("")

    status_lines = [_t(translator, "diagnostics.system_status.title", "Systemstatus-Dashboard Snapshot"), "=" * 72, ""]
    for status_row in system_status_rows:
        status_lines.append(_t(
            translator,
            "diagnostics.system_status.row",
            "{name}: {status} [{severity}]",
            name=status_row.get("name"),
            status=status_row.get("status"),
            severity=status_row.get("severity_label") or status_row.get("severity"),
        ))
        status_lines.append(f"  {status_row.get('detail')}")
        status_lines.append("")

    history_lines = [_t(translator, "diagnostics.history.title", "Letzte Verlaufseinträge"), "=" * 72, ""]
    for history_row in history_rows:
        if "error" in history_row:
            history_lines.append(_t(translator, "diagnostics.history.error", "Fehler: {error}", error=history_row["error"]))
            continue
        history_lines.append(_t(
            translator,
            "diagnostics.history.row",
            "#{id} {started_at} - {command} / Exit {exit_code} / {status}",
            id=history_row["id"],
            started_at=history_row["started_at"],
            command=history_row["command"],
            exit_code=history_row["exit_code"],
            status=history_row["status"],
        ))
        history_lines.append(_t(
            translator,
            "diagnostics.history.meta",
            "  Kategorie: {category} / Risiko: {risk} / Auswertung: {analysis} ({level})",
            category=category_label(str(history_row["category"]), translator),
            risk=_localized_risk(history_row["risk"], translator),
            analysis=history_row["analysis_title"],
            level=history_row["analysis_level"],
        ))
        if history_row.get("recommendation"):
            history_lines.append(_t(translator, "diagnostics.history.recommendation", "  Empfehlung: {recommendation}", recommendation=history_row["recommendation"]))
        if history_row.get("log_path"):
            history_lines.append(_t(translator, "diagnostics.history.log", "  Log: {path}", path=history_row["log_path"]))
        if history_row.get("report_html_path"):
            history_lines.append(_t(translator, "diagnostics.history.html_report", "  HTML-Bericht: {path}", path=history_row["report_html_path"]))
        history_lines.append("")

    with atomic_zip_output(package_path) as zf:
        _safe_write_text_to_zip(zf, "system_info.json", json.dumps(system_info, ensure_ascii=False, indent=2))
        _safe_write_text_to_zip(zf, "system_status.txt", "\n".join(status_lines))
        _safe_write_text_to_zip(zf, "history_snapshot.json", json.dumps(history_rows, ensure_ascii=False, indent=2))
        _safe_write_text_to_zip(zf, "history_snapshot.txt", "\n".join(history_lines))
        _safe_write_text_to_zip(zf, "command_catalog.txt", "\n".join(command_summary_lines))
        if session_output.strip():
            _safe_write_text_to_zip(zf, "current_output_panel.txt", session_output)

        # Current SQLite history DB: useful for reproducing the history view, kept inside app-owned data.
        _safe_add_file(zf, HISTORY_DB, "history/history.sqlite")

        for log_file in _latest_files(LOG_DIR, ("*.log",), limit=8):
            try:
                zf.write(log_file, f"logs/{log_file.name}")
                _safe_write_text_to_zip(zf, f"logs_tail/{log_file.stem}_tail.txt", _tail_text(log_file, translator=translator))
            except Exception:
                _note_fallback()

        for report_file in _latest_files(REPORT_DIR, ("*.txt", "*.html"), limit=8):
            _safe_add_file(zf, report_file, f"reports/{report_file.name}")

        for subdir_name in ("verlauf_berichte", "verlauf_exporte"):
            subdir = DATA_DIR / subdir_name
            for file_path in _latest_files(subdir, ("*.txt", "*.html"), limit=6):
                _safe_add_file(zf, file_path, f"{subdir_name}/{file_path.name}")

    return package_path
