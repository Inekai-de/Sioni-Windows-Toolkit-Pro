from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import html
import os
import platform
import shutil
import socket
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import ContextVar
from threading import Lock

_CANCEL_CHECK = ContextVar("status_cancel_check", default=None)
_PROBE_DEADLINE = ContextVar("status_probe_deadline", default=None)

from .hardware_inventory import inventory, gpus, invalidate
from .admin_tools import is_admin, is_windows
from .app_info import APP_VERSION
from .history_store import recent_history
from .os_compat import WindowsProfile
from .runtime_paths import asset_dir
from .process_capture import run_captured_process

ASSET_DIR = asset_dir()


@dataclass(frozen=True)
class StatusItem:
    name: str
    status: str
    severity: str  # ok, info, warning, error
    detail: str


def _t(_key: str, default: str, **values: object) -> str:
    """Stable German fallback marker for status-dashboard raw values.

    The live UI and diagnostic package apply the active Translator in their
    rendering/export layer. This helper deliberately returns the raw fallback
    so status grouping, icon mapping and detection logic stay unchanged while
    the fallback text is explicitly tied to localization keys for the audit.
    """
    try:
        return str(default).format(**values)
    except Exception:
        return str(default)


def _run_quiet(command: list[str], timeout: float = 3.0) -> str:
    check = _CANCEL_CHECK.get()
    if check is not None and check():
        return ""
    deadline = _PROBE_DEADLINE.get()
    if deadline is not None:
        timeout = min(timeout, deadline - time.monotonic())
        if timeout <= 0:
            return ""
    try:
        completed = run_captured_process(command, timeout=timeout, cancel_requested=check)
        return completed.stdout + ("\n" if completed.stdout and completed.stderr else "") + completed.stderr
    except Exception:
        return ""


def _run_powershell(script: str, timeout: float = 8.0) -> str:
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


def _format_storage_size(num_bytes: int, *, force_tb: bool = False) -> str:
    """Format drive sizes for the German UI without changing the raw check logic."""
    try:
        value = float(num_bytes)
    except Exception:
        return "Unklar"
    if force_tb or value >= 1024 ** 4:
        amount = value / (1024 ** 4)
        text = f"{amount:.2f}".replace(".", ",").rstrip("0").rstrip(",")
        return f"{text} TB"
    amount = value / (1024 ** 3)
    if amount >= 100:
        return f"{int(round(amount))} GB"
    text = f"{amount:.1f}".replace(".", ",").rstrip("0").rstrip(",")
    return f"{text} GB"


def _format_memory_size(num_bytes: int) -> str:
    """Format RAM/VRAM values with one decimal place, matching Windows' Info page style."""
    try:
        value = float(num_bytes)
    except Exception:
        return "Unklar"
    if value >= 1024 ** 4:
        amount = value / (1024 ** 4)
        return f"{amount:.1f}".replace(".", ",") + " TB"
    amount = value / (1024 ** 3)
    return f"{amount:.1f}".replace(".", ",") + " GB"


def _parse_kv_line(raw: str) -> dict[str, str]:
    parts: dict[str, str] = {}
    for part in (raw or "").replace("\r", "").replace("\n", ";").split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip().upper()
        value = value.strip()
        if key:
            parts[key] = value
    return parts


def _hardware_processor_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Prozessor", "Unklar", "info", _t("dashboard.detail.only_windows_precise", "Nur unter Windows genauer prüfbar."))
    cpus=inventory().get('cpu',[])
    cpu=cpus[0] if cpus else {}
    data={"NAME":str(cpu.get('Name') or ''),"CORES":str(cpu.get('NumberOfCores') or ''),"LOGICAL":str(cpu.get('NumberOfLogicalProcessors') or ''),"CLOCK":str(cpu.get('MaxClockSpeed') or '')}
    name = data.get("NAME", "").strip()
    if not name:
        return StatusItem("Prozessor", "Unklar", "info", _t("dashboard.detail.cpu_read_failed", "CPU konnte über CIM Win32_Processor nicht zuverlässig gelesen werden."))
    cores = data.get("CORES", "").strip()
    logical = data.get("LOGICAL", "").strip()
    clock = data.get("CLOCK", "").strip()
    detail_parts = []
    if cores:
        detail_parts.append(f"{cores} Kerne")
    if logical:
        detail_parts.append(f"{logical} logische Prozessoren")
    if clock:
        try:
            ghz = int(float(clock)) / 1000.0
            detail_parts.append(f"{str(round(ghz, 2)).replace('.', ',')} GHz")
        except Exception:
            detail_parts.append(f"{clock} MHz")
    return StatusItem("Prozessor", name.replace("  ", " "), "ok", " · ".join(detail_parts) or _t("dashboard.detail.cpu_read_ok", "CPU-Name über Windows-CIM gelesen."))


def _hardware_memory_status() -> StatusItem:
    mods=inventory().get('memory',[])
    try:total=sum(int(m.get('Capacity') or 0) for m in mods)
    except (ValueError,TypeError):total=0
    if not total:return StatusItem("Arbeitsspeicher","Unklar","info",_t("dashboard.detail.memory_read_failed","RAM-Größe konnte über CIM nicht zuverlässig gelesen werden."))
    speeds=sorted({str(m.get('ConfiguredClockSpeed') or m.get('Speed')) for m in mods if m.get('ConfiguredClockSpeed') or m.get('Speed')})
    slots=sum(int(a.get("MemoryDevices") or 0) for a in inventory().get("arrays",[]))
    visible=inventory().get("visibleBytes")
    types=sorted({{24:"DDR3",26:"DDR4",34:"DDR5"}.get(m.get("SMBIOSMemoryType"),"—") for m in mods})
    extra=" · "+" / ".join(types)
    if visible:
        extra+=" · "+_t("hardware248.usable","Für Windows nutzbar: {value}",value=_format_memory_size(visible))
    return StatusItem("Arbeitsspeicher",_format_memory_size(total),"ok",_t("hardware248.modules","Module: {count}",count=len(mods))+(" / "+str(slots) if slots else "")+" · "+_t("hardware248.speed","Konfigurierte Geschwindigkeit: {value}",value=", ".join(speeds) or "—")+extra)


def _hardware_gpu_status() -> StatusItem:
    devices=gpus()
    if not devices:return StatusItem("Grafikkarte","Unklar","info",_t("dashboard.detail.gpu_read_failed","Grafikkarte konnte über CIM/Registry nicht zuverlässig gelesen werden."))
    details=[]
    for g in devices:
        memory=_format_memory_size(g['ram']) if g.get('ram') is not None else _t("status.not_available_title","Nicht verfügbar")
        details.append(g['name']+" · "+_t("dashboard.detail.graphics_memory_value","Grafikspeicher: {value}",value=memory))
    return StatusItem("Grafikkarte"," / ".join(g['name'] for g in devices),"ok","; ".join(details))


