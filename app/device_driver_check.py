from __future__ import annotations

import contextlib
import json
import platform
import sys
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .app_info import APP_VERSION
from .atomic_io import atomic_write_json, atomic_write_text
from .report_paths import allocate_report_paths
from .process_capture import (
    ProcessCaptureCancelled,
    ProcessCaptureLaunchError,
    ProcessCaptureTimeout,
    decode_captured_output,
    run_captured_process,
)
from .process_capture import (
    find_powershell as _find_powershell,
)

OLD_DRIVER_DAYS = 5 * 365
MAX_LIST_ITEMS = 120
ProgressCallback = Callable[[int, str], None]
CancellationCheck = Callable[[], bool]


def _emit(progress: ProgressCallback | None, value: int, message: str) -> None:
    if progress is not None:
        with contextlib.suppress(Exception):
            progress(int(value), str(message))


def _raise_if_cancelled(cancel_requested: CancellationCheck | None) -> None:
    if cancel_requested is None:
        return
    try:
        cancelled = bool(cancel_requested())
    except Exception:
        cancelled = False
    if cancelled:
        raise ProcessCaptureCancelled("Vorgang wurde abgebrochen.")


def find_powershell() -> list[str] | None:
    """Find Windows PowerShell or PowerShell 7 without using shell=True."""
    return _find_powershell(encoded_command=False)


def _decode_process_output(raw: bytes | None) -> str:
    """Compatibility wrapper around the shared process-output decoder."""
    return decode_captured_output(raw)


def _extract_json_payload(text: str) -> str:
    """Return the JSON object part even if PowerShell wrote a short prefix/suffix."""
    clean = (text or "").strip().lstrip("\ufeff")
    if clean.startswith("{") or clean.startswith("["):
        return clean
    start = clean.find("{")
    end = clean.rfind("}")
    if start >= 0 and end > start:
        return clean[start : end + 1]
    return clean


def run_powershell_json(
    script: str,
    timeout: int = 90,
    cancel_requested: CancellationCheck | None = None,
) -> tuple[dict[str, Any] | None, str]:
    runner = find_powershell()
    if not runner:
        return (
            None,
            "PowerShell wurde nicht gefunden. Der Geräte- & Treibercheck benötigt Windows PowerShell oder PowerShell 7.",
        )
    try:
        process_kwargs: dict[str, Any] = {"timeout": timeout}
        if cancel_requested is not None:
            process_kwargs["cancel_requested"] = cancel_requested
        proc = run_captured_process([*runner, script], **process_kwargs)
    except ProcessCaptureCancelled:
        raise
    except ProcessCaptureTimeout:
        return None, "PowerShell-Abfrage hat das Zeitlimit überschritten."
    except ProcessCaptureLaunchError as exc:
        return None, f"PowerShell-Abfrage konnte nicht gestartet werden: {exc}"

    stdout = proc.stdout
    stderr = proc.stderr
    if proc.returncode != 0 and not stdout:
        return None, f"PowerShell lieferte Exitcode {proc.returncode}. {stderr[:1600]}".strip()
    if not stdout:
        return None, f"PowerShell lieferte keine auswertbare Ausgabe. {stderr[:1600]}".strip()
    json_text = _extract_json_payload(stdout)
    try:
        data = json.loads(json_text)
        if isinstance(data, dict):
            if stderr:
                warnings = data.get("Warnings")
                if not isinstance(warnings, list):
                    warnings = []
                warnings.append(stderr[:3000])
                data["Warnings"] = warnings
            return data, ""
        return None, "PowerShell-Ausgabe war JSON, aber kein Objekt."
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        safe_preview = stdout[:1200].replace("\x00", "")
        return (
            None,
            f"PowerShell-Ausgabe konnte nicht als JSON gelesen werden: {type(exc).__name__}: {exc}\nAusgabeanfang: {safe_preview}",
        )


def as_list(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def clean_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def parse_date(value: Any) -> date | None:
    text = clean_text(value)
    if not text:
        return None
    candidates = [text, text[:10], text[:8]]
    for candidate in candidates:
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y", "%Y%m%d"):
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                pass
    try:
        return datetime.fromisoformat(text[:19]).date()
    except ValueError:
        return None


def collect_windows_data(
    progress: ProgressCallback | None = None,
    cancel_requested: CancellationCheck | None = None,
) -> tuple[dict[str, Any] | None, str]:
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 12, "PowerShell-Abfrage wird vorbereitet")
    ps_script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$devices = @()
$drivers = @()
$pnpAvailable = $false

