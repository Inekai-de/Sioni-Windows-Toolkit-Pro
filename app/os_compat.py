from __future__ import annotations

from .recovery_log import note as _note_fallback
from dataclasses import dataclass
import ctypes
import platform
from typing import Any


OS_KEYS: tuple[str, ...] = ("win11", "win10", "win81", "win8", "win7")
OS_LABELS: dict[str, str] = {
    "win11": "Windows 11",
    "win10": "Windows 10",
    "win81": "Windows 8.1",
    "win8": "Windows 8",
    "win7": "Windows 7",
    "unknown": "Windows unbekannt",
    "other": "Nicht-Windows",
}

STATUS_FULL = "voll"
STATUS_PARTIAL = "teilweise"
STATUS_UNSUPPORTED = "nicht unterstützt"
STATUS_WINRE = "nur WinRE/Recovery"
STATUS_UNKNOWN = "unbekannt"

STATUS_SORT = {
    STATUS_FULL: 0,
    STATUS_PARTIAL: 1,
    STATUS_WINRE: 2,
    STATUS_UNKNOWN: 3,
    STATUS_UNSUPPORTED: 4,
}

STATUS_SHORT = {
    STATUS_FULL: "OK",
    STATUS_PARTIAL: "TEILW.",
    STATUS_UNSUPPORTED: "NEIN",
    STATUS_WINRE: "WINRE",
    STATUS_UNKNOWN: "?",
}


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


_OS_LABEL_KEYS: dict[str, str] = {
    "Windows unbekannt": "os.label.windows_unknown",
    "Nicht-Windows": "os.label.non_windows",
}

_COMPAT_STATUS_KEYS: dict[str, str] = {
    STATUS_FULL: "compat.status.full",
    STATUS_PARTIAL: "compat.status.partial",
    STATUS_UNSUPPORTED: "compat.status.unsupported",
    STATUS_WINRE: "compat.status.winre",
    STATUS_UNKNOWN: "compat.status.unknown",
}