def _total_storage_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Speicher gesamt", "Unklar", "info", _t("dashboard.detail.only_windows_precise", "Nur unter Windows genauer prüfbar."))
    script = """
try {
$d = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" -ErrorAction Stop | Where-Object { $_.Size }
$total = ($d | Measure-Object -Property Size -Sum).Sum
$free = ($d | Measure-Object -Property FreeSpace -Sum).Sum
'COUNT=' + @($d).Count + ';TOTAL=' + [Int64]$total + ';FREE=' + [Int64]$free
} catch { 'ERROR=' + $_.Exception.Message }
"""
    data = _parse_kv_line(_run_powershell(script, timeout=8.0).strip())
    try:
        total = int(float(data.get("TOTAL", "")))
        free = int(float(data.get("FREE", "")))
    except Exception:
        return StatusItem("Speicher gesamt", "Unklar", "info", _t("dashboard.detail.storage_read_failed", "Lokaler Gesamtspeicher konnte über CIM Win32_LogicalDisk nicht zuverlässig gelesen werden."))
    used = max(total - free, 0)
    count = data.get("COUNT", "").strip()
    physical=inventory().get('disks',[])
    count_text = _t("dashboard.detail.local_drives_count_sentence", " Lokale Laufwerke: {count}.", count=count) if count else ""
    return StatusItem(
        "Speicher gesamt",
        _format_storage_size(total, force_tb=total >= 1024 ** 4),
        "ok",
        _t("dashboard.detail.storage_total_summary", "Frei: {free}; verwendet: {used}; gesamt: {total}.{count_text}", free=_format_storage_size(free), used=_format_storage_size(used), total=_format_storage_size(total, force_tb=total >= 1024 ** 4), count_text=count_text) + (" · " + _t("hardware248.physical","Physische Datenträger: {count}",count=len(physical)) + ": " + "; ".join(str(d.get("FriendlyName") or "—") + " (" + {3:"HDD",4:"SSD"}.get(d.get("MediaType"),"—") + ", " + {7:"USB",11:"SATA",17:"NVMe"}.get(d.get("BusType"),"—") + ")" for d in physical) if physical else ""),
    )


def _free_space_status() -> StatusItem:
    try:
        target = "C:\\" if is_windows() else os.path.expanduser("~")
        total, used, free = shutil.disk_usage(target)
        free_gb = int(free / (1024 ** 3))
        free_text = _format_storage_size(free)
        used_text = _format_storage_size(used)
        total_text = _format_storage_size(total, force_tb=total >= 1024 ** 4)
        status_text = f"{free_text} von {total_text}"
        if free_gb < 10:
            return StatusItem(
                "Freier Speicher C:",
                status_text,
                "warning",
                _t("dashboard.detail.free_space_low", "Wenig freier Speicher. Für DISM/Update-Reparaturen besser mindestens 10 GB frei halten. Frei: {free}; belegt: {used}; Gesamt: {total}.", free=free_text, used=used_text, total=total_text),
            )
        return StatusItem(
            "Freier Speicher C:",
            status_text,
            "ok",
            _t("dashboard.detail.free_space_ok_full", "Ausreichend freier Speicher für normale Reparaturbefehle. Frei: {free}; belegt: {used}; Gesamt: {total}.", free=free_text, used=used_text, total=total_text),
        )
    except Exception as exc:
        return StatusItem("Freier Speicher C:", "Unklar", "info", _t("dashboard.detail.free_space_check_failed", "Speicherplatz konnte nicht geprüft werden: {error}", error=exc))



def _drive_file_system_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Dateisystem C:", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))

    def _mk(fs: str, source: str, dtype: str = "", health: str = "") -> StatusItem:
        fs = (fs or "Unklar").strip()
        sev = "ok"
        health_norm = (health or "").strip().lower()
        if health_norm and health_norm not in ("healthy", "ok", "fehlerfrei", "normal"):
            sev = "warning"
        detail = _t("dashboard.detail.filesystem_source", "Dateisystem: {fs}. Quelle: {source}.", fs=fs, source=source)
        if dtype:
            detail += _t("dashboard.detail.drive_type_sentence", " Laufwerkstyp: {drive_type}.", drive_type=dtype)
        if health:
            detail += _t("dashboard.detail.health_status_sentence", " HealthStatus: {health}.", health=health)
        return StatusItem("Dateisystem C:", fs, sev, detail)

    # 1) Modernster und meist sauberster Weg. Ausgabe bewusst als simple Key/Value-Zeile.
    out = _run_powershell(
        "try { $v = Get-Volume -DriveLetter C -ErrorAction Stop; 'FS=' + $v.FileSystem + ';TYPE=' + $v.DriveType + ';HEALTH=' + $v.HealthStatus } catch { '' }",
        timeout=8.0,
    ).strip()
    if "FS=" in out.upper():
        fs = dtype = health = ""
        for part in out.replace('\r', '').split(';'):
            key, _, value = part.partition('=')
            key = key.strip().upper()
            value = value.strip()
            if key == 'FS':
                fs = value
            elif key == 'TYPE':
                dtype = value
            elif key == 'HEALTH':
                health = value
        if fs and fs.lower() not in ("unknown", "unbekannt", "unklar"):
            return _mk(fs, "Get-Volume", dtype, health)

    # 2) CIM/WMI-Fallback, funktioniert oft auch, wenn Get-Volume eingeschränkt ist.
    out = _run_powershell(
        "try { $d = Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\" -ErrorAction Stop; 'FS=' + $d.FileSystem + ';TYPE=' + $d.DriveType } catch { '' }",
        timeout=8.0,
    ).strip()
    if "FS=" in out.upper():
        fs = dtype = ""
        for part in out.replace('\r', '').split(';'):
            key, _, value = part.partition('=')
            key = key.strip().upper()
            value = value.strip()
            if key == 'FS':
                fs = value
            elif key == 'TYPE':
                dtype = value
        if fs and fs.lower() not in ("unknown", "unbekannt", "unklar"):
            return _mk(fs, "CIM Win32_LogicalDisk", dtype)

    # 3) Klassischer Windows-Fallback über fsutil. Sprachabhängige Ausgabe wird bewusst breit geparst.
    out = _run_quiet(["fsutil", "fsinfo", "volumeinfo", "C:"], timeout=8.0).strip()
    if out:
        fs_match = re.search(r"(?:File System Name|Dateisystemname|Dateisystem)\s*[:=]\s*([^\r\n]+)", out, re.IGNORECASE)
        if fs_match:
            fs = fs_match.group(1).strip()
            if fs:
                return _mk(fs, "fsutil fsinfo volumeinfo")
        # sehr konservativer Fallback für typische Dateisystemnamen in der Ausgabe
        for fs in ("NTFS", "ReFS", "FAT32", "exFAT"):
            if re.search(rf"\b{re.escape(fs)}\b", out, re.IGNORECASE):
                return _mk(fs, "fsutil fsinfo volumeinfo")

    return StatusItem("Dateisystem C:", "Unklar", "info", _t("dashboard.detail.filesystem_read_failed", "Dateisystem konnte über Get-Volume, CIM und fsutil nicht zuverlässig ermittelt werden."))


