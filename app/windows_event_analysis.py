from __future__ import annotations

from .recovery_log import note as _note_fallback
import base64
import binascii
import contextlib
import json
import math
import platform
import re
import sys
from collections import Counter
from collections.abc import Callable
from datetime import datetime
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

MAX_EVENT_ROWS = 250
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
    return _find_powershell(encoded_command=True)


def _decode_process_output(raw: bytes | None) -> str:
    """Compatibility wrapper around the shared process-output decoder."""
    return decode_captured_output(raw)


def _extract_json_payload(text: str) -> str:
    clean = (text or "").strip().lstrip("\ufeff")
    if clean.startswith("{") or clean.startswith("["):
        return clean
    start = clean.find("{")
    end = clean.rfind("}")
    if start >= 0 and end > start:
        return clean[start : end + 1]
    return clean


def _load_json_from_stdout(stdout: str) -> dict[str, Any]:
    """Load JSON from PowerShell stdout, accepting direct JSON and UTF-8 Base64 JSON."""
    clean = (stdout or "").strip().lstrip("\ufeff")
    direct = _extract_json_payload(clean)
    if direct.startswith("{") or direct.startswith("["):
        data = json.loads(direct)
        if not isinstance(data, dict):
            raise ValueError("PowerShell-Ausgabe war JSON, aber kein Objekt.")
        return data

    candidates: list[str] = []
    if clean:
        candidates.append(clean)
    candidates.extend(line.strip() for line in clean.splitlines() if len(line.strip()) >= 24)

    last_error: Exception | None = None
    for candidate in candidates:
        compact = "".join(candidate.split())
        if not compact:
            continue
        try:
            raw = base64.b64decode(compact, validate=True)
            text = raw.decode("utf-8-sig")
            data = json.loads(text)
            if isinstance(data, dict):
                return data
            raise ValueError("Dekodierte PowerShell-Ausgabe war JSON, aber kein Objekt.")
        except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
    raise ValueError(f"Keine gültige JSON-/Base64-JSON-Ausgabe gefunden: {last_error}")


def run_powershell_json(
    script: str,
    timeout: int = 120,
    cancel_requested: CancellationCheck | None = None,
) -> tuple[dict[str, Any] | None, str]:
    runner = find_powershell()
    if not runner:
        return (
            None,
            "PowerShell wurde nicht gefunden. Die Windows-Fehleranalyse benötigt Windows PowerShell oder PowerShell 7.",
        )
    encoded_script = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        process_kwargs: dict[str, Any] = {"timeout": timeout}
        if cancel_requested is not None:
            process_kwargs["cancel_requested"] = cancel_requested
        proc = run_captured_process([*runner, encoded_script], **process_kwargs)
    except ProcessCaptureCancelled:
        raise
    except ProcessCaptureTimeout:
        return None, "PowerShell-Abfrage hat das Zeitlimit überschritten."
    except ProcessCaptureLaunchError as exc:
        return None, f"PowerShell-Abfrage konnte nicht gestartet werden: {exc}"

    stdout = proc.stdout
    stderr = proc.stderr
    if proc.returncode != 0 and not stdout:
        return None, f"PowerShell lieferte Exitcode {proc.returncode}. {stderr[:1800]}".strip()
    if not stdout:
        return None, f"PowerShell lieferte keine auswertbare Ausgabe. {stderr[:1800]}".strip()
    try:
        data = _load_json_from_stdout(stdout)
        if stderr:
            warnings = data.get("Warnings")
            if not isinstance(warnings, list):
                warnings = []
            warnings.append(stderr[:3000])
            data["Warnings"] = warnings
        return data, ""
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        preview = stdout[:1400].replace("\x00", "")
        return (
            None,
            f"PowerShell-Ausgabe konnte nicht als JSON gelesen werden: {type(exc).__name__}: {exc}\nAusgabeanfang: {preview}",
        )