_COMPAT_NOTE_KEYS: dict[str, str] = {
    'Windows 11 ab 22H2 mit Update Februar 2024 oder neuer; auf verwalteten Geräten möglicherweise nicht verfügbar.': 'compat.note.repair_install_conditional',
    'Diese Reparatur-Neuinstallation über Windows Update gibt es nur unter Windows 11.': 'compat.note.repair_install_win11_only',
    "Die Reparaturbefehle sind für Windows gedacht.": "compat.note.repairs_windows_only",
    "Aktuelles Zielsystem für diese App.": "compat.note.current_target_system",
    "App-Laufzeit grundsätzlich passend; Windows 10 ist außerhalb des normalen Supports.": "compat.note.win10_runtime_supported_out_of_normal_support",
    "Befehlskompatibilität wird angezeigt; die aktuelle PySide6/Qt6-App ist nicht als Legacy-Build für Windows 8.1 gedacht.": "compat.note.win81_runtime_legacy_not_target",
    "Befehlskompatibilität wird angezeigt; die aktuelle PySide6/Qt6-App ist nicht als Legacy-Build für Windows 8 gedacht.": "compat.note.win8_runtime_legacy_not_target",
    "Befehlskompatibilität wird angezeigt; die aktuelle PySide6/Qt6-App ist nicht als Legacy-Build für Windows 7 gedacht.": "compat.note.win7_runtime_legacy_not_target",
    "Windows-Version nicht eindeutig einer unterstützten Generation zugeordnet.": "compat.note.windows_generation_unknown",
    "Windows-Version konnte nicht sicher erkannt werden.": "compat.note.windows_detection_failed",
    "Unter dieser Windows-Generation regulär einsetzbar.": "compat.note.regularly_usable_on_windows_generation",
    "/CheckHealth für das laufende Online-Image ist unter Windows 7 nicht verfügbar.": "compat.note.dism_checkhealth_no_win7",
    "/ScanHealth für das laufende Online-Image ist unter Windows 7 nicht verfügbar.": "compat.note.dism_scanhealth_no_win7",
    "/RestoreHealth für das laufende Online-Image ist unter Windows 7 nicht verfügbar; dort eher System Update Readiness Tool/CheckSUR und SFC verwenden.": "compat.note.dism_restorehealth_no_win7",
    "DISM /RestoreHealth fällt unter Windows 7 weg; SFC bleibt einsetzbar.": "compat.note.standard_repair_win7_no_restorehealth",
    "/AnalyzeComponentStore ist erst ab Windows 8.1/Server 2012 R2 sinnvoll verfügbar.": "compat.note.analyze_componentstore_win81_plus",
    "/AnalyzeComponentStore ist unter Windows 7 nicht verfügbar.": "compat.note.analyze_componentstore_no_win7",
    "/StartComponentCleanup ist unter Windows 7 nicht verfügbar.": "compat.note.start_componentcleanup_no_win7",
    "/ResetBase ist erst ab Windows 8.1/Server 2012 R2 sinnvoll verfügbar.": "compat.note.resetbase_win81_plus",
    "/ResetBase ist unter Windows 7 nicht verfügbar.": "compat.note.resetbase_no_win7",
    "chkdsk /scan ist unter Windows 7 nicht verfügbar; dort chkdsk ohne /scan bzw. /f nach Neustart verwenden.": "compat.note.chkdsk_scan_no_win7",
    "UsoClient StartInteractiveScan ist für diesen Schnellstart primär Windows 10/11-orientiert; ältere Systeme nutzen andere Update-Mechanismen.": "compat.note.usoclient_modern_windows_only",
    "Windows 7 nutzt andere Update-Mechanismen; dieser Schnellstart ist für Windows 10/11 gedacht.": "compat.note.win7_update_mechanisms_differ",
    "Dienste/Cachepfade passen grundsätzlich; Update-Backend und Supportstatus alter Windows-Versionen beachten.": "compat.note.update_reset_old_windows_caution",
    "Dienste/Cachepfade passen grundsätzlich; alte Update-Komponenten und fehlender Support können separate Maßnahmen brauchen.": "compat.note.update_reset_win7_old_components",
    "Update-Reset und DISM/SFC sind grundsätzlich möglich; alte Update-Backends können Zusatzschritte brauchen.": "compat.note.update_repair_old_backend_extra_steps",
    "Update-Reset und SFC sind möglich; DISM /RestoreHealth ist unter Windows 7 nicht passend.": "compat.note.update_repair_win7_no_restorehealth",
    "Windows 7 hat keinen Microsoft Store im Windows-8/10/11-Sinn.": "compat.note.win7_no_modern_store",
    "AppX existiert, Reset-AppxPackage ist je nach PowerShell/AppX-Modul nicht zuverlässig vorhanden.": "compat.note.appx_reset_module_dependent",
    "Windows 7 hat keine modernen AppX-/Store-Pakete.": "compat.note.win7_no_appx_store_packages",
    "AppX-Neuregistrierung ist möglich, Paketnamen und App-Struktur unterscheiden sich aber deutlich von Windows 10/11.": "compat.note.appx_reregister_old_windows_differs",
    "Nur in der Windows-Wiederherstellungsumgebung verwenden; im laufenden Windows absichtlich nur kopierbar.": "compat.note.winre_only_copy_in_running_windows",
    "Unter Windows 7 klassisch in WinRE/Systemreparaturumgebung einsetzbar; im laufenden Windows absichtlich nur kopierbar.": "compat.note.win7_winre_copy_only",
    "Nur gezielt in WinRE/Recovery verwenden, nachdem Windows- und EFI-Partition sicher identifiziert wurden.": "compat.note.bcdboot_winre_identify_partitions",
    "Nur gezielt in WinRE/Recovery verwenden; UEFI/Legacy-Bootmodus vorher prüfen.": "compat.note.bcdboot_winre_check_boot_mode",
    "Windows 7 kann BCDboot nutzen, aber /f UEFI hängt stark von Installationsmedium, Bootmodus und Partitionslayout ab.": "compat.note.win7_bcdboot_uefi_caution",
    "shutdown /r /o für erweiterte Startoptionen ist unter Windows 7 nicht verfügbar.": "compat.note.advanced_startup_no_win7",
    "systemreset/PC zurücksetzen gehört nicht zum klassischen Windows-7-Reparaturmodell.": "compat.note.systemreset_no_win7",
    "Battery Report ist grundsätzlich verfügbar; Detailtiefe hängt vom Gerät/Akku ab.": "compat.note.battery_report_device_dependent",
    "powercfg /batteryreport ist unter Windows 7 nicht regulär verfügbar.": "compat.note.batteryreport_no_win7",
    "Sleep Study ist vor allem für Modern-Standby-/Connected-Standby-Geräte relevant.": "compat.note.sleepstudy_modern_standby",
    "Sleep Study kann je nach Gerät/Edition fehlen oder nur eingeschränkt aussagekräftig sein.": "compat.note.sleepstudy_limited_by_device",
    "powercfg /sleepstudy ist unter Windows 7 nicht verfügbar.": "compat.note.sleepstudy_no_win7",
    "winget ist unter Windows 10 verfügbar, wenn der App Installer/Windows Package Manager installiert ist.": "compat.note.winget_win10_if_app_installer",
    "winget gehört nicht regulär zu Windows 8.1.": "compat.note.winget_no_win81",
    "winget gehört nicht regulär zu Windows 8.": "compat.note.winget_no_win8",
    "winget gehört nicht regulär zu Windows 7.": "compat.note.winget_no_win7",
    "Ältere Verwaltungstools sind vorhanden, Name und Inhalt unterscheiden sich aber von Windows 10/11.": "compat.note.legacy_admin_tools_differ",
    "Klassische Verwaltungstools sind vorhanden, Name und Inhalt unterscheiden sich aber deutlich von Windows 10/11.": "compat.note.classic_admin_tools_differ_win7",
    "Systemsteuerung vorhanden, Oberfläche und Unterbereiche unterscheiden sich von Windows 10/11.": "compat.note.control_panel_different_old_windows",
    "Programme und Features vorhanden; moderne Apps/Store-Apps werden je nach Version anders verwaltet.": "compat.note.programs_features_modern_apps_differ",
    "Restart-NetAdapter hängt auf älteren Windows-Versionen vom verfügbaren NetAdapter-PowerShell-Modul ab.": "compat.note.restart_netadapter_module_dependent",
    "Restart-NetAdapter steht unter Windows 7 nicht als regulärer NetAdapter-Cmdlet-Pfad zur Verfügung.": "compat.note.restart_netadapter_no_win7",
    "Der Windows-Drahtlosnetzwerkbericht über netsh wlan show wlanreport wird für Windows 10/11 freigegeben.": "compat.note.wlanreport_win10_11_only",
    "Die aktuelle Plattform wurde nicht sicher als unterstützte Windows-Generation erkannt.": "compat.note.current_platform_not_detected_supported_windows",
    "Für diese Windows-Version ist kein Eintrag hinterlegt.": "compat.note.no_entry_for_this_windows_version",
}


