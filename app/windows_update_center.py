from __future__ import annotations

from dataclasses import dataclass
import html
import os
import subprocess
from .console_encoding import decode_console_output

from .admin_tools import is_admin, is_windows
from .preflight import run_preflight
from .command_catalog import find_command
from .status_dashboard import collect_system_status
from .os_compat import WindowsProfile
from .windows_process_isolation import hidden_subprocess_kwargs
from .update_issue_help import EVIDENCE_SCRIPT, UpdateEvidence, parse_evidence


@dataclass(frozen=True)
class UpdateCenterItem:
    name: str
    status: str
    severity: str  # ok, info, warning, error
    detail: str
    evidence: UpdateEvidence | None = None


def _t(_key: str, default: str, **values: object) -> str:
    """Stable German fallback marker for update-center raw values."""
    try:
        return str(default).format(**values)
    except Exception:
        return str(default)


def _run_quiet(command: list[str], timeout: float = 4.0) -> str:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            timeout=timeout,
            **hidden_subprocess_kwargs(enabled=os.name == "nt"),
        )
        raw = (completed.stdout or b"") + (completed.stderr or b"")
        return decode_console_output(raw)
    except Exception:
        return ""


def _run_powershell(script: str, timeout: float = 5.0) -> str:
    if not is_windows():
        return ""
    return _run_quiet([
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script
    ], timeout=timeout)


def _service_state(service_name: str, label: str) -> UpdateCenterItem:
    out = _run_quiet(["sc", "query", service_name], timeout=3.0)
    qc = _run_quiet(["sc", "qc", service_name], timeout=3.0)
    low = (out + "\n" + qc).lower()
    if not out.strip() and not qc.strip():
        return UpdateCenterItem(label, _t("status.unknown", "Unklar"), "info", _t("dashboard.detail.service_query_failed", "Dienst {service} konnte nicht abgefragt werden.", service=service_name))
    if "disabled" in low or "deaktiviert" in low:
        return UpdateCenterItem(label, _t("status.disabled", "Deaktiviert"), "warning", _t("dashboard.detail.service_disabled", "Dienst {service} wirkt deaktiviert. Windows Update kann dadurch scheitern.", service=service_name))
    if "running" in low or "wird ausgefuehrt" in low or "wird ausgeführt" in low:
        return UpdateCenterItem(label, _t("status.running", "Läuft"), "ok", _t("dashboard.detail.service_running", "Dienst {service} läuft bzw. ist verfügbar.", service=service_name))
    if "stopped" in low or "angehalten" in low:
        return UpdateCenterItem(label, _t("status.stopped", "Gestoppt"), "info", _t("dashboard.detail.service_stopped", "Dienst {service} ist aktuell gestoppt, aber nicht zwingend defekt. Windows startet Update-Dienste oft bei Bedarf.", service=service_name))
    return UpdateCenterItem(label, _t("status.available", "Verfügbar"), "ok", _t("dashboard.detail.service_available", "Dienst {service} wirkt nicht deaktiviert.", service=service_name))


def _cache_folder_status() -> UpdateCenterItem:
    if not is_windows():
        return UpdateCenterItem("Update-Cache", _t("status.unknown", "Unklar"), "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    try:
        sd = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "SoftwareDistribution")
        cat = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "catroot2")
        parts = []
        for path in (sd, cat):
            if os.path.isdir(path):
                try:
                    count = sum(1 for _ in os.scandir(path))
                    parts.append(_t("dashboard.detail.cache_folder_count", "{path}: vorhanden, {count} Einträge auf oberster Ebene", path=path, count=count))
                except Exception:
                    parts.append(_t("dashboard.detail.cache_folder_present", "{path}: vorhanden", path=path))
            else:
                parts.append(_t("dashboard.detail.cache_folder_missing", "{path}: nicht gefunden", path=path))
        return UpdateCenterItem("Update-Cache", _t("status.present", "Vorhanden"), "info", "; ".join(parts))
    except Exception as exc:
        return UpdateCenterItem("Update-Cache", _t("status.unknown", "Unklar"), "info", _t("dashboard.detail.cache_folder_failed", "Cache-Ordner konnten nicht geprüft werden: {error}", error=exc))


def _last_update_errors() -> UpdateCenterItem:
    if not is_windows():
        return UpdateCenterItem("Letzte Updatefehler", _t("status.unknown", "Unklar"), "info", _t("dashboard.detail.only_windows", "Nur unter Windows prüfbar."))
    evidence = parse_evidence(_run_powershell(EVIDENCE_SCRIPT, timeout=15.0).strip())
    if evidence.failures:
        return UpdateCenterItem("Letzte Updatefehler", _t("status.found", "Gefunden"), "warning", evidence.failures[:900], evidence)
    if evidence.unavailable:
        return UpdateCenterItem("Letzte Updatefehler", _t("status.unknown", "Unklar"), "info", _t("dashboard.detail.update_events_read_failed", "Update-Events konnten nicht zuverlässig gelesen werden."), evidence)
    return UpdateCenterItem("Letzte Updatefehler", _t("status.none_found", "Keine gefunden"), "info", _t("update245.no_events", "Keine Fehlerdetails erfasst. Bei nicht lesbaren Quellen ist das kein fehlerfreier Befund."), evidence)