def clean_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def as_list(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def collect_windows_event_data(
    progress: ProgressCallback | None = None,
    days: int = 7,
    max_per_log: int = 180,
    cancel_requested: CancellationCheck | None = None,
) -> tuple[dict[str, Any] | None, str]:
    _raise_if_cancelled(cancel_requested)
    days = max(1, min(int(days), 30))
    max_per_log = max(50, min(int(max_per_log), 500))
    _emit(progress, 10, "Ereignisprotokoll-Abfrage wird vorbereitet")
    ps_script = f"""
$ErrorActionPreference = 'SilentlyContinue'
try {{
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
    $OutputEncoding = [Console]::OutputEncoding
}} catch {{}}
$since = (Get-Date).AddDays(-{days})
$maxPerLog = {max_per_log}
function Convert-EventRow($ev, $logName) {{
    $msg = ''
    try {{ $msg = [string]$ev.Message }} catch {{ $msg = '' }}
    if ($msg.Length -gt 1400) {{ $msg = $msg.Substring(0, 1400) + ' ...' }}
    [pscustomobject]@{{
        LogName = [string]$logName
        TimeCreated = if ($ev.TimeCreated) {{ $ev.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss') }} else {{ '' }}
        Level = [int]$ev.Level
        LevelDisplayName = [string]$ev.LevelDisplayName
        ProviderName = [string]$ev.ProviderName
        Id = [int]$ev.Id
        RecordId = [string]$ev.RecordId
        MachineName = [string]$ev.MachineName
        Message = $msg
    }}
}}
$logs = @('System','Application','Setup')
$events = @()
$logStats = @()
foreach ($log in $logs) {{
    $available = $false
    $count = 0
    $err = ''
    try {{
        $rows = @(Get-WinEvent -FilterHashtable @{{LogName=$log; StartTime=$since; Level=1,2,3}} -MaxEvents $maxPerLog -ErrorAction Stop)
        $available = $true
        $count = $rows.Count
        foreach ($ev in $rows) {{ $events += Convert-EventRow $ev $log }}
    }} catch {{
        $err = [string]$_.Exception.Message
    }}
    $logStats += [pscustomobject]@{{ LogName=$log; Available=$available; Count=$count; Error=$err }}
}}
$payload = [pscustomobject]@{{
    Timestamp = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    ComputerName = [string]$env:COMPUTERNAME
    UserName = [string]$env:USERNAME
    Since = $since.ToString('yyyy-MM-dd HH:mm:ss')
    Days = {days}
    MaxPerLog = $maxPerLog
    LogStats = $logStats
    Events = $events
}}
$json = $payload | ConvertTo-Json -Depth 8 -Compress
[Console]::Out.Write([Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($json)))
"""
    _emit(progress, 30, "System-, Anwendungs- und Setup-Protokolle werden gelesen")
    data, err = run_powershell_json(ps_script, cancel_requested=cancel_requested)
    _raise_if_cancelled(cancel_requested)
    if data is not None:
        _emit(progress, 70, "Ereignisdaten gelesen")
    return data, err


HARDWARE_PROVIDERS = {
    "microsoft-windows-whea-logger",
    "whea-logger",
    "disk",
    "ntfs",
    "storahci",
    "stornvme",
    "nvme",
    "iasta",
    "iastoravc",
    "amdkmdag",
    "amdwddmg",
    "nvlddmkm",
    "display",
    "igfx",
    "netwtw10",
}
DRIVER_PROVIDERS = {
    "display",
    "nvlddmkm",
    "amdkmdag",
    "amdwddmg",
    "igfx",
    "service control manager",
    "driverframeworks-usermode",
}
UPDATE_PROVIDERS = {
    "microsoft-windows-windowsupdateclient",
    "windowsupdateclient",
    "microsoft-windows-servicing",
    "servicing",
    "microsoft-windows-setup",
}
CRITICAL_IDS = {41, 1001, 6008}
HARDWARE_IDS = {7, 11, 15, 17, 18, 19, 47, 51, 55, 98, 129, 153, 157, 4101}
SERVICE_IDS = {7000, 7001, 7009, 7011, 7022, 7023, 7026, 7031, 7034}
UPDATE_IDS = {20, 24, 25, 31, 34, 35, 43, 44}

# Bekannte, häufige Windows-Hintergrundereignisse. Sie werden weiterhin angezeigt,
# dürfen aber die fachliche Priorität der Analyse nicht künstlich dominieren.
LOW_SIGNAL_PROVIDER_IDS = {
    ("microsoft-windows-distributedcom", 10016),
    ("distributedcom", 10016),
}


def _event_level(row: dict[str, Any]) -> int:
    try:
        return int(row.get("Level") or 0)
    except Exception:
        return 0


def _event_id(row: dict[str, Any]) -> int:
    try:
        return int(row.get("Id") or 0)
    except Exception:
        return 0


def _provider(row: dict[str, Any]) -> str:
    return clean_text(row.get("ProviderName"), "—")


def _provider_key(row: dict[str, Any]) -> str:
    return _provider(row).strip().lower()


def classify_event(row: dict[str, Any]) -> tuple[str, str]:
    provider = _provider_key(row)
    eid = _event_id(row)
    level = _event_level(row)
    log_name = clean_text(row.get("LogName"), "").lower()
    msg = clean_text(row.get("Message"))[:900].lower()

    # Ereignis-IDs sind nicht global eindeutig. Darum werden kritische Treffer
    # zusätzlich über Quelle/Protokoll/Meldung abgesichert.
    if eid == 41 and ("kernel-power" in provider or provider == "microsoft-windows-kernel-power"):
        return "critical", "Unerwarteter Neustart / Kernel-Power"
    if eid == 6008 and ("eventlog" in provider or log_name == "system"):
        return "critical", "Vorheriges Herunterfahren war unerwartet"
    if eid == 1001 and (
        "bugcheck" in provider or "systemerrorreporting" in provider or "bugcheck" in msg or "fehlerüberprüfung" in msg
    ):
        return "critical", "Bugcheck / Bluescreen-Hinweis"
    if level == 1:
        return "critical", "Kritisches Ereignis"

    hardware_source = (
        provider in HARDWARE_PROVIDERS
        or "whea" in provider
        or provider in {"disk", "ntfs", "storahci", "stornvme", "nvme", "iasta", "iastoravc"}
    )
    if hardware_source:
        if "whea" in provider or eid in {17, 18, 19, 47}:
            return "hardware", "WHEA-/Hardwarehinweis"
        if provider in {"disk", "ntfs", "storahci", "stornvme", "nvme", "iasta", "iastoravc"} or eid in {
            7,
            11,
            51,
            55,
            98,
            129,
            153,
            157,
        }:
            return "hardware", "Datenträger-/Controllerhinweis"
        if provider in {"display", "nvlddmkm", "amdkmdag", "amdwddmg", "igfx"} or eid == 4101:
            return "driver", "Grafik-/Treiberhinweis"
        return "hardware", "Hardware-/Treiberhinweis"

    if provider in DRIVER_PROVIDERS or ("service control manager" in provider and eid in SERVICE_IDS):
        return "driver", "Dienst-/Treiberhinweis"

    if provider in UPDATE_PROVIDERS or "windows update" in msg or "windowsupdate" in provider:
        return "update", "Windows-Update-/Setup-Hinweis"

    if level == 2:
        return "error", "Fehler"
    if level == 3:
        return "warning", "Warnung"
    return "other", "Hinweis"


def _parse_event_time(value: Any) -> datetime | None:
    text = clean_text(value)
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return None


def _message_signature(message: Any) -> str:
    """Create a stable grouping key without exposing or rewriting the displayed message."""
    text = clean_text(message, "—").lower()
    text = re.sub(r"\{[0-9a-f-]{20,}\}", "{guid}", text, flags=re.IGNORECASE)
    text = re.sub(r"\b0x[0-9a-f]+\b", "0x#", text, flags=re.IGNORECASE)
    text = re.sub(r"\b\d+\b", "#", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:320]


def _is_low_signal(provider_key: str, event_id: int) -> bool:
    return (provider_key, int(event_id)) in LOW_SIGNAL_PROVIDER_IDS


def _priority_for_pattern(
    category: str,
    level: str,
    provider_key: str,
    event_id: int,
    count: int,
    last_time: str,
) -> tuple[str, int, bool]:
    base = {
        "critical": 100,
        "hardware": 84,
        "driver": 60,
        "update": 55,
        "error": 34,
        "warning": 20,
        "other": 10,
    }.get(category, 10)
    if level == "critical":
        base = max(base, 100)
    elif level == "error":
        base += 8
    elif level == "warning":
        base += 3

    frequency_bonus = min(18, round(math.log2(max(1, count) + 1) * 4))
    recent_bonus = 0
    parsed = _parse_event_time(last_time)
    if parsed is not None:
        try:
            age_hours = max(0.0, (datetime.now() - parsed.replace(tzinfo=None)).total_seconds() / 3600.0)
            if age_hours <= 24:
                recent_bonus = 8
            elif age_hours <= 72:
                recent_bonus = 4
        except Exception:
            _note_fallback()

    low_signal = _is_low_signal(provider_key, event_id)
    score = min(120, base + frequency_bonus + recent_bonus)
    if low_signal:
        score = min(score, 24)
    priority = "high" if score >= 80 else ("medium" if score >= 50 else "low")
    return priority, score, low_signal


def _build_event_patterns(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int, str, str], dict[str, Any]] = {}
    for row in rows:
        provider = clean_text(row.get("provider"), "—")
        provider_key = provider.lower()
        event_id = int(row.get("id") or 0)
        category = clean_text(row.get("category"), "other")
        signature = _message_signature(row.get("message"))
        key = (provider_key, event_id, category, signature)
        current = grouped.get(key)
        time_text = clean_text(row.get("time"), "—")
        if current is None:
            grouped[key] = {
                "provider": provider,
                "provider_key": provider_key,
                "id": event_id,
                "category": category,
                "hint": clean_text(row.get("hint"), "Hinweis"),
                "level": clean_text(row.get("level"), "info"),
                "count": 1,
                "first_time": time_text,
                "last_time": time_text,
                "message": clean_text(row.get("message"), "—"),
                "signature": signature,
            }
        else:
            current["count"] = int(current.get("count") or 0) + 1
            if time_text != "—":
                first = clean_text(current.get("first_time"), time_text)
                last = clean_text(current.get("last_time"), time_text)
                current["first_time"] = min(first, time_text)
                current["last_time"] = max(last, time_text)

    patterns: list[dict[str, Any]] = []
    for item in grouped.values():
        priority, score, low_signal = _priority_for_pattern(
            clean_text(item.get("category"), "other"),
            clean_text(item.get("level"), "info"),
            clean_text(item.get("provider_key")),
            int(item.get("id") or 0),
            int(item.get("count") or 0),
            clean_text(item.get("last_time")),
        )
        item["priority"] = priority
        item["priority_score"] = score
        item["low_signal"] = low_signal
        patterns.append(item)

    rank = {"high": 0, "medium": 1, "low": 2}
    patterns.sort(
        key=lambda item: (
            rank.get(clean_text(item.get("priority"), "low"), 3),
            -int(item.get("priority_score") or 0),
            -int(item.get("count") or 0),
            clean_text(item.get("last_time")),
        )
    )
    return patterns