def localized_os_label(label: str, translator: Any | None = None) -> str:
    return _t(translator, _OS_LABEL_KEYS.get(label, ""), label) if label in _OS_LABEL_KEYS else label


def localized_compat_status(status: str, translator: Any | None = None) -> str:
    return _t(translator, _COMPAT_STATUS_KEYS.get(status, ""), status) if status in _COMPAT_STATUS_KEYS else status


def localized_compat_note(note: str, translator: Any | None = None) -> str:
    text = str(note or "")
    key = _COMPAT_NOTE_KEYS.get(text)
    if key:
        return _t(translator, key, text)
    return text


def localized_runtime_note(translator: Any | None = None) -> str:
    return _t(translator, "compat.note.app_runtime_note", APP_RUNTIME_NOTE)


@dataclass(frozen=True)
class WindowsProfile:
    key: str
    label: str
    version_text: str
    build: int | None = None
    supported_runtime: bool = True
    note: str = ""


@dataclass(frozen=True)
class CompatibilityEntry:
    status: str
    note: str = ""


def detect_windows_profile() -> WindowsProfile:
    """Detect the Windows generation without relying on version-lied APIs.

    RtlGetVersion is used because older Win32 version APIs may return compatibility
    values depending on application manifests. If detection fails, we still return
    a safe unknown profile instead of crashing the app.
    """
    if platform.system().lower() != "windows":
        return WindowsProfile(
            key="other",
            label="Nicht-Windows",
            version_text=platform.platform(),
            supported_runtime=False,
            note="Die Reparaturbefehle sind für Windows gedacht.",
        )

    try:
        class RTL_OSVERSIONINFOEXW(ctypes.Structure):
            _fields_ = [
                ("dwOSVersionInfoSize", ctypes.c_ulong),
                ("dwMajorVersion", ctypes.c_ulong),
                ("dwMinorVersion", ctypes.c_ulong),
                ("dwBuildNumber", ctypes.c_ulong),
                ("dwPlatformId", ctypes.c_ulong),
                ("szCSDVersion", ctypes.c_wchar * 128),
                ("wServicePackMajor", ctypes.c_ushort),
                ("wServicePackMinor", ctypes.c_ushort),
                ("wSuiteMask", ctypes.c_ushort),
                ("wProductType", ctypes.c_byte),
                ("wReserved", ctypes.c_byte),
            ]

        info = RTL_OSVERSIONINFOEXW()
        info.dwOSVersionInfoSize = ctypes.sizeof(info)
        status = ctypes.windll.ntdll.RtlGetVersion(ctypes.byref(info))
        if status != 0:
            raise OSError(f"RtlGetVersion lieferte Status {status}")
        major = int(info.dwMajorVersion)
        minor = int(info.dwMinorVersion)
        build = int(info.dwBuildNumber)
        sp = str(info.szCSDVersion).strip()
        version_text = f"{major}.{minor}.{build}" + (f" {sp}" if sp else "")
        if major == 10 and build >= 22000:
            return WindowsProfile("win11", "Windows 11", version_text, build, True, "Aktuelles Zielsystem für diese App.")
        if major == 10:
            return WindowsProfile("win10", "Windows 10", version_text, build, True, "App-Laufzeit grundsätzlich passend; Windows 10 ist außerhalb des normalen Supports.")
        if major == 6 and minor == 3:
            return WindowsProfile("win81", "Windows 8.1", version_text, build, False, "Befehlskompatibilität wird angezeigt; die aktuelle PySide6/Qt6-App ist nicht als Legacy-Build für Windows 8.1 gedacht.")
        if major == 6 and minor == 2:
            return WindowsProfile("win8", "Windows 8", version_text, build, False, "Befehlskompatibilität wird angezeigt; die aktuelle PySide6/Qt6-App ist nicht als Legacy-Build für Windows 8 gedacht.")
        if major == 6 and minor == 1:
            return WindowsProfile("win7", "Windows 7", version_text, build, False, "Befehlskompatibilität wird angezeigt; die aktuelle PySide6/Qt6-App ist nicht als Legacy-Build für Windows 7 gedacht.")
        return WindowsProfile("unknown", f"Windows {version_text}", version_text, build, False, "Windows-Version nicht eindeutig einer unterstützten Generation zugeordnet.")
    except Exception:
        text = platform.platform()
        return WindowsProfile("unknown", "Windows unbekannt", text, None, False, "Windows-Version konnte nicht sicher erkannt werden.")