def _dirty_bit_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Dirty Bit C:", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    out = _run_quiet(["fsutil", "dirty", "query", "C:"], timeout=8.0).strip()
    low = out.lower().replace("ä", "ae")
    if not out:
        return StatusItem("Dirty Bit C:", "Unklar", "info", _t("dashboard.detail.fsutil_no_output", "fsutil lieferte keine auswertbare Ausgabe."))
    if "is not dirty" in low or "nicht fehlerhaft" in low or "ist nicht fehlerhaft" in low or "nicht als fehlerhaft" in low:
        return StatusItem("Dirty Bit C:", "Nein", "ok", _t("dashboard.detail.drive_c_not_dirty", "C: ist laut fsutil nicht als fehlerhaft markiert."))
    if "is dirty" in low or "fehlerhaft" in low:
        return StatusItem("Dirty Bit C:", "Ja", "warning", _t("dashboard.detail.drive_c_dirty", "C: ist als fehlerhaft markiert. CHKDSK-Prüfung/Reparatur kann sinnvoll sein."))
    return StatusItem("Dirty Bit C:", "Unklar", "info", out[:300])


def _smart_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Laufwerks-SMART", _t("status.not_checkable", "Nicht prüfbar"), "info", _t("dashboard.detail.smart_windows_only", "SMART-FailurePredict kann nur unter Windows geprüft werden."))
    out = _run_powershell(
        "try { $d = Get-CimInstance -Namespace root/wmi -ClassName MSStorageDriver_FailurePredictStatus -ErrorAction Stop; "
        "if ($null -eq $d) { 'NO_DATA' } elseif ($d | Where-Object { $_.PredictFailure }) { 'PREDICT_FAILURE' } else { 'OK' } } catch { 'ERROR:' + $_.Exception.Message }",
        timeout=8.0,
    ).strip().lower()
    if "predict_failure" in out:
        return StatusItem("Laufwerks-SMART", _t("status.warning", "Warnung"), "warning", _t("dashboard.detail.smart_predict_failure", "Windows meldet für mindestens ein Laufwerk eine mögliche Ausfallvorhersage. Backup und Herstellerdiagnose prüfen."))
    if out == "ok" or "ok" in out:
        return StatusItem("Laufwerks-SMART", "OK", "ok", _t("dashboard.detail.smart_ok", "Keine Failure-Predict-Warnung über den Windows-WMI-Pfad erkannt."))
    if "no_data" in out:
        return StatusItem("Laufwerks-SMART", _t("status.not_available_title", "Nicht verfügbar"), "info", _t("dashboard.detail.smart_no_data", "Windows liefert über den Standard-WMI-Pfad keine SMART-FailurePredict-Daten. Das ist bei NVMe-SSDs, USB-Laufwerken oder bestimmten Controllern normal und bedeutet nicht automatisch einen Fehler."))
    return StatusItem("Laufwerks-SMART", _t("status.not_clear", "Nicht eindeutig"), "info", _t("dashboard.detail.smart_unclear", "Windows konnte über den Standardpfad keine eindeutige SMART-Ausfallwarnung lesen. Für eine genaue Laufwerksdiagnose Hersteller-/SSD-Tool verwenden."))


def _power_source_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Stromversorgung", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    script = """
$b = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -eq $b) { 'NO_BATTERY' } else { 'STATUS=' + $b.BatteryStatus + ';CHARGE=' + $b.EstimatedChargeRemaining }
"""
    out = _run_powershell(script, timeout=8.0).strip()
    low = out.lower()
    if "no_battery" in low:
        return StatusItem("Stromversorgung", "Netzbetrieb", "ok", _t("dashboard.detail.no_battery", "Kein Akku erkannt. Für längere Reparaturen unkritisch."))
    m = re.search(r"charge=(\d+)", low)
    charge = f" ({m.group(1)} %)" if m else ""
    if "status=1" in low:
        return StatusItem("Stromversorgung", "Akku" + charge, "warning", _t("dashboard.detail.on_battery_with_raw", "Gerät läuft offenbar auf Akku. Längere Reparaturen besser mit Netzteil durchführen. {raw}", raw=out))
    if any(token in low for token in ("status=2", "status=6", "status=7", "status=8", "status=9")):
        return StatusItem("Stromversorgung", "Netz" + charge, "ok", _t("dashboard.detail.ac_power_with_raw", "Netzbetrieb/Ladevorgang wirkt aktiv. {raw}", raw=out))
    if out:
        return StatusItem("Stromversorgung", "Unklar" + charge, "info", _t("dashboard.detail.battery_unclear_with_raw", "Akkustatus nicht eindeutig: {raw}", raw=out))
    return StatusItem("Stromversorgung", "Unklar", "info", _t("dashboard.detail.battery_read_failed", "Akkustatus konnte nicht gelesen werden."))


def _power_requests_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Energieanforderungen", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    out = _run_quiet(["powercfg", "/requests"], timeout=8.0).strip()
    if not out:
        return StatusItem("Energieanforderungen", "Unklar", "info", _t("dashboard.detail.powercfg_no_output", "powercfg /requests lieferte keine auswertbare Ausgabe."))
    low = out.lower()
    no_markers = ("none", "keine", "keiner")
    # Wenn alle Hauptbereiche nur Keine/NONE melden, ist das unkritisch.
    if all(marker in low for marker in ("display", "system", "awaymode")) and (low.count("none") >= 3 or low.count("keine") >= 3):
        return StatusItem("Energieanforderungen", _t("status.none", "Keine"), "ok", _t("dashboard.detail.no_power_requests", "Keine aktiven Energieanforderungen erkannt, die Standby/Energiezustände blockieren."))
    if "[driver]" in low or "[process]" in low or "[service]" in low or "treiber" in low or "prozess" in low:
        return StatusItem("Energieanforderungen", "Vorhanden", "warning", _t("dashboard.detail.power_requests_present", "powercfg /requests meldet aktive Anforderungen. Das kann Standby oder Energiesparen verhindern."))
    return StatusItem("Energieanforderungen", "Unklar", "info", _t("dashboard.detail.power_requests_unclear", "Ausgabe von powercfg /requests sollte bei Standby-Problemen geprüft werden."))


def _update_policy_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Update-Richtlinien", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    try:
        import winreg  # type: ignore
        hits=[]
        policy_paths = [
            r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate",
            r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU",
        ]
        for path in policy_paths:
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
            return StatusItem("Update-Richtlinien", _t("status.present", "Vorhanden"), "warning", _t("dashboard.detail.update_policies_prefix_space", "Windows-Update-/WSUS-Richtlinien erkannt: ") + "; ".join(hits[:5]) + _t("dashboard.detail.update_repairs_affected_sentence", ". DISM/Update-Reparaturen können dadurch beeinflusst werden."))
        return StatusItem("Update-Richtlinien", _t("status.none", "Keine"), "ok", _t("dashboard.detail.no_update_policies", "Keine typischen Windows-Update-/WSUS-Richtlinien gefunden."))
    except Exception as exc:
        return StatusItem("Update-Richtlinien", "Unklar", "info", _t("dashboard.detail.update_policies_failed", "Update-Richtlinien konnten nicht geprüft werden: {error}", error=exc))


def _windows_edition_status(profile: WindowsProfile) -> StatusItem:
    if not is_windows():
        return StatusItem("Windows-Edition", profile.label, "info", profile.version_text)
    script = """