def _build_recommendations(summary: dict[str, Any], patterns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create conservative, structured next-step recommendations.

    The result contains stable codes only. The UI translates and explains them.
    No repair is executed from this analysis layer.
    """
    recommendations: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(code: str, priority: str, area: str, count: int = 0, provider: str = "", event_id: int = 0) -> None:
        if code in seen:
            return
        seen.add(code)
        recommendations.append(
            {
                "code": code,
                "priority": priority,
                "area": area,
                "count": int(count or 0),
                "provider": clean_text(provider),
                "id": int(event_id or 0),
            }
        )

    if int(summary.get("critical") or 0) > 0:
        add("critical", "high", "stability", int(summary.get("critical") or 0))

    for item in patterns:
        hint = clean_text(item.get("hint")).lower()
        provider = clean_text(item.get("provider"))
        count = int(item.get("count") or 0)
        event_id = int(item.get("id") or 0)
        priority = clean_text(item.get("priority"), "low")
        if "whea" in hint:
            add("whea", "high" if priority == "high" else "medium", "hardware", count, provider, event_id)
        elif "datenträger" in hint or "controller" in hint:
            add("storage", "high" if priority == "high" else "medium", "storage", count, provider, event_id)
        elif "grafik" in hint:
            add("graphics", "high" if priority == "high" else "medium", "graphics", count, provider, event_id)
        elif "windows-update" in hint or "setup" in hint:
            add("update", "medium", "update", count, provider, event_id)
        elif "dienst" in hint:
            add("service", "medium" if count >= 3 else "low", "services", count, provider, event_id)
        elif ("hardware" in hint or "treiber" in hint) and not bool(item.get("low_signal")):
            add("drivers", "medium", "drivers", count, provider, event_id)
        if len(recommendations) >= 8:
            break

    if not recommendations and int(summary.get("low_signal_events") or 0) > 0:
        add("background", "low", "background", int(summary.get("low_signal_events") or 0))
    if not recommendations:
        add("ok", "low", "general", 0)

    rank = {"high": 0, "medium": 1, "low": 2}
    recommendations.sort(key=lambda x: (rank.get(clean_text(x.get("priority"), "low"), 3), -int(x.get("count") or 0)))
    return recommendations


def analyse_event_data(data: dict[str, Any]) -> dict[str, Any]:
    events = as_list(data.get("Events"))
    rows: list[dict[str, Any]] = []
    level_counts: Counter[str] = Counter()
    provider_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()

    for ev in events:
        level = _event_level(ev)
        if level == 1:
            level_name = "critical"
        elif level == 2:
            level_name = "error"
        elif level == 3:
            level_name = "warning"
        else:
            level_name = "info"
        category, hint = classify_event(ev)
        row: dict[str, Any] = {
            "time": clean_text(ev.get("TimeCreated"), "—"),
            "log": clean_text(ev.get("LogName"), "—"),
            "level": level_name,
            "level_raw": clean_text(ev.get("LevelDisplayName"), str(level)),
            "provider": _provider(ev),
            "id": _event_id(ev),
            "category": category,
            "hint": hint,
            "message": clean_text(ev.get("Message"), "—"),
        }
        rows.append(row)
        level_counts[level_name] += 1
        provider_counts[row["provider"]] += 1
        category_counts[category] += 1

    critical = [r for r in rows if r["category"] == "critical"]
    hardware = [r for r in rows if r["category"] in {"hardware", "driver"}]
    update = [r for r in rows if r["category"] == "update"]
    service = [r for r in rows if r["category"] == "driver" and r["id"] in SERVICE_IDS]
    errors = [r for r in rows if r["level"] == "error"]
    warnings = [r for r in rows if r["level"] == "warning"]

    patterns = _build_event_patterns(rows)
    high_patterns = [p for p in patterns if p["priority"] == "high"]
    medium_patterns = [p for p in patterns if p["priority"] == "medium"]
    low_patterns = [p for p in patterns if p["priority"] == "low"]
    priority_findings = [p for p in patterns if not bool(p.get("low_signal"))][:12]
    if len(priority_findings) < 12:
        priority_findings.extend(p for p in patterns if bool(p.get("low_signal")) and p not in priority_findings)
        priority_findings = priority_findings[:12]

    severity = "OK"
    if critical or high_patterns:
        severity = "Auffällig"
    elif medium_patterns:
        severity = "Hinweis"

    log_stats = as_list(data.get("LogStats"))
    unavailable_logs = [clean_text(item.get("LogName"), "—") for item in log_stats if not bool(item.get("Available"))]

    recommendations = _build_recommendations(
        {
            "critical": len(critical),
            "hardware_driver": len(hardware),
            "update_setup": len(update),
            "low_signal_events": sum(int(p.get("count") or 0) for p in patterns if bool(p.get("low_signal"))),
        },
        priority_findings,
    )

    return {
        "summary": {
            "severity": severity,
            "events_total": len(rows),
            "critical": len(critical),
            "errors": len(errors),
            "warnings": len(warnings),
            "hardware_driver": len(hardware),
            "update_setup": len(update),
            "services": len(service),
            "days": int(data.get("Days") or 7),
            "patterns_total": len(patterns),
            "high_priority": len(high_patterns),
            "medium_priority": len(medium_patterns),
            "low_priority": len(low_patterns),
            "recurring_patterns": sum(1 for p in patterns if int(p.get("count") or 0) >= 2),
            "low_signal_events": sum(int(p.get("count") or 0) for p in patterns if bool(p.get("low_signal"))),
            "unavailable_logs": unavailable_logs,
        },
        "recommendations": recommendations,
        "priority_findings": priority_findings,
        "event_patterns": patterns[:MAX_EVENT_ROWS],
        "critical_events": critical[:MAX_EVENT_ROWS],
        "hardware_driver_events": hardware[:MAX_EVENT_ROWS],
        "update_service_events": (update + service)[:MAX_EVENT_ROWS],
        "all_events": rows[:MAX_EVENT_ROWS],
        "level_counts": level_counts.most_common(),
        "category_counts": category_counts.most_common(),
        "providers_top": provider_counts.most_common(24),
        "log_stats": log_stats,
    }


def _line_for_event(row: dict[str, Any]) -> str:
    msg = clean_text(row.get("message"), "—").replace("\r", " ").replace("\n", " ")
    if len(msg) > 180:
        msg = msg[:177] + "..."
    return (
        f"  - {clean_text(row.get('time'), '—')} | {clean_text(row.get('log'), '—')} | "
        f"{clean_text(row.get('level'), '—')} | {clean_text(row.get('provider'), '—')} | ID {row.get('id', '—')} | "
        f"{clean_text(row.get('hint'), '—')} | {msg}"
    )


def build_text_report(
    data: dict[str, Any], analysis: dict[str, Any], json_path: Path | None = None, txt_path: Path | None = None
) -> str:
    s = analysis["summary"]
    lines: list[str] = []
    lines.append("Sioni Windows Toolkit Pro - Windows-Fehleranalyse")
    lines.append(f"Version: {APP_VERSION}")
    lines.append(f"Zeitpunkt: {data.get('Timestamp') or datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Zeitraum: letzte {s.get('days', 7)} Tage")
    lines.append(f"Computer: {clean_text(data.get('ComputerName'), platform.node() or '—')}")
    lines.append(f"Python: {sys.version.split()[0]}")
    lines.append(f"Plattform: {platform.platform()}")
    lines.append("")
    lines.append("Sicherheitsprofil:")
    lines.append("  - Read-only Diagnose")
    lines.append("  - Keine Ereignisprotokolle werden gelöscht")
    lines.append("  - Keine Reparaturbefehle werden ausgeführt")
    lines.append("  - Kein Netzwerkzugriff")
    lines.append("  - Kein shell=True")
    lines.append("")
    lines.append("Zusammenfassung:")
    lines.append(f"  Gesamtstatus: {s['severity']}")
    lines.append(f"  Ereignisse ausgewertet: {s['events_total']}")
    lines.append(f"  Kritische Ereignisse: {s['critical']}")
    lines.append(f"  Fehler: {s['errors']}")
    lines.append(f"  Warnungen: {s['warnings']}")
    lines.append(f"  Hardware-/Treiberhinweise: {s['hardware_driver']}")
    lines.append(f"  Update-/Setup-Hinweise: {s['update_setup']}")
    lines.append(f"  Muster mit hoher Priorität: {s.get('high_priority', 0)}")
    lines.append(f"  Wiederkehrende Muster: {s.get('recurring_patterns', 0)}")
    lines.append("")
    lines.append("Empfehlungen:")
    recs = analysis.get("recommendations") or []
    if recs:
        for item in recs[:10]:
            lines.append(
                f"  - {item.get('priority', 'low')} | {item.get('area', 'general')} | {item.get('code', '—')} | Anzahl: {item.get('count', 0)}"
            )
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Priorisierte Muster:")
    findings = analysis.get("priority_findings") or []
    if findings:
        for item in findings[:16]:
            lines.append(
                f"  - {item.get('priority', 'low')} | {item.get('count', 0)}x | "
                f"{item.get('last_time', '—')} | {item.get('provider', '—')} | ID {item.get('id', '—')} | "
                f"{item.get('hint', '—')}"
            )
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Kritische Ereignisse:")
    if analysis["critical_events"]:
        lines.extend(_line_for_event(r) for r in analysis["critical_events"][:30])
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Hardware- und Treiberhinweise:")
    if analysis["hardware_driver_events"]:
        lines.extend(_line_for_event(r) for r in analysis["hardware_driver_events"][:40])
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Update-, Setup- und Diensthinweise:")
    if analysis["update_service_events"]:
        lines.extend(_line_for_event(r) for r in analysis["update_service_events"][:40])
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Häufige Quellen:")
    if analysis["providers_top"]:
        for name, count in analysis["providers_top"][:14]:
            lines.append(f"  - {name}: {count}")
    else:
        lines.append("  Keine Einträge.")
    lines.append("")
    lines.append("Einordnung:")
    if s["critical"]:
        lines.append(
            "  - Es wurden kritische Ereignisse gefunden. Diese können zu Neustarts, Bluescreens oder unerwarteten Abschaltungen passen."
        )
    if s["hardware_driver"]:
        lines.append(
            "  - Es gibt Hardware-/Treiberhinweise. Sie sind kein Beweis für defekte Hardware, sollten aber zusammen mit Fehlerbild, Treiberstand und Geräte-Manager geprüft werden."
        )
    if s["update_setup"]:
        lines.append(
            "  - Es gibt Windows-Update-/Setup-Hinweise. Bei Updateproblemen zuerst DISM/SFC und den Windows-Update-Bereich prüfen."
        )
    if s["severity"] == "OK":
        lines.append("  - Keine auffälligen Fehlergruppen im geprüften Zeitraum erkannt.")
    lines.append("")
    lines.append("Grenzen:")
    lines.append(
        "  - Die Analyse bewertet Muster in Windows-Ereignisprotokollen. Sie ersetzt keine vollständige Herstellerdiagnose und beweist keinen Hardwaredefekt."
    )
    lines.append(
        "  - Einzelne Fehler können harmlos sein. Entscheidend sind Häufung, Zeitpunkt und das konkrete Fehlerbild."
    )
    lines.append("")
    if txt_path:
        lines.append(f"TXT-Bericht: {txt_path}")
    if json_path:
        lines.append(f"JSON-Bericht: {json_path}")
    return "\n".join(lines).rstrip() + "\n"


def write_reports(report_dir: Path, data: dict[str, Any], analysis: dict[str, Any]) -> tuple[Path, Path, Path, str]:
    created_at = datetime.now()
    paths = allocate_report_paths(
        report_dir,
        "SWT_EventLogAnalysis_Report",
        (".txt", ".json", ".html"),
        when=created_at,
    )
    txt_path = paths[".txt"]
    json_path = paths[".json"]
    html_path = paths[".html"]
    payload = {
        "module": "Sioni Windows Toolkit Pro Windows-Fehleranalyse",
        "version": APP_VERSION,
        "generated_at": created_at.isoformat(timespec="seconds"),
        "raw_source": {
            "timestamp": data.get("Timestamp"),
            "computer": data.get("ComputerName"),
            "since": data.get("Since"),
            "days": data.get("Days"),
        },
        "analysis": analysis,
        "note": "Read-only diagnostic. No event logs were cleared and no system changes were made.",
    }
    atomic_write_json(json_path, payload)
    text_report = build_text_report(data, analysis, json_path=json_path, txt_path=txt_path)
    atomic_write_text(txt_path, text_report)
    atomic_write_text(
        html_path,
        '<html><meta charset="utf-8"><body><pre>'
        + text_report.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        + "</pre></body></html>",
    )
    return txt_path, json_path, html_path, text_report


def run_event_log_analysis(
    report_dir: Path,
    progress: ProgressCallback | None = None,
    days: int = 7,
    cancel_requested: CancellationCheck | None = None,
) -> dict[str, Any]:
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 5, "Windows-Fehleranalyse wird vorbereitet")
    data, err = collect_windows_event_data(progress, days=days, cancel_requested=cancel_requested)
    if data is None:
        raise RuntimeError(err or "Ereignisprotokolle konnten nicht gelesen werden.")
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 78, "Ereignisse werden ausgewertet")
    analysis = analyse_event_data(data)
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 92, "Berichte werden geschrieben")
    txt_path, json_path, html_path, text_report = write_reports(report_dir, data, analysis)
    _raise_if_cancelled(cancel_requested)
    _emit(progress, 100, "Windows-Fehleranalyse abgeschlossen")
    return {
        "data": data,
        "analysis": analysis,
        "text_report": text_report,
        "txt_path": str(txt_path),
        "json_path": str(json_path),
        "html_path": str(html_path),
    }