def _full(note: str = "Unter dieser Windows-Generation regulär einsetzbar.") -> CompatibilityEntry:
    return CompatibilityEntry(STATUS_FULL, note)


def _partial(note: str) -> CompatibilityEntry:
    return CompatibilityEntry(STATUS_PARTIAL, note)


def _no(note: str) -> CompatibilityEntry:
    return CompatibilityEntry(STATUS_UNSUPPORTED, note)


def _winre(note: str) -> CompatibilityEntry:
    return CompatibilityEntry(STATUS_WINRE, note)


DEFAULT_FULL = {key: _full() for key in OS_KEYS}


def _compat(
    *,
    win11: CompatibilityEntry | None = None,
    win10: CompatibilityEntry | None = None,
    win81: CompatibilityEntry | None = None,
    win8: CompatibilityEntry | None = None,
    win7: CompatibilityEntry | None = None,
) -> dict[str, CompatibilityEntry]:
    return {
        "win11": win11 or _full(),
        "win10": win10 or _full(),
        "win81": win81 or _full(),
        "win8": win8 or _full(),
        "win7": win7 or _full(),
    }


# Fachliche Kompatibilitätsmatrix für die aktuell enthaltenen Befehle.
# Sie bewertet Befehle, nicht den GUI-Unterbau. Die GUI selbst ist als Qt6/PySide6-App
# primär für Windows 10/11 gedacht.
COMMAND_OS_COMPAT: dict[str, dict[str, CompatibilityEntry]] = {
    # DISM Online-CleanupHealth: Windows 8+; Windows 7 kennt diese Online-Reparaturform nicht.
    "dism_checkhealth": _compat(win7=_no("/CheckHealth für das laufende Online-Image ist unter Windows 7 nicht verfügbar.")),
    "dism_scanhealth": _compat(win7=_no("/ScanHealth für das laufende Online-Image ist unter Windows 7 nicht verfügbar.")),
    "dism_restorehealth": _compat(win7=_no("/RestoreHealth für das laufende Online-Image ist unter Windows 7 nicht verfügbar; dort eher System Update Readiness Tool/CheckSUR und SFC verwenden.")),
    "standard_repair_sequence": _compat(win7=_partial("DISM /RestoreHealth fällt unter Windows 7 weg; SFC bleibt einsetzbar.")),

    # Komponentenstore-Wartung: je nach Generation unterschiedlich.
    "component_analyze": _compat(
        win8=_no("/AnalyzeComponentStore ist erst ab Windows 8.1/Server 2012 R2 sinnvoll verfügbar."),
        win7=_no("/AnalyzeComponentStore ist unter Windows 7 nicht verfügbar."),
    ),
    "component_cleanup": _compat(win7=_no("/StartComponentCleanup ist unter Windows 7 nicht verfügbar.")),
    "component_cleanup_resetbase": _compat(
        win8=_no("/ResetBase ist erst ab Windows 8.1/Server 2012 R2 sinnvoll verfügbar."),
        win7=_no("/ResetBase ist unter Windows 7 nicht verfügbar."),
    ),

    # SFC ist über diese Generationen grundsätzlich vorhanden.
    "sfc_verifyonly": _compat(),
    "sfc_scannow": _compat(),

    # CHKDSK /scan kam mit moderner Onlineprüfung ab Windows 8; /f und /r sind klassisch.
    "chkdsk_scan": _compat(win7=_no("chkdsk /scan ist unter Windows 7 nicht verfügbar; dort chkdsk ohne /scan bzw. /f nach Neustart verwenden.")),
    "chkdsk_f_terminal": _compat(),
    "chkdsk_r_terminal": _compat(),

    # Update-Reset: Grundsätzlich ähnlich, aber alte Systeme haben andere Support-/Update-Realitäten.
    "windows_update_interactive_scan": _compat(
        win81=_no("UsoClient StartInteractiveScan ist für diesen Schnellstart primär Windows 10/11-orientiert; ältere Systeme nutzen andere Update-Mechanismen."),
        win8=_no("UsoClient StartInteractiveScan ist für diesen Schnellstart primär Windows 10/11-orientiert; ältere Systeme nutzen andere Update-Mechanismen."),
        win7=_no("Windows 7 nutzt andere Update-Mechanismen; dieser Schnellstart ist für Windows 10/11 gedacht."),
    ),
    "update_reset": _compat(
        win81=_partial("Dienste/Cachepfade passen grundsätzlich; Update-Backend und Supportstatus alter Windows-Versionen beachten."),
        win8=_partial("Dienste/Cachepfade passen grundsätzlich; Update-Backend und Supportstatus alter Windows-Versionen beachten."),
        win7=_partial("Dienste/Cachepfade passen grundsätzlich; alte Update-Komponenten und fehlender Support können separate Maßnahmen brauchen."),
    ),
    "update_repair_sequence": _compat(
        win81=_partial("Update-Reset und DISM/SFC sind grundsätzlich möglich; alte Update-Backends können Zusatzschritte brauchen."),
        win8=_partial("Update-Reset und DISM/SFC sind grundsätzlich möglich; alte Update-Backends können Zusatzschritte brauchen."),
        win7=_partial("Update-Reset und SFC sind möglich; DISM /RestoreHealth ist unter Windows 7 nicht passend."),
    ),

    # Netzwerktools.
    "flush_dns": _compat(),
    "renew_ip": _compat(),
    "winsock_reset": _compat(),
    "tcpip_reset": _compat(),
    "network_full_reset": _compat(),
    "winhttp_proxy_reset": _compat(),
    "ipconfig_all": _compat(),

    # Store/AppX.
    "store_wsreset": _compat(win7=_no("Windows 7 hat keinen Microsoft Store im Windows-8/10/11-Sinn.")),
    "store_reset_package": _compat(
        win81=_partial("AppX existiert, Reset-AppxPackage ist je nach PowerShell/AppX-Modul nicht zuverlässig vorhanden."),
        win8=_partial("AppX existiert, Reset-AppxPackage ist je nach PowerShell/AppX-Modul nicht zuverlässig vorhanden."),
        win7=_no("Windows 7 hat keine modernen AppX-/Store-Pakete."),
    ),
    "apps_register_all": _compat(
        win81=_partial("AppX-Neuregistrierung ist möglich, Paketnamen und App-Struktur unterscheiden sich aber deutlich von Windows 10/11."),
        win8=_partial("AppX-Neuregistrierung ist möglich, Paketnamen und App-Struktur unterscheiden sich aber deutlich von Windows 10/11."),
        win7=_no("Windows 7 hat keine modernen AppX-/Store-Pakete."),
    ),

    # Boot/Recovery.
    "windows_repair_install": _compat(
        win11=_partial('Windows 11 ab 22H2 mit Update Februar 2024 oder neuer; auf verwalteten Geräten möglicherweise nicht verfügbar.'),
        win10=_no('Diese Reparatur-Neuinstallation über Windows Update gibt es nur unter Windows 11.'),
        win81=_no('Diese Reparatur-Neuinstallation über Windows Update gibt es nur unter Windows 11.'),
        win8=_no('Diese Reparatur-Neuinstallation über Windows Update gibt es nur unter Windows 11.'),
        win7=_no('Diese Reparatur-Neuinstallation über Windows Update gibt es nur unter Windows 11.'),
    ),
    "bootrec_classic": _compat(
        win11=_winre("Nur in der Windows-Wiederherstellungsumgebung verwenden; im laufenden Windows absichtlich nur kopierbar."),
        win10=_winre("Nur in der Windows-Wiederherstellungsumgebung verwenden; im laufenden Windows absichtlich nur kopierbar."),
        win81=_winre("Nur in der Windows-Wiederherstellungsumgebung verwenden; im laufenden Windows absichtlich nur kopierbar."),
        win8=_winre("Nur in der Windows-Wiederherstellungsumgebung verwenden; im laufenden Windows absichtlich nur kopierbar."),
        win7=_winre("Unter Windows 7 klassisch in WinRE/Systemreparaturumgebung einsetzbar; im laufenden Windows absichtlich nur kopierbar."),
    ),
    "bcdboot_uefi": _compat(
        win11=_winre("Nur gezielt in WinRE/Recovery verwenden, nachdem Windows- und EFI-Partition sicher identifiziert wurden."),
        win10=_winre("Nur gezielt in WinRE/Recovery verwenden, nachdem Windows- und EFI-Partition sicher identifiziert wurden."),
        win81=_winre("Nur gezielt in WinRE/Recovery verwenden; UEFI/Legacy-Bootmodus vorher prüfen."),
        win8=_winre("Nur gezielt in WinRE/Recovery verwenden; UEFI/Legacy-Bootmodus vorher prüfen."),
        win7=_partial("Windows 7 kann BCDboot nutzen, aber /f UEFI hängt stark von Installationsmedium, Bootmodus und Partitionslayout ab."),
    ),
    "advanced_startup": _compat(win7=_no("shutdown /r /o für erweiterte Startoptionen ist unter Windows 7 nicht verfügbar.")),
    "rstrui": _compat(),
    "system_reset": _compat(win7=_no("systemreset/PC zurücksetzen gehört nicht zum klassischen Windows-7-Reparaturmodell.")),
    "plain_restart": _compat(),


    # Energie & Akku / powercfg.
    "powercfg_batteryreport": _compat(
        win81=_partial("Battery Report ist grundsätzlich verfügbar; Detailtiefe hängt vom Gerät/Akku ab."),
        win8=_partial("Battery Report ist grundsätzlich verfügbar; Detailtiefe hängt vom Gerät/Akku ab."),
        win7=_no("powercfg /batteryreport ist unter Windows 7 nicht regulär verfügbar."),
    ),
    "powercfg_energy": _compat(),
    "powercfg_sleepstudy": _compat(
        win81=_partial("Sleep Study ist vor allem für Modern-Standby-/Connected-Standby-Geräte relevant."),
        win8=_partial("Sleep Study kann je nach Gerät/Edition fehlen oder nur eingeschränkt aussagekräftig sein."),
        win7=_no("powercfg /sleepstudy ist unter Windows 7 nicht verfügbar."),
    ),
    "powercfg_sleepstates": _compat(),
    "powercfg_lastwake": _compat(),
    "powercfg_waketimers": _compat(),
    "powercfg_requests": _compat(),
    "powercfg_wake_armed": _compat(),
    "powercfg_current_scheme": _compat(),


    # Soforthilfe.
    "quick_safe_mode": _compat(
        win81=_no("Dieser geführte Neustart ist für Windows 10/11 vorgesehen."),
        win8=_no("Dieser geführte Neustart ist für Windows 10/11 vorgesehen."),
        win7=_no("Dieser geführte Neustart ist für Windows 10/11 vorgesehen."),
    ),
    "quick_graphics_reset": _compat(
        win81=_no("Die integrierte Soforthilfe wird nur für Windows 10/11 freigegeben."),
        win8=_no("Die integrierte Soforthilfe wird nur für Windows 10/11 freigegeben."),
        win7=_no("Die integrierte Soforthilfe wird nur für Windows 10/11 freigegeben."),
    ),
    "quick_audio_restart": _compat(),
    "quick_print_spooler_restart": _compat(),
    "quick_time_resync": _compat(),
    "quick_hardware_rescan": _compat(
        win10=_partial("pnputil /scan-devices ist ab Windows 10 Version 2004 verfügbar."),
        win81=_no("pnputil /scan-devices ist in dieser Form nicht verfügbar."),
        win8=_no("pnputil /scan-devices ist in dieser Form nicht verfügbar."),
        win7=_no("pnputil /scan-devices ist in dieser Form nicht verfügbar."),
    ),
    "quick_clipboard_clear": _compat(),
    "quick_network_adapters_restart": _compat(
        win81=_partial("Restart-NetAdapter hängt auf älteren Windows-Versionen vom verfügbaren NetAdapter-PowerShell-Modul ab."),
        win8=_partial("Restart-NetAdapter hängt auf älteren Windows-Versionen vom verfügbaren NetAdapter-PowerShell-Modul ab."),
        win7=_no("Restart-NetAdapter steht unter Windows 7 nicht als regulärer NetAdapter-Cmdlet-Pfad zur Verfügung."),
    ),
    "quick_search_service_restart": _compat(),
    "quick_update_services_restart": _compat(),
    "quick_wlan_report": _compat(
        win81=_no("Der Windows-Drahtlosnetzwerkbericht über netsh wlan show wlanreport wird für Windows 10/11 freigegeben."),
        win8=_no("Der Windows-Drahtlosnetzwerkbericht über netsh wlan show wlanreport wird für Windows 10/11 freigegeben."),
        win7=_no("Der Windows-Drahtlosnetzwerkbericht über netsh wlan show wlanreport wird für Windows 10/11 freigegeben."),
    ),
    "quick_display_mode": _compat(),
    "quick_wlan_status": _compat(),
    "quick_wlan_driver_info": _compat(),
    "quick_dns_register": _compat(),
    "quick_winhttp_proxy_show": _compat(),
    "quick_route_table": _compat(),
    "quick_arp_table": _compat(),
    "quick_net_connections": _compat(),
    "quick_sound_panel": _compat(),
    "quick_network_panel": _compat(),

    # Schnellzugriff & Wartung.
    "quick_calc": _compat(),
    "quick_notepad": _compat(),
    "quick_winver": _compat(),
    "quick_taskmgr": _compat(),
    "quick_regedit": _compat(),
    "quick_restart_explorer": _compat(),
    "quick_shutdown_force": _compat(),
    "quick_restart_force": _compat(),
    "quick_cleanmgr": _compat(),
    "winget_list": _compat(
        win10=_partial("winget ist unter Windows 10 verfügbar, wenn der App Installer/Windows Package Manager installiert ist."),
        win81=_no("winget gehört nicht regulär zu Windows 8.1."),
        win8=_no("winget gehört nicht regulär zu Windows 8."),
        win7=_no("winget gehört nicht regulär zu Windows 7."),
    ),
    "winget_upgrade_all": _compat(
        win10=_partial("winget ist unter Windows 10 verfügbar, wenn der App Installer/Windows Package Manager installiert ist."),
        win81=_no("winget gehört nicht regulär zu Windows 8.1."),
        win8=_no("winget gehört nicht regulär zu Windows 8."),
        win7=_no("winget gehört nicht regulär zu Windows 7."),
    ),

    # Diagnose/Systemwerkzeuge.
    "reliability_monitor": _compat(),
    "eventviewer": _compat(),
    "systeminfo": _compat(),
    "driverquery": _compat(),
    "memory_diagnostic": _compat(),
    "windows_tools_folder": _compat(
        win81=_partial("Ältere Verwaltungstools sind vorhanden, Name und Inhalt unterscheiden sich aber von Windows 10/11."),
        win8=_partial("Ältere Verwaltungstools sind vorhanden, Name und Inhalt unterscheiden sich aber von Windows 10/11."),
        win7=_partial("Klassische Verwaltungstools sind vorhanden, Name und Inhalt unterscheiden sich aber deutlich von Windows 10/11."),
    ),
    "control_panel_home": _compat(
        win81=_partial("Systemsteuerung vorhanden, Oberfläche und Unterbereiche unterscheiden sich von Windows 10/11."),
        win8=_partial("Systemsteuerung vorhanden, Oberfläche und Unterbereiche unterscheiden sich von Windows 10/11."),
        win7=_partial("Systemsteuerung vorhanden, Oberfläche und Unterbereiche unterscheiden sich von Windows 10/11."),
    ),
    "system_information": _compat(),
    "programs_features": _compat(
        win81=_partial("Programme und Features vorhanden; moderne Apps/Store-Apps werden je nach Version anders verwaltet."),
        win8=_partial("Programme und Features vorhanden; moderne Apps/Store-Apps werden je nach Version anders verwaltet."),
        win7=_partial("Programme und Features vorhanden; moderne Apps/Store-Apps werden je nach Version anders verwaltet."),
    ),
    "system_properties_advanced": _compat(),
    "device_manager": _compat(),
    "disk_management": _compat(),
    "services_console": _compat(),
    "task_scheduler": _compat(),
}