try {
$p = Get-CimInstance Win32_OperatingSystem
'CAPTION=' + $p.Caption + ';BUILD=' + $p.BuildNumber + ';ARCH=' + $p.OSArchitecture + ';INSTALL=' + $p.InstallDate.ToString('yyyy-MM-dd')
} catch { 'ERROR:' + $_.Exception.Message }
"""
    out = _run_powershell(script, timeout=8.0).strip()
    if "CAPTION=" in out:
        parts={}
        for part in out.split(';'):
            if '=' in part:
                k,v=part.split('=',1); parts[k.strip().upper()]=v.strip()
        caption=parts.get('CAPTION', profile.label)
        build=parts.get('BUILD', '')
        arch=parts.get('ARCH', '')
        install=parts.get('INSTALL', '')
        status = caption.replace('Microsoft ', '')
        detail = _t("dashboard.detail.edition_from_windows", "Edition laut Windows.")
        if arch: detail += f" {arch}."
        if install: detail += _t("dashboard.detail.installed_since_date_sentence", " Installiert seit {date}.", date=install)
        return StatusItem("Windows-Edition", status, "ok" if profile.supported_runtime else "info", detail)
    return StatusItem("Windows-Edition", profile.label, "info", profile.version_text)


def _windows_version_status(profile: WindowsProfile) -> StatusItem:
    if not is_windows():
        return StatusItem("Windows-Version", profile.version_text, "info", _t("dashboard.detail.only_windows_precise", "Nur unter Windows genauer prüfbar."))
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            def read_value(name: str) -> str:
                try:
                    value, _typ = winreg.QueryValueEx(key, name)
                    return str(value).strip()
                except OSError:
                    return ""

            display = read_value("DisplayVersion") or read_value("ReleaseId")
            build = read_value("CurrentBuildNumber") or (str(profile.build) if profile.build else "")
            ubr = read_value("UBR")
            # ProductName ist auf manchen Windows-11-Systemen historisch/stale und
            # kann weiterhin "Windows 10 Pro" melden. Die Edition steht separat aus
            # Win32_OperatingSystem; hier wird bewusst nur Version + volle Buildnummer
            # angezeigt, damit kein falscher Produktname erscheint.

        full_build = build
        if build and ubr and not build.endswith(f".{ubr}"):
            full_build = f"{build}.{ubr}"

        status = display or profile.version_text or "Unklar"
        details: list[str] = []
        if full_build:
            details.append(f"Build {full_build}")
        if profile.note:
            details.append(profile.note)
        return StatusItem("Windows-Version", status, "ok" if profile.supported_runtime else "info", " · ".join(details) or _t("dashboard.detail.windows_registry_read", "Windows-Version aus der Registry gelesen."))
    except Exception as exc:
        return StatusItem("Windows-Version", profile.version_text, "info", _t("dashboard.detail.windows_registry_failed", "Windows-Version konnte nicht vollständig aus der Registry gelesen werden: {error}", error=exc))


def _internet_status() -> StatusItem:
    try:
        socket.create_connection(("www.microsoft.com", 80), timeout=2.0).close()
        return StatusItem("Internet", "Online", "ok", _t("dashboard.detail.microsoft_reachable", "Microsoft ist erreichbar. DISM/Update-nahe Reparaturen haben grundsätzlich Netzverbindung."))
    except Exception:
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=2.0).close()
            return StatusItem("Internet", _t("status.limited", "Eingeschränkt"), "info", _t("dashboard.detail.internet_limited", "Direkte Netzwerkverbindung wirkt vorhanden, Microsoft konnte aber nicht geprüft werden."))
        except Exception:
            return StatusItem("Internet", "Offline", "warning", _t("dashboard.detail.internet_offline", "Keine schnelle Verbindung zu Microsoft/8.8.8.8 erkannt. DISM RestoreHealth kann dadurch scheitern."))


def _pending_reboot_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Ausstehender Neustart", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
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
            except OSError:
                continue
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
            details = _t("dashboard.detail.reboot_hard_hits_prefix_space", "Harte Neustart-Hinweise gefunden: ") + "; ".join(hard_hits[:3])
            if soft_hits:
                details += _t("dashboard.detail.reboot_soft_renames_prefix_sentence", ". Zusätzlich offene Datei-Umbenennungen: ") + "; ".join(soft_hits[:2])
            return StatusItem("Ausstehender Neustart", "Ja", "warning", details)
        if soft_hits:
            return StatusItem(
                "Ausstehender Neustart",
                _t("status.possible", "Möglich"),
                "info",
                _t("dashboard.detail.pending_file_rename_only", "Nur PendingFileRenameOperations gefunden. Das kann von Installern/Updates übrig bleiben und bedeutet nicht zwingend, dass Windows aktiv einen Neustart verlangt."),
            )
        return StatusItem("Ausstehender Neustart", "Nein", "ok", _t("dashboard.detail.no_reboot_pending", "Keine belastbaren RebootPending-Hinweise gefunden."))
    except Exception as exc:
        return StatusItem("Ausstehender Neustart", "Unklar", "info", _t("dashboard.detail.reboot_check_failed", "Neustartstatus konnte nicht geprüft werden: {error}", error=exc))


def _service_start_type(service_name: str) -> tuple[str, str]:
    out = _run_quiet(["sc", "qc", service_name], timeout=2.5)
    low = out.lower()
    if not out.strip():
        return "unknown", _t("dashboard.detail.sc_qc_no_output", "Keine Ausgabe von sc qc.")
    if "disabled" in low or "deaktiviert" in low or (("start_type" in low or "starttyp" in low) and ("disabled" in low or "deaktiv" in low)):
        return "disabled", out.strip().replace("\r", "")[:260]
    if "auto_start" in low or "demand_start" in low or "delayed_auto_start" in low:
        return "available", out.strip().replace("\r", "")[:260]
    return "unknown", out.strip().replace("\r", "")[:260]


def _update_services_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Update-Dienste", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    services = {"wuauserv": "Windows Update", "bits": "BITS", "cryptsvc": "Kryptografiedienst"}
    disabled: list[str] = []
    unknown: list[str] = []
    for name, label in services.items():
        state, _detail = _service_start_type(name)
        if state == "disabled":
            disabled.append(label)
        elif state == "unknown":
            unknown.append(label)
    if disabled:
        return StatusItem("Update-Dienste", _t("status.warning", "Warnung"), "warning", _t("dashboard.detail.disabled_services_prefix_space", "Deaktiviert wirkende Dienste: ") + ", ".join(disabled))
    if unknown:
        return StatusItem("Update-Dienste", "Teilweise unklar", "info", _t("dashboard.detail.unclear_services_prefix_space", "Nicht eindeutig gelesen: ") + ", ".join(unknown))
    return StatusItem("Update-Dienste", "OK", "ok", _t("dashboard.detail.update_services_ok", "Windows-Update-nahe Dienste wirken nicht deaktiviert."))


def _system_protection_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Computerschutz", "Unklar", "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    if not is_admin():
        return StatusItem("Computerschutz", _t("status.admin_required_short", "Admin nötig"), "info", _t("dashboard.detail.admin_needed_for_reliable_check", "Für eine belastbare Prüfung sind Administratorrechte sinnvoll."))
    script = """