if (Get-Command Get-PnpDevice -ErrorAction SilentlyContinue) {
    $pnpAvailable = $true
    $devices = @(Get-PnpDevice | ForEach-Object {
        $problemValue = ''
        if ($_.PSObject.Properties.Match('Problem').Count -gt 0) { $problemValue = [string]$_.Problem }
        [pscustomobject]@{
            Class = [string]$_.Class
            FriendlyName = [string]$_.FriendlyName
            Status = [string]$_.Status
            Problem = $problemValue
            InstanceId = [string]$_.InstanceId
        }
    })
}

$drivers = @(Get-CimInstance Win32_PnPSignedDriver | ForEach-Object {
    $driverDateText = ''
    if ($_.DriverDate) {
        try {
            $driverDateText = ([Management.ManagementDateTimeConverter]::ToDateTime([string]$_.DriverDate)).ToString('yyyy-MM-dd')
        } catch {
            try { $driverDateText = ([datetime]$_.DriverDate).ToString('yyyy-MM-dd') } catch { $driverDateText = [string]$_.DriverDate }
        }
    }
    [pscustomobject]@{
        DeviceName = [string]$_.DeviceName
        Manufacturer = [string]$_.Manufacturer
        DriverVersion = [string]$_.DriverVersion
        DriverDate = $driverDateText
        InfName = [string]$_.InfName
        DeviceClass = [string]$_.DeviceClass
        IsSigned = [string]$_.IsSigned
        Signer = [string]$_.Signer
    }
})