APP_RUNTIME_NOTE = (
    "Diese App-Version basiert auf PySide6/Qt6 und ist als Laufzeit primär für Windows 10/11 gedacht. "
    "Die Kompatibilitätsmatrix bewertet zusätzlich die Befehle für Windows 8.1, 8 und 7 als fachliche Referenz. "
    "Für echte Windows-7/8-Unterstützung wäre ein separater Legacy-Build mit Qt5/PySide2 oder einer einfacheren UI-Technik nötig."
)


def compatibility_for(command_id: str, os_key: str) -> CompatibilityEntry:
    matrix = COMMAND_OS_COMPAT.get(command_id, DEFAULT_FULL)
    if os_key in matrix:
        return matrix[os_key]
    if os_key in ("unknown", "other"):
        return CompatibilityEntry(STATUS_UNKNOWN, "Die aktuelle Plattform wurde nicht sicher als unterstützte Windows-Generation erkannt.")
    return CompatibilityEntry(STATUS_UNKNOWN, "Für diese Windows-Version ist kein Eintrag hinterlegt.")


def current_compatibility(command_id: str, profile: WindowsProfile | None = None) -> CompatibilityEntry:
    return compatibility_for(command_id, (profile or detect_windows_profile()).key)


def short_status(status: str) -> str:
    return STATUS_SHORT.get(status, "?")