$ErrorActionPreference = 'Stop'
try {
    $points = Get-ComputerRestorePoint -ErrorAction Stop | Select-Object -First 1
    if ($null -eq $points) { 'NO_POINTS_LISTED' } else { 'POINTS_AVAILABLE' }
} catch {
    'ERROR:' + $_.Exception.Message
}
"""
    out = _run_powershell(script, timeout=10.0).strip()
    low = out.lower()
    if "points_available" in low:
        return StatusItem("Computerschutz", "OK", "ok", _t("dashboard.detail.system_protection_available", "Wiederherstellungspunkte/Computerschutz wirken verfügbar."))
    if "no_points_listed" in low:
        return StatusItem("Computerschutz", _t("status.no_points", "Keine Punkte"), "warning", _t("dashboard.detail.no_restore_points", "Keine vorhandenen Wiederherstellungspunkte gefunden. Computerschutz ggf. prüfen."))
    if "disabled" in low or "deaktiv" in low or "computerschutz" in low or "systemschutz" in low:
        return StatusItem("Computerschutz", "Problem", "warning", _t("dashboard.detail.system_protection_problem", "Computerschutz/Systemschutz wirkt nicht nutzbar oder deaktiviert."))
    if out:
        return StatusItem("Computerschutz", "Unklar", "info", out[:320])
    return StatusItem("Computerschutz", "Unklar", "info", _t("dashboard.detail.system_protection_unclear", "Computerschutz konnte nicht eindeutig geprüft werden."))


def _last_boot_status() -> StatusItem:
    if not is_windows():
        return StatusItem("Letzter Neustart", "Unklar", "info", _t("dashboard.detail.only_windows_precise", "Nur unter Windows genauer prüfbar."))
    out = _run_powershell("(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('yyyy-MM-dd HH:mm:ss')", timeout=8.0).strip()
    if not out:
        return StatusItem("Letzter Neustart", "Unklar", "info", _t("dashboard.detail.boot_time_read_failed", "Startzeit konnte nicht gelesen werden."))
    try:
        dt = datetime.strptime(out.splitlines()[-1].strip(), "%Y-%m-%d %H:%M:%S")
        age = datetime.now() - dt
        days = age.days
        if days >= 14:
            return StatusItem("Letzter Neustart", _t("status.days_ago", "vor {days} Tagen", days=days), "warning", _t("dashboard.detail.last_boot_restart_recommended", "Letzter Neustart: {time}. Ein Neustart kann vor Reparaturen sinnvoll sein.", time=f"{dt:%d.%m.%Y %H:%M}"))
        return StatusItem("Letzter Neustart", _t("status.days_ago", "vor {days} Tagen", days=days), "ok", _t("dashboard.detail.last_boot_time", "Letzter Neustart: {time}.", time=f"{dt:%d.%m.%Y %H:%M}"))
    except Exception:
        return StatusItem("Letzter Neustart", out[-40:], "info", _t("dashboard.detail.boot_time_parse_failed", "Startzeit gelesen, aber nicht sauber interpretiert."))


def _bitlocker_status() -> StatusItem:
    if not is_windows():
        return StatusItem("BitLocker", _t("status.not_checkable", "Nicht prüfbar"), "info", _t("dashboard.detail.bitlocker_windows_only", "BitLocker/Geräteverschlüsselung kann nur unter Windows geprüft werden."))

    def normalize(value: str) -> str:
        return (
            value.lower()
            .replace("\r", " ")
            .replace("\n", " ")
            .replace("ä", "ae")
            .replace("ö", "oe")
            .replace("ü", "ue")
            .replace("ß", "ss")
        )

    def parse(raw: str, source: str) -> StatusItem | None:
        text = normalize(raw)
        if not text.strip():
            return None

        unavailable_markers = (
            "not recognized", "nicht erkannt", "is not recognized", "wurde nicht gefunden",
            "cmdlet", "nicht als name", "zugriff verweigert", "access is denied",
            "cannot find path", "kann den pfad", "no instances available", "keine instanzen",
        )
        unavailable = any(marker in text for marker in unavailable_markers)

        inactive_markers = (
            "fully decrypted", "vollstaendig entschluesselt", "vollstandig entschlusselt",
            "vollstaendig entschluesselt", "vollständig entschlüsselt",
            "protection off", "schutz aus", "schutzstatus: aus", "schutzstatus aus",
            "protection disabled", "deactivated", "deaktiviert", "schutz ist deaktiviert",
            "schutzstatus: der schutz ist deaktiviert", "schutzstatus der schutz ist deaktiviert",
            "protectionstatus : off", "protectionstatus: off", "protectionstatus off",
            "protectionstatus : 0", "protectionstatus: 0", "protectionstatus=0",
            "volumestatus : fullydecrypted", "volumestatus: fullydecrypted",
            "volume status: fully decrypted", "konvertierungsstatus: vollstaendig entschluesselt",
            "encryptionmethod : none", "encryptionmethod: none", "encryptionmethod none",
            "encryptionmethod : 0", "encryptionmethod: 0", "encryptionmethod=0",
            "verschluesselungsmethode: keine", "verschluesselungsmethode : keine",
            "bitlocker-version: keine", "schutzvorrichtungen: keine", "schutzvorrichtungen keine",
            "percentageencrypted : 0", "percentageencrypted: 0", "percentageencrypted=0",
            "encryptionpercentage : 0", "encryptionpercentage: 0", "encryptionpercentage=0",
            "prozentsatz verschluesselt: 0", "verschluesselt (prozent): 0",
        )
        if any(marker in text for marker in inactive_markers):
            return StatusItem(
                "BitLocker",
                _t("status.inactive", "Nicht aktiv"),
                "ok",
                _t("dashboard.detail.bitlocker_inactive_by_source", "{source}: Laufwerk C: wirkt nicht per BitLocker verschlüsselt bzw. der Schutz ist aus.", source=source),
            )

        active_markers = (
            "protection on", "schutz ein", "schutzstatus: ein", "schutzstatus ein",
            "schutz ist aktiviert", "schutzstatus: der schutz ist aktiviert",
            "protectionstatus : on", "protectionstatus: on", "protectionstatus on",
            "protectionstatus : 1", "protectionstatus: 1", "protectionstatus=1",
            "fully encrypted", "vollstaendig verschluesselt", "vollstandig verschlusselt",
            "volumestatus : fullyencrypted", "volumestatus: fullyencrypted",
            "xts-aes", "aes-cbc", "used space only encrypted",
        )
        if any(marker in text for marker in active_markers):
            return StatusItem(
                "BitLocker",
                "Aktiv",
                "warning",
                _t("dashboard.detail.bitlocker_active_by_source", "{source}: BitLocker/Geräteverschlüsselung wirkt für C: aktiv. Recovery-Schlüssel bei Recovery-/Datenträgerarbeiten bereithalten.", source=source),
            )

        suspended_markers = ("protection suspended", "schutz angehalten", "suspended", "angehalten")
        if any(marker in text for marker in suspended_markers):
            return StatusItem(
                "BitLocker",
                "Angehalten",
                "warning",
                _t("dashboard.detail.bitlocker_suspended_by_source", "{source}: BitLocker wirkt vorhanden, der Schutz ist aber angehalten. Vor Recovery-/Datenträgerarbeiten Status prüfen.", source=source),
            )

        if unavailable:
            return None
        return None

    # 1) Klassischer Windows-Pfad. Liefert auf vielen Systemen die klarste deutsch/englische Ausgabe.
    manage_bde = _run_quiet(["manage-bde", "-status", "C:"], timeout=8.0)
    result = parse(manage_bde, "manage-bde")
    if result is not None:
        return result

    # 2) PowerShell-Cmdlet, wenn BitLocker-Modul vorhanden ist.
    ps = _run_powershell(
        "try { "
        "$v = Get-BitLockerVolume -MountPoint 'C:' -ErrorAction Stop; "
        "$v | Select-Object MountPoint,VolumeStatus,ProtectionStatus,EncryptionMethod,EncryptionPercentage | Format-List | Out-String "
        "} catch { 'ERROR:' + $_.Exception.Message }",
        timeout=10.0,
    )
    result = parse(ps, "PowerShell/Get-BitLockerVolume")
    if result is not None:
        return result

    # 3) WMI-Fallback. GetProtectionStatus: 0=unprotected, 1=protected, 2=unknown.
    wmi = _run_powershell(
        "try { "
        "$vol = Get-WmiObject -Namespace 'root\\CIMV2\\Security\\MicrosoftVolumeEncryption' -Class Win32_EncryptableVolume -ErrorAction Stop | "
        "Where-Object { $_.DriveLetter -eq 'C:' } | Select-Object -First 1; "
        "if ($null -eq $vol) { 'NO_VOLUME' } else { $r = $vol.GetProtectionStatus(); 'ProtectionStatus=' + $r.ProtectionStatus } "
        "} catch { 'ERROR:' + $_.Exception.Message }",
        timeout=10.0,
    )
    wmi_low = normalize(wmi)
    if "protectionstatus=0" in wmi_low:
        return StatusItem("BitLocker", _t("status.inactive", "Nicht aktiv"), "ok", _t("dashboard.detail.bitlocker_wmi_not_protected", "WMI: Laufwerk C: ist nicht durch BitLocker geschützt."))
    if "protectionstatus=1" in wmi_low:
        return StatusItem("BitLocker", "Aktiv", "warning", _t("dashboard.detail.bitlocker_wmi_protected", "WMI: Laufwerk C: ist durch BitLocker geschützt. Recovery-Schlüssel bereithalten."))
    if "no_volume" in wmi_low:
        return StatusItem("BitLocker", _t("status.inactive", "Nicht aktiv"), "ok", _t("dashboard.detail.bitlocker_wmi_no_volume", "WMI: Für Laufwerk C: wurde kein BitLocker-verschlüsselbares Volume gemeldet."))

    combined = normalize(manage_bde + "\n" + ps + "\n" + wmi)
    if "error" in combined or "nicht erkannt" in combined or "not recognized" in combined or "no instances" in combined or "keine instanzen" in combined:
        return StatusItem(
            "BitLocker",
            _t("status.not_available_title", "Nicht verfügbar"),
            "ok",
            _t("dashboard.detail.bitlocker_unavailable_no_active", "BitLocker-/Geräteverschlüsselungsabfragen sind auf diesem System nicht verfügbar oder liefern keine BitLocker-Informationen. Es wirkt kein aktiver BitLocker-Schutz für C: erkennbar."),
        )

    # Wenn keiner der drei Prüfpfade einen aktiven Schutz meldet, nicht weiter als
    # „Nicht eindeutig“ warnen. Für diese App ist der sicherheitsrelevante Punkt:
    # aktiver Schutz ja/nein. Ohne aktives Signal wird C: als nicht aktiv gewertet.
    return StatusItem(
        "BitLocker",
        _t("status.inactive", "Nicht aktiv"),
        "ok",
        _t("dashboard.detail.bitlocker_no_active_signal", "Es wurde über manage-bde, PowerShell und WMI kein aktiver BitLocker-Schutz für C: erkannt."),
    )


def _history_summary() -> tuple[int, str, str]:
    try:
        entries = recent_history(limit=5)
        if not entries:
            return 0, _t("status.no_entries", "Keine Einträge"), _t("dashboard.detail.no_history_entries", "Noch keine Verlaufseinträge vorhanden.")
        last = entries[0]
        return len(entries), last.title, _t("dashboard.detail.last_run_summary", "Letzter Lauf: {title} / Exit {exit_code} / {status}", title=last.title, exit_code=last.exit_code, status=last.status_text)
    except Exception as exc:
        return 0, "Unklar", _t("dashboard.detail.history_read_failed", "Verlauf konnte nicht gelesen werden: {error}", error=exc)


def _hardware_item_incomplete(item: StatusItem) -> bool:
    """Return True when the first Windows hardware query looks incomplete.

    Some older or heavily loaded Windows systems return CIM/WMI data a little late
    after application start. The dashboard should then retry in the background
    instead of asking users to restart the app. This is intentionally conservative:
    it only treats hardware items as incomplete when central values are missing or
    the item explicitly says that reading was unclear.
    """
    name = (item.name or "").strip()
    if name not in {"Prozessor", "Arbeitsspeicher", "Grafikkarte"}:
        return False
    text = f"{item.status} {item.detail}".lower()
    unclear_markers = (
        "unklar",
        "nicht zuverlässig",
        "nicht eindeutig",
        "nicht verfügbar",
        "konnte",
        "failed",
        "could not",
        "not available",
    )
    if any(marker in text for marker in unclear_markers):
        return True
    if name == "Prozessor":
        return not item.status.strip() or ("kerne" not in text and "logical" not in text and "prozessor" not in text)
    if name == "Arbeitsspeicher":
        return not item.status.strip()
    if name == "Grafikkarte":
        # A GPU name without a reliable VRAM value is common on a cold first CIM pass.
        # Retry once/twice before accepting that the VRAM cannot be read.
        return not item.status.strip() or "grafikspeicher" not in text
    return False


def _hardware_retry_needed(items: tuple[StatusItem, ...]) -> tuple[bool, tuple[str, ...]]:
    incomplete = tuple(item.name for item in items if _hardware_item_incomplete(item))
    return bool(incomplete), incomplete


def collect_system_status_with_retry(
    profile: WindowsProfile,
    *,
    attempts: int = 3,
    delay_seconds: float = 1.15,
    progress=None,
    cancel_requested=None,
) -> dict[str, object]:
    """Collect system status and automatically retry incomplete hardware data.

    The return value is a small payload used by the Qt worker. Existing callers
    can continue to use collect_system_status(profile) when they want one direct
    pass without delay.
    """
    attempts = max(1, int(attempts or 1))
    if not is_windows():
        items = collect_system_status(profile, progress=progress, cancel_requested=cancel_requested) if progress or cancel_requested else collect_system_status(profile)
        return {
            "items": items,
            "attempts": 1,
            "retried": False,
            "partial": False,
            "incomplete": tuple(),
        }
    last_items: tuple[StatusItem, ...] = ()
    last_incomplete: tuple[str, ...] = ()
    used_attempts = 0
    for attempt in range(1, attempts + 1):
        if cancel_requested is not None and cancel_requested():
            break
        used_attempts = attempt
        if attempt == 1:
            last_items = collect_system_status(profile, progress=progress, cancel_requested=cancel_requested) if progress or cancel_requested else collect_system_status(profile)
        else:
            # Only missing hardware needs another CIM query. Repeating security,
            # network, disks and update-service checks adds no hardware evidence.
            probes = {"Prozessor": _hardware_processor_status,
                      "Arbeitsspeicher": _hardware_memory_status,
                      "Grafikkarte": _hardware_gpu_status}
            invalidate()
            retry_items = list(last_items)
            cancel_token = _CANCEL_CHECK.set(cancel_requested)
            deadline_token = _PROBE_DEADLINE.set(time.monotonic() + 3.0)
            try:
                for index, item in enumerate(retry_items):
                    if cancel_requested is not None and cancel_requested():
                        break
                    if item.name not in last_incomplete:
                        continue
                    if progress is not None:
                        progress({"done": len(last_items), "total": len(last_items), "active": (item.name,), "items": tuple(retry_items), "phase": "retry"})
                    retry_items[index] = probes[item.name]()
            finally:
                _PROBE_DEADLINE.reset(deadline_token)
                _CANCEL_CHECK.reset(cancel_token)
            last_items = tuple(retry_items)
        needs_retry, last_incomplete = _hardware_retry_needed(last_items)
        if not needs_retry:
            return {
                "items": last_items,
                "attempts": used_attempts,
                "retried": used_attempts > 1,
                "partial": False,
                "incomplete": tuple(),
            }
        if attempt < attempts:
            remaining = max(0.0, float(delay_seconds))
            while remaining > 0:
                if cancel_requested is not None and cancel_requested():
                    break
                pause = min(0.05, remaining)
                time.sleep(pause)
                remaining -= pause
    return {
        "items": last_items,
        "attempts": used_attempts,
        "retried": used_attempts > 1,
        "partial": bool(last_incomplete),
        "incomplete": last_incomplete,
    }


def _status_probes(profile):
    def history():
        count, _title, detail = _history_summary()
        return StatusItem("Letzte Reparaturläufe", str(count), "info", detail)

    return [
        ("Windows", lambda: StatusItem("Windows", profile.label, "ok" if profile.supported_runtime else "info", f"Version: {profile.version_text}. {profile.note}")),
        ("Windows-Edition", lambda: _windows_edition_status(profile)),
        ("Windows-Version", lambda: _windows_version_status(profile)),
        ("Prozessor", _hardware_processor_status),
        ("Arbeitsspeicher", _hardware_memory_status),
        ("Grafikkarte", _hardware_gpu_status),
        ("Speicher gesamt", _total_storage_status),
        ("Administrator", lambda: StatusItem("Administrator", "Ja" if is_admin() else "Nein", "ok" if is_admin() else "warning", _t("dashboard.detail.admin_required_many_commands", "Viele Reparaturbefehle benötigen Administratorrechte.") if not is_admin() else _t("dashboard.detail.app_running_as_admin", "App läuft mit Administratorrechten."))),
        ("Letzter Neustart", _last_boot_status),
        ("Ausstehender Neustart", _pending_reboot_status),
        ("Freier Speicher C:", _free_space_status),
        ("Dateisystem C:", _drive_file_system_status),
        ("Dirty Bit C:", _dirty_bit_status),
        ("Laufwerks-SMART", _smart_status),
        ("Internet", _internet_status),
        ("Update-Dienste", _update_services_status),
        ("Update-Richtlinien", _update_policy_status),
        ("Computerschutz", _system_protection_status),
        ("BitLocker", _bitlocker_status),
        ("Stromversorgung", _power_source_status),
        ("Energieanforderungen", _power_requests_status),
        ("Letzte Reparaturläufe", history),
    ]


def collect_system_status(profile: WindowsProfile, *, progress=None, cancel_requested=None) -> tuple[StatusItem, ...]:
    """Bounded parallel read-only probes, ordered results and real work notifications."""
    probes = _status_probes(profile)
    results = {}
    active = {}
    lock = Lock()

    def notify():
        if progress is not None:
            progress({"done": len(results), "total": len(probes), "active": tuple(active.values()),
                      "items": tuple(results[i] for i in sorted(results)), "phase": "collect"})

    def probe(index, name, function):
        if cancel_requested is not None and cancel_requested():
            return
        token = _CANCEL_CHECK.set(cancel_requested)
        with lock:
            active[index] = name
            notify()
        try:
            item = function()
        except Exception as exc:
            item = StatusItem(name, "Unklar", "info", str(exc))
        finally:
            _CANCEL_CHECK.reset(token)
        with lock:
            results[index] = item
            active.pop(index, None)
            notify()

    notify()
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="sioni-status") as pool:
        futures = [pool.submit(probe, i, name, function) for i, (name, function) in enumerate(probes)]
        for future in as_completed(futures):
            future.result()
            if cancel_requested is not None and cancel_requested():
                for pending in futures:
                    pending.cancel()
                break
    return tuple(results[i] for i in sorted(results))


def _icon_for_item(name: str) -> str:
    mapping = {
        "Windows": "ico_status_windows.svg",
        "Administrator": "ico_status_admin.svg",
        "Letzter Neustart": "ico_status_restart.svg",
        "Ausstehender Neustart": "ico_status_restart.svg",
        "Freier Speicher C:": "ico_status_storage_free.svg",
        "Dateisystem C:": "ico_status_disk.svg",
        "Dirty Bit C:": "ico_status_disk.svg",
        "Laufwerks-SMART": "ico_status_disk.svg",
        "Internet": "ico_status_internet.svg",
        "Update-Dienste": "ico_status_update.svg",
        "Update-Richtlinien": "ico_status_update.svg",
        "Computerschutz": "ico_status_restore.svg",
        "BitLocker": "ico_status_lock.svg",
        "Stromversorgung": "cat_power.svg",
        "Energieanforderungen": "cat_power.svg",
        "Windows-Edition": "ico_status_windows.svg",
        "Windows-Version": "ico_status_windows.svg",
        "Prozessor": "ico_status_cpu.svg",
        "Arbeitsspeicher": "ico_status_ram.svg",
        "Grafikkarte": "ico_status_gpu.svg",
        "Speicher gesamt": "ico_status_storage_total.svg",
        _t("dashboard.check.last_runs", "Letzte Reparaturläufe"): "ico_status_history.svg",
    }
    return mapping.get(name, "ico_info.svg")


def _file_uri_for_icon(icon_name: str) -> str:
    path = ASSET_DIR / icon_name
    if path.exists():
        return path.as_uri()
    fallback = ASSET_DIR / "ico_info.svg"
    return fallback.as_uri() if fallback.exists() else ""


def dashboard_html(profile: WindowsProfile, *, theme: str = "light") -> str:
    items = collect_system_status(profile)
    dark = theme == "dark"
    bg = "#0f1621" if dark else "#ffffff"
    page = "#0b1119" if dark else "#f4f6f9"
    panel = "#121b27" if dark else "#ffffff"
    panel_soft = "#0f1722" if dark else "#f8fafc"
    fg = "#e7eef7" if dark else "#162234"
    muted = "#95a4b8" if dark else "#607287"
    border = "#2a384b" if dark else "#d8e0ea"
    header_bg = "#172231" if dark else "#eef2f6"
    row_alt = "#101924" if dark else "#fbfcfe"
    accent = "#4d9cff" if dark else "#176fc2"
    sev_text = {
        "ok": ("#8fe0ab" if dark else "#16713b", "OK"),
        "warning": ("#ffd37a" if dark else "#9a6900", _t("status.warning", "Warnung")),
        "error": ("#ff9c94" if dark else "#b42318", _t("status.error", "Fehler")),
        "info": ("#8bc7ff" if dark else "#176fc2", _t("status.info", "Hinweis")),
    }
    sev_line = {
        "ok": "#2f9e62" if dark else "#58b67a",
        "warning": "#d9a63c" if dark else "#efc158",
        "error": "#d96363" if dark else "#e57a7a",
        "info": "#4d9cff" if dark else "#76aef2",
    }

    warn_count = sum(1 for i in items if i.severity == "warning")
    err_count = sum(1 for i in items if i.severity == "error")
    ok_count = sum(1 for i in items if i.severity == "ok")
    info_count = sum(1 for i in items if i.severity == "info")
    overall = "OK" if warn_count == 0 and err_count == 0 else (_t("status.warnings", "Warnungen") if err_count == 0 else _t("status.error", "Fehler"))
    overall_sev = "ok" if warn_count == 0 and err_count == 0 else ("warning" if err_count == 0 else "error")
    html_title = _t("system_status.title", "Systemstatus-Dashboard")
    html_subtitle = _t("system_status.html_subtitle", "Schneller Überblick über Systemzustand und Reparaturvoraussetzungen · App-Version {version}", version=APP_VERSION)
    html_summary_title = _t("system_status.summary_title", "Gesamtstatus: {overall}", overall=overall)
    html_summary_meta = _t("system_status.summary_meta", "{ok} OK · {warnings} Warnungen · {errors} Fehler · {infos} Hinweise", ok=ok_count, warnings=warn_count, errors=err_count, infos=info_count)
    html_core_status = _t("system_status.core_status", "Kernstatus")
    html_details_section = _t("system_status.details_section", "Details und Reparaturvoraussetzungen")
    html_col_check = _t("table.check", "Prüfung")
    html_col_status = _t("table.status", "Status")
    html_col_rating = _t("table.rating", "Bewertung")
    html_col_details = _t("table.details", "Details")
    html_note = _t("system_status.note", "Hinweis: Das Dashboard ersetzt keine Reparatur. Es zeigt schnelle Prüfpunkte, damit der nächste Schritt sinnvoller gewählt werden kann.")

    top_names = ["Windows", "Windows-Version", "Prozessor", "Arbeitsspeicher", "Grafikkarte", "Speicher gesamt", "Freier Speicher C:", "Internet"]
    cards = []
    for name in top_names:
        item = next((i for i in items if i.name == name), None)
        if not item:
            continue
        text_color, sev_label = sev_text.get(item.severity, sev_text["info"])
        line_color = sev_line.get(item.severity, sev_line["info"])
        icon_uri = _file_uri_for_icon(_icon_for_item(item.name))
        cards.append(
            f"<div class='metric-card' style='border-top:3px solid {line_color}'>"
            f"<div class='metric-head'><img src='{icon_uri}' width='28' height='28'><span>{html.escape(item.name)}</span></div>"
            f"<div class='metric-value'>{html.escape(item.status)}</div>"
            f"<div class='metric-state' style='color:{text_color}'>{html.escape(sev_label)}</div>"
            f"</div>"
        )

    rows = []
    for idx, item in enumerate(items):
        sev_color, sev_label = sev_text.get(item.severity, sev_text["info"])
        bg_row = row_alt if idx % 2 else bg
        icon_uri = _file_uri_for_icon(_icon_for_item(item.name))
        rows.append(
            f"<tr style='background:{bg_row}'>"
            f"<td class='cell-name'><img src='{icon_uri}' width='26' height='26' style='vertical-align:middle;margin-right:8px'>{html.escape(item.name)}</td>"
            f"<td class='cell-status'>{html.escape(item.status)}</td>"
            f"<td class='cell-severity' style='color:{sev_color}'>{html.escape(sev_label)}</td>"
            f"<td class='cell-detail'>{html.escape(item.detail)}</td>"
            f"</tr>"
        )

    return f"""