[pscustomobject]@{
    Timestamp = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    ComputerName = [string]$env:COMPUTERNAME
    UserName = [string]$env:USERNAME
    PnpAvailable = $pnpAvailable
    Devices = $devices
    Drivers = $drivers
} | ConvertTo-Json -Depth 6 -Compress
"""
    _emit(progress, 28, "Geräte und signierte Treiber werden gelesen")
    data, err = run_powershell_json(ps_script, cancel_requested=cancel_requested)
    _raise_if_cancelled(cancel_requested)
    if data is not None:
        _emit(progress, 72, "Windows-Daten gelesen")
    return data, err


def analyse_device_driver_data(data: dict[str, Any]) -> dict[str, Any]:
    devices = as_list(data.get("Devices"))
    drivers = as_list(data.get("Drivers"))
    today = datetime.now().date()

    problem_devices: list[dict[str, Any]] = []
    disabled_devices: list[dict[str, Any]] = []
    unknown_devices: list[dict[str, Any]] = []
    class_counts: Counter[str] = Counter()

    for item in devices:
        status = clean_text(item.get("Status"), "Unbekannt")
        name = clean_text(item.get("FriendlyName"), "Unbenanntes Gerät")
        cls = clean_text(item.get("Class"), "—")
        class_counts[cls] += 1
        lower_name = name.lower()
        lower_cls = cls.lower()
        lower_status = status.lower()
        is_problem = status.upper() not in {"OK", "UNKNOWN"} or "unknown" in lower_name or "unbekannt" in lower_name
        device_row: dict[str, Any] = {
            "class": cls,
            "name": name,
            "status": status,
            "problem": clean_text(item.get("Problem")),
            "instance_id": clean_text(item.get("InstanceId")),
        }
        if is_problem:
            problem_devices.append(device_row)
        if lower_status == "disabled":
            disabled_devices.append(device_row)
        if "unknown" in lower_name or "unbekannt" in lower_name or lower_cls == "unknown":
            unknown_devices.append(device_row)

    missing_date: list[dict[str, Any]] = []
    old_drivers: list[dict[str, Any]] = []
    unsigned_or_unclear: list[dict[str, Any]] = []
    manufacturers: Counter[str] = Counter()
    driver_classes: Counter[str] = Counter()

    for drv in drivers:
        manufacturer = clean_text(drv.get("Manufacturer"), "Unbekannt")
        device_name = clean_text(drv.get("DeviceName"), "Unbenanntes Gerät")
        driver_date = clean_text(drv.get("DriverDate"))
        driver_class = clean_text(drv.get("DeviceClass"), "—")
        manufacturers[manufacturer] += 1
        driver_classes[driver_class] += 1
        parsed = parse_date(driver_date)
        driver_row: dict[str, Any] = {
            "device": device_name,
            "manufacturer": manufacturer,
            "version": clean_text(drv.get("DriverVersion"), "—"),
            "date": driver_date or "—",
            "class": driver_class,
            "inf": clean_text(drv.get("InfName"), "—"),
            "signed": clean_text(drv.get("IsSigned"), "—"),
            "signer": clean_text(drv.get("Signer"), "—"),
        }
        if not parsed:
            missing_date.append(driver_row)
        elif (today - parsed).days >= OLD_DRIVER_DAYS:
            driver_row["age_years"] = round((today - parsed).days / 365.25, 1)
            old_drivers.append(driver_row)
        signed_text = str(driver_row["signed"]).lower()
        if signed_text in {"false", "no", "nein", "0"}:
            unsigned_or_unclear.append(driver_row)

    severity = "OK"
    if problem_devices or unsigned_or_unclear:
        severity = "Auffällig"
    elif old_drivers or missing_date:
        severity = "Hinweis"

    return {
        "summary": {
            "severity": severity,
            "devices_total": len(devices),
            "devices_ok_estimated": max(0, len(devices) - len(problem_devices)),
            "problem_devices": len(problem_devices),
            "disabled_devices": len(disabled_devices),
            "unknown_devices": len(unknown_devices),
            "drivers_total": len(drivers),
            "old_drivers_5y": len(old_drivers),
            "drivers_missing_date": len(missing_date),
            "drivers_unsigned_or_unclear": len(unsigned_or_unclear),
            "pnp_available": bool(data.get("PnpAvailable")),
        },
        "problem_devices": problem_devices[:MAX_LIST_ITEMS],
        "disabled_devices": disabled_devices[:MAX_LIST_ITEMS],
        "unknown_devices": unknown_devices[:MAX_LIST_ITEMS],
        "old_drivers": sorted(old_drivers, key=lambda x: x.get("date", ""))[:MAX_LIST_ITEMS],
        "drivers_missing_date": missing_date[:MAX_LIST_ITEMS],
        "drivers_unsigned_or_unclear": unsigned_or_unclear[:MAX_LIST_ITEMS],
        "manufacturers_top": manufacturers.most_common(24),
        "device_classes_top": class_counts.most_common(24),
        "driver_classes_top": driver_classes.most_common(24),
    }


def _lines_for_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]], limit: int = 25) -> list[str]:
    if not rows:
        return ["  Keine Einträge."]
    out: list[str] = []
    for row in rows[:limit]:
        parts = []
        for key, label in columns:
            value = clean_text(row.get(key), "—")
            if len(value) > 95:
                value = value[:92] + "..."
            parts.append(f"{label}: {value}")
        out.append("  - " + " | ".join(parts))
    if len(rows) > limit:
        out.append(f"  ... weitere {len(rows) - limit} Einträge im JSON-Bericht.")
    return out


def build_text_report(
    data: dict[str, Any], analysis: dict[str, Any], json_path: Path | None = None, txt_path: Path | None = None
) -> str:
    s = analysis["summary"]
    lines: list[str] = []
    lines.append("Sioni Windows Toolkit Pro - Geräte- & Treibercheck")
    lines.append(f"Version: {APP_VERSION}")
    lines.append(f"Zeitpunkt: {data.get('Timestamp') or datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Computer: {clean_text(data.get('ComputerName'), platform.node() or '—')}")
    lines.append(f"Python: {sys.version.split()[0]}")
    lines.append(f"Plattform: {platform.platform()}")
    lines.append("")
    lines.append("Sicherheitsprofil:")
    lines.append("  - Read-only Diagnose")
    lines.append("  - Keine Systemänderungen")
    lines.append("  - Kein Netzwerkzugriff")
    lines.append("  - Kein shell=True")
    lines.append("")
    lines.append("Zusammenfassung:")
    lines.append(f"  Gesamtstatus: {s['severity']}")
    lines.append(f"  Geräte gesamt: {s['devices_total']}")
    lines.append(f"  Geräte geschätzt OK: {s['devices_ok_estimated']}")
    lines.append(f"  Auffällige Geräte: {s['problem_devices']}")
    lines.append(f"  Deaktivierte Geräte: {s['disabled_devices']}")
    lines.append(f"  Unbekannte Geräte: {s['unknown_devices']}")
    lines.append(f"  Treiber gesamt: {s['drivers_total']}")
    lines.append(f"  Treiber älter als 5 Jahre: {s['old_drivers_5y']}")
    lines.append(f"  Treiber ohne klares Datum: {s['drivers_missing_date']}")
    lines.append(f"  Treiber unsigniert/unklar: {s['drivers_unsigned_or_unclear']}")
    if not s.get("pnp_available"):
        lines.append("  Hinweis: Get-PnpDevice war nicht verfügbar. Geräteproblem-Auswertung kann unvollständig sein.")
    lines.append("")
    lines.append("Auffällige Geräte:")
    lines.extend(
        _lines_for_table(analysis["problem_devices"], [("class", "Klasse"), ("status", "Status"), ("name", "Gerät")])
    )
    lines.append("")
    lines.append("Deaktivierte Geräte:")
    lines.extend(
        _lines_for_table(
            analysis["disabled_devices"], [("class", "Klasse"), ("status", "Status"), ("name", "Gerät")], limit=15
        )
    )
    lines.append("")
    lines.append("Unbekannte Geräte:")
    lines.extend(
        _lines_for_table(
            analysis["unknown_devices"], [("class", "Klasse"), ("status", "Status"), ("name", "Gerät")], limit=15
        )
    )
    lines.append("")
    lines.append("Ältere Treiber > 5 Jahre:")
    lines.extend(
        _lines_for_table(
            analysis["old_drivers"],
            [("date", "Datum"), ("manufacturer", "Hersteller"), ("device", "Gerät"), ("version", "Version")],
        )
    )
    lines.append("")
    lines.append("Top-Hersteller laut Treiberliste:")
    if analysis["manufacturers_top"]:
        for name, count in analysis["manufacturers_top"][:14]:
            lines.append(f"  - {name}: {count}")
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Top-Geräteklassen laut Treiberliste:")
    if analysis["driver_classes_top"]:
        for name, count in analysis["driver_classes_top"][:14]:
            lines.append(f"  - {name}: {count}")
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Einordnung:")
    if s["problem_devices"]:
        lines.append("  - Es gibt Geräte mit auffälligem Status. Diese sollten im Geräte-Manager geprüft werden.")
    if s["old_drivers_5y"]:
        lines.append(
            "  - Mehrere Treiber sind sehr alt. Das ist nicht automatisch ein Fehler, kann bei Grafik, Netzwerk, Audio oder Chipsatz aber relevant sein."
        )
    if s["drivers_unsigned_or_unclear"]:
        lines.append("  - Mindestens ein Treiber wirkt unsigniert oder unklar signiert. Das sollte geprüft werden.")
    if s["severity"] == "OK":
        lines.append("  - Keine offensichtlichen Geräte- oder Treiberprobleme gefunden.")
    lines.append("")
    lines.append("Grenzen:")
    lines.append(
        "  - Der Check liest Windows-Geräte- und Treiberinformationen aus. Er ersetzt keine Herstellerdiagnose und installiert keine Treiber."
    )
    lines.append(
        "  - Alte Treiber sind nicht automatisch falsch. Entscheidend sind Gerät, Fehlerbild und Herstellerstand."
    )
    lines.append("")
    if txt_path:
        lines.append(f"TXT-Bericht: {txt_path}")
    if json_path:
        lines.append(f"JSON-Bericht: {json_path}")
    return "\n".join(lines).rstrip() + "\n"


def write_reports(report_dir: Path, data: dict[str, Any], analysis: dict[str, Any]) -> tuple[Path, Path, str]:
    created_at = datetime.now()
    paths = allocate_report_paths(
        report_dir,
        "SWT_DeviceDriverCheck_Report",
        (".txt", ".json"),
        when=created_at,
    )
    txt_path = paths[".txt"]
    json_path = paths[".json"]
    payload = {
        "module": "Sioni Windows Toolkit Pro Geräte- & Treibercheck",
        "version": APP_VERSION,
        "generated_at": created_at.isoformat(timespec="seconds"),
        "raw_source": {
            "timestamp": data.get("Timestamp"),
            "computer": data.get("ComputerName"),
            "pnp_available": data.get("PnpAvailable"),
        },
        "analysis": analysis,
        "note": "Read-only diagnostic. No system changes were made.",
    }
    atomic_write_json(json_path, payload)
    text_report = build_text_report(data, analysis, json_path=json_path, txt_path=txt_path)
    atomic_write_text(txt_path, text_report)
    return txt_path, json_path, text_report


def run_device_driver_check(
    report_dir: Path,
    progress: ProgressCallback | None = None,
    cancel_requested: CancellationCheck | None = None,
) -> dict[str, Any]:
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 5, "Geräte- & Treibercheck wird vorbereitet")
    data, err = collect_windows_data(progress, cancel_requested=cancel_requested)
    if data is None:
        raise RuntimeError(err or "Geräte- und Treiberdaten konnten nicht gelesen werden.")
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 80, "Geräte- und Treiberdaten werden ausgewertet")
    analysis = analyse_device_driver_data(data)
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 92, "Berichte werden geschrieben")
    txt_path, json_path, text_report = write_reports(report_dir, data, analysis)
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 100, "Geräte- & Treibercheck abgeschlossen")
    return {
        "data": data,
        "analysis": analysis,
        "text_report": text_report,
        "txt_path": str(txt_path),
        "json_path": str(json_path),
    }