def status_rank(status: str) -> int:
    return STATUS_SORT.get(status, 99)


def compatibility_table_rows(command_id: str, translator: Any | None = None) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for key in OS_KEYS:
        entry = compatibility_for(command_id, key)
        rows.append((
            localized_os_label(OS_LABELS[key], translator),
            localized_compat_status(entry.status, translator),
            localized_compat_note(entry.note, translator),
        ))
    return rows


def compatibility_summary_for_current_os(command_id: str, profile: WindowsProfile | None = None, translator: Any | None = None) -> str:
    profile = profile or detect_windows_profile()
    entry = compatibility_for(command_id, profile.key)
    if profile.key in OS_LABELS:
        label = localized_os_label(OS_LABELS[profile.key], translator)
    else:
        label = localized_os_label(profile.label, translator)
    status = localized_compat_status(entry.status, translator)
    note = localized_compat_note(entry.note, translator)
    return f"{label}: {status}" + (f" – {note}" if note else "")


def compatibility_warning_text(command_id: str, profile: WindowsProfile | None = None, translator: Any | None = None) -> str | None:
    profile = profile or detect_windows_profile()
    entry = compatibility_for(command_id, profile.key)
    if entry.status == STATUS_FULL:
        return None
    return _t(
        translator,
        "compat.warning.current_os",
        "Erkannte Windows-Version: {label}\nKompatibilität dieses Eintrags: {status}\n\n{note}",
        label=localized_os_label(profile.label, translator),
        status=localized_compat_status(entry.status, translator),
        note=localized_compat_note(entry.note, translator) or _t(translator, "compat.note.no_detail", "Keine Detailnotiz hinterlegt."),
    )