def collect_update_center_items(profile: WindowsProfile) -> tuple[UpdateCenterItem, ...]:
    items: list[UpdateCenterItem] = []
    items.append(UpdateCenterItem("Windows", profile.label, "ok" if profile.supported_runtime else "info", f"Version: {profile.version_text}. {profile.note}"))
    items.append(UpdateCenterItem("Administrator", _t("status.yes", "Ja") if is_admin() else _t("status.no", "Nein"), "ok" if is_admin() else "warning", _t("dashboard.detail.update_repairs_admin", "Update-Reparaturen benötigen in der Regel Administratorrechte.")))
    # Reuse dashboard checks for pending reboot, internet, free space and restore info.
    for status in collect_system_status(profile):
        if status.name in {"Ausstehender Neustart", "Freier Speicher C:", "Internet", "Computerschutz"}:
            items.append(UpdateCenterItem(status.name, status.status, status.severity, status.detail))
    items.extend([
        _service_state("wuauserv", "Windows Update-Dienst"),
        _service_state("bits", "BITS"),
        _service_state("cryptsvc", "Kryptografiedienst"),
        _service_state("msiserver", "Windows Installer"),
        _cache_folder_status(),
        _last_update_errors(),
    ])
    # Preflight snippets for the two main update repairs.
    for cid, label in (("update_reset", _t("update_center.preflight.cache_reset", "Preflight: Update-Cache zurücksetzen")), ("update_repair_sequence", _t("update_center.preflight.repair_sequence", "Preflight: Update-Reparatursequenz"))):
        spec = find_command(cid)
        if not spec:
            continue
        try:
            report = run_preflight(spec, profile)
            sev = "error" if report.has_errors else ("warning" if report.has_warnings else "ok")
            status = _t("status.error", "Fehler") if report.has_errors else (_t("status.warnings", "Warnungen") if report.has_warnings else "OK")
            detail = report.recommendation + " | " + " ; ".join(f"{i.name}: {i.status}" for i in report.items[:6])
            items.append(UpdateCenterItem(label, status, sev, detail))
        except Exception as exc:
            items.append(UpdateCenterItem(label, _t("status.unknown", "Unklar"), "info", _t("dashboard.detail.preflight_failed", "Preflight konnte nicht ausgeführt werden: {error}", error=exc)))
    return tuple(items)


def update_center_html(profile: WindowsProfile, *, theme: str = "light") -> str:
    items = collect_update_center_items(profile)
    dark = theme == "dark"
    if dark:
        css = """
        body { font-family: Segoe UI, Arial, sans-serif; color: #e6edf6; background: #101722; font-size: 9.5pt; }
        h2 { margin: 0 0 8px 0; color: #f2f6fb; }
        .lead { color: #b5c0cf; margin-bottom: 12px; }
        table { width: 100%; border-collapse: collapse; }
        th { text-align: left; background: #1d2531; color: #dce6f2; padding: 7px; border: 1px solid #303b4d; }
        td { padding: 7px; border: 1px solid #303b4d; vertical-align: top; }
        .ok { background: #10331f; color: #baf0cc; }
        .warning { background: #3d2b0f; color: #ffdc8a; }
        .error { background: #3c1616; color: #ffb0ac; }
        .info { background: #132b44; color: #a9d2ff; }
        """
    else:
        css = """
        body { font-family: Segoe UI, Arial, sans-serif; color: #182234; background: #ffffff; font-size: 9.5pt; }
        h2 { margin: 0 0 8px 0; color: #102033; }
        .lead { color: #475569; margin-bottom: 12px; }
        table { width: 100%; border-collapse: collapse; }
        th { text-align: left; background: #eef2f6; color: #28384b; padding: 7px; border: 1px solid #d8e0ea; }
        td { padding: 7px; border: 1px solid #d8e0ea; vertical-align: top; }
        .ok { background: #e8f6ee; color: #146b37; }
        .warning { background: #fff3d8; color: #875b00; }
        .error { background: #fde8e8; color: #9b1c1c; }
        .info { background: #e5f0fb; color: #176fc2; }
        """
    rows = []
    for item in items:
        sev = item.severity if item.severity in {"ok", "warning", "error", "info"} else "info"
        rows.append(
            f"<tr><td>{html.escape(item.name)}</td><td class='{sev}'><b>{html.escape(item.status)}</b></td><td>{html.escape(item.detail)}</td></tr>"
        )
    return f"""
    <html><head><style>{css}</style></head><body>
    <h2>{html.escape(_t("update_center.title", "Windows-Update-Spezialseite"))}</h2>
    <div class="lead">{html.escape(_t("update_center.html.lead", "Zentrale Prüfung für Windows Update: Dienste, Cache, Neustartstatus, Internet, Preflight und letzte Fehler."))}</div>
    <table>
      <tr><th>{html.escape(_t("table.area", "Bereich"))}</th><th>{html.escape(_t("table.status", "Status"))}</th><th>{html.escape(_t("table.details", "Details"))}</th></tr>
      {''.join(rows)}
    </table>
    </body></html>
    """