<html><head><meta charset='utf-8'>
<style>
body{{font-family:'Segoe UI',Arial,sans-serif;background:{page};color:{fg};font-size:14px;margin:0;}}
.main{{background:{bg};border:1px solid {border};border-radius:8px;padding:18px 18px 14px 18px;}}
h1{{font-size:28px;margin:0 0 6px 0;font-weight:700;color:{fg};}}
.sub{{font-size:14px;color:{muted};margin-bottom:16px;}}
.summary{{background:{panel_soft};border:1px solid {border};border-left:4px solid {sev_line[overall_sev]};border-radius:8px;padding:12px 14px;margin-bottom:16px;}}
.summary-title{{font-size:16px;font-weight:700;color:{fg};}}
.summary-meta{{font-size:14px;color:{muted};margin-top:4px;}}
.section-title{{font-size:16px;font-weight:700;color:{fg};margin:2px 0 10px 0;}}
.metrics{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:16px;}}
.metric-card{{background:{panel};border:1px solid {border};border-radius:8px;padding:12px 12px 10px 12px;}}
.metric-head{{display:flex;align-items:center;gap:8px;color:{muted};font-size:13px;}}
.metric-value{{font-size:28px;font-weight:700;color:{fg};margin-top:8px;line-height:1.15;}}
.metric-state{{font-size:13px;font-weight:600;margin-top:6px;}}
.table-wrap{{border:1px solid {border};border-radius:8px;overflow:hidden;background:{bg};}}
table{{width:100%;border-collapse:collapse;}}
thead th{{background:{header_bg};color:{fg};padding:11px 10px;border-bottom:1px solid {border};font-size:14px;text-align:left;}}
.cell-name,.cell-status,.cell-severity,.cell-detail{{padding:11px 10px;border-bottom:1px solid {border};vertical-align:top;}}
.cell-name{{font-weight:600;white-space:nowrap;}}
.cell-status{{font-weight:600;white-space:nowrap;}}
.cell-severity{{font-weight:700;white-space:nowrap;}}
.cell-detail{{color:{muted};}}
.footer-note{{color:{muted};font-size:13px;margin-top:12px;}}
</style></head>
<body><div class='main'>
<h1>{html.escape(html_title)}</h1>
<div class='sub'>{html.escape(html_subtitle)}</div>
<div class='summary'>
  <div class='summary-title'>{html.escape(html_summary_title)}</div>
  <div class='summary-meta'>{html.escape(html_summary_meta)}</div>
</div>
<div class='section-title'>{html.escape(html_core_status)}</div>
<div class='metrics'>{''.join(cards)}</div>
<div class='section-title'>{html.escape(html_details_section)}</div>
<div class='table-wrap'>
<table>
<thead><tr><th style='width:24%'>{html.escape(html_col_check)}</th><th style='width:12%'>{html.escape(html_col_status)}</th><th style='width:12%'>{html.escape(html_col_rating)}</th><th>{html.escape(html_col_details)}</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</div>
<div class='footer-note'>{html.escape(html_note)}</div>
</div></body></html>
"""
