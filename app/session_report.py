from __future__ import annotations

from .recovery_log import note as _note_fallback
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from .app_info import APP_COPYRIGHT, APP_NAME, APP_VERSION, REPORT_DIR
from .atomic_io import atomic_write_text
from .localization import DEFAULT_LANGUAGE, normalize_language
from .report_paths import allocate_report_paths
from .output_analysis import localize_analysis_text


@dataclass
class CommandRunRecord:
    started_at: datetime
    finished_at: datetime
    command_id: str
    title: str
    category: str
    command_text: str
    exit_code: int
    status_text: str
    analysis_title: str
    analysis_level: str
    analysis_summary: str
    recommendation: str


@dataclass
class SessionReport:
    session_started_at: datetime
    exported_at: datetime
    os_label: str
    os_version: str
    admin_state: bool
    records: list[CommandRunRecord] = field(default_factory=list)
    current_output: str = ""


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


def _lang(translator: Any) -> str:
    try:
        return normalize_language(getattr(translator, "language", DEFAULT_LANGUAGE))
    except Exception:
        return DEFAULT_LANGUAGE


def _line(title: str, value: str) -> str:
    return f"{title}: {value}"


def _duration(started: datetime, finished: datetime) -> str:
    seconds = max(0, int((finished - started).total_seconds()))
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} h {minutes} min {sec} s"
    if minutes:
        return f"{minutes} min {sec} s"
    return f"{sec} s"


def _level_label(level: str, translator: Any = None) -> str:
    key = (level or "info").lower()
    defaults = {
        "success": "OK",
        "warning": "Warnung",
        "error": "Fehler",
        "info": "Info",
    }
    return _t(translator, f"session_report.level.{key}", defaults.get(key, "Info"))


def _summary_counts(records: list[CommandRunRecord]) -> dict[str, int]:
    counts = {"success": 0, "warning": 0, "error": 0, "info": 0}
    for rec in records:
        key = (rec.analysis_level or "info").lower()
        if key not in counts:
            key = "info"
        counts[key] += 1
    return counts


def _overall_status(records: list[CommandRunRecord], translator: Any = None) -> tuple[str, str, str]:
    if not records:
        return (
            "info",
            _level_label("info", translator),
            _t(translator, "session_report.overall.no_records", "In dieser Sitzung wurden noch keine Befehle abgeschlossen."),
        )
    counts = _summary_counts(records)
    if counts["error"]:
        return (
            "error",
            _level_label("error", translator),
            _t(translator, "session_report.overall.errors", "Mindestens ein Befehl oder eine Auswertung meldet einen Fehler. Empfehlungen prüfen."),
        )
    if counts["warning"]:
        return (
            "warning",
            _level_label("warning", translator),
            _t(translator, "session_report.overall.warnings", "Die Sitzung enthält Warnungen oder Hinweise. Nächste Schritte prüfen."),
        )
    return (
        "success",
        _level_label("success", translator),
        _t(translator, "session_report.overall.ok", "Alle abgeschlossenen Befehle wurden ohne erkannte Fehler bewertet."),
    )


def _command_block_text(command_text: str, indent: str = "      ") -> list[str]:
    return [f"{indent}{line}" for line in command_text.splitlines() if line.strip()]


def build_text_report(report: SessionReport, translator: Any = None) -> str:
    counts = _summary_counts(report.records)
    overall_level, overall_title, overall_summary = _overall_status(report.records, translator)
    del overall_level
    yes = _t(translator, "common.yes", "Ja")
    no = _t(translator, "common.no", "Nein")
    report_title = _t(translator, "session_report.title", "Reparaturbericht")
    no_records = _t(translator, "session_report.overall.no_records", "In dieser Sitzung wurden noch keine Befehle abgeschlossen.")
    lines: list[str] = []
    lines.append(f"{APP_NAME} - {report_title}")
    lines.append("=" * 78)
    lines.append(_line(_t(translator, "session_report.label.version", "Version"), APP_VERSION))
    lines.append(_line(_t(translator, "session_report.label.copyright", "Copyright"), APP_COPYRIGHT))
    lines.append(_line(_t(translator, "session_report.label.session_started", "Sitzung gestartet"), report.session_started_at.strftime("%Y-%m-%d %H:%M:%S")))
    lines.append(_line(_t(translator, "session_report.label.report_created", "Bericht erzeugt"), report.exported_at.strftime("%Y-%m-%d %H:%M:%S")))
    lines.append(_line(_t(translator, "session_report.label.windows", "Windows"), f"{report.os_label} ({report.os_version})"))
    lines.append(_line(_t(translator, "session_report.label.admin", "Administrator"), yes if report.admin_state else no))
    lines.append("")
    lines.append(_t(translator, "session_report.section.summary", "Zusammenfassung"))
    lines.append("-" * 78)
    lines.append(_line(_t(translator, "session_report.label.overall_status", "Gesamtstatus"), overall_title))
    lines.append(_line(_t(translator, "session_report.label.assessment", "Bewertung"), overall_summary))
    lines.append(_line(_t(translator, "session_report.label.completed_commands", "Abgeschlossene Befehle"), str(len(report.records))))
    lines.append(_line(_t(translator, "session_report.label.ok", "OK"), str(counts["success"])))
    lines.append(_line(_t(translator, "session_report.label.warnings", "Warnungen"), str(counts["warning"])))
    lines.append(_line(_t(translator, "session_report.label.errors", "Fehler"), str(counts["error"])))
    lines.append(_line(_t(translator, "session_report.label.info", "Info"), str(counts["info"])))
    lines.append("")
    lines.append(_t(translator, "session_report.section.commands", "Ausgefuehrte Befehle"))
    lines.append("-" * 78)
    if not report.records:
        lines.append(no_records)
    for idx, rec in enumerate(report.records, 1):
        analysis_title = localize_analysis_text(rec.analysis_title, translator)
        analysis_summary = localize_analysis_text(rec.analysis_summary, translator)
        recommendation = localize_analysis_text(rec.recommendation, translator)
        lines.append(f"{idx}. {rec.title}")
        lines.append(_line("   " + _t(translator, "session_report.label.category", "Kategorie"), rec.category))
        lines.append(_line("   " + _t(translator, "session_report.label.start", "Start"), rec.started_at.strftime("%Y-%m-%d %H:%M:%S")))
        lines.append(_line("   " + _t(translator, "session_report.label.end", "Ende"), rec.finished_at.strftime("%Y-%m-%d %H:%M:%S")))
        lines.append(_line("   " + _t(translator, "session_report.label.duration", "Dauer"), _duration(rec.started_at, rec.finished_at)))
        lines.append(_line("   " + _t(translator, "session_report.label.exitcode", "Exitcode"), str(rec.exit_code)))
        lines.append(_line("   " + _t(translator, "session_report.label.status", "Status"), rec.status_text))
        lines.append(_line("   " + _t(translator, "session_report.label.analysis", "Auswertung"), f"{_level_label(rec.analysis_level, translator)} - {analysis_title}"))
        lines.append(_line("   " + _t(translator, "session_report.label.assessment", "Bewertung"), analysis_summary))
        lines.append(_line("   " + _t(translator, "session_report.label.recommendation", "Empfehlung"), recommendation))
        lines.append("   " + _t(translator, "session_report.label.command", "Befehl") + ":")
        lines.extend(_command_block_text(rec.command_text))
        lines.append("")
    if report.current_output.strip():
        lines.append(_t(translator, "session_report.section.current_output", "Aktuelle Protokollausgabe"))
        lines.append("-" * 78)
        lines.append(report.current_output.strip())
        lines.append("")
    lines.append(_t(translator, "session_report.section.note", "Hinweis"))
    lines.append("-" * 78)
    lines.append(_t(translator, "session_report.footer", "Dieser Bericht dokumentiert die aktuelle Sitzung der App. Er ersetzt keine manuelle fachliche Prüfung bei schweren Systemfehlern."))
    return "\n".join(lines).rstrip() + "\n"


def _status_cell(level: str, text: str) -> str:
    cls = escape((level or "info").lower())
    return f"<span class='status-cell {cls}'>{escape(text)}</span>"


def build_html_report(report: SessionReport, translator: Any = None) -> str:
    counts = _summary_counts(report.records)
    overall_class, overall_title, overall_summary = _overall_status(report.records, translator)
    report_title = _t(translator, "session_report.title", "Reparaturbericht")
    yes = _t(translator, "common.yes", "Ja")
    no = _t(translator, "common.no", "Nein")
    no_records = _t(translator, "session_report.overall.no_records", "In dieser Sitzung wurden noch keine Befehle abgeschlossen.")
    rows = []
    if report.records:
        for idx, rec in enumerate(report.records, 1):
            level = (rec.analysis_level or "info").lower()
            analysis_title = localize_analysis_text(rec.analysis_title, translator)
            analysis_summary = localize_analysis_text(rec.analysis_summary, translator)
            recommendation = localize_analysis_text(rec.recommendation, translator)
            rows.append(
                "<tr>"
                f"<td class='num'>{idx}</td>"
                f"<td><b>{escape(rec.title)}</b><br><code>{escape(rec.command_text)}</code></td>"
                f"<td>{escape(rec.category)}</td>"
                f"<td>{escape(_duration(rec.started_at, rec.finished_at))}</td>"
                f"<td class='num'>{rec.exit_code}</td>"
                f"<td>{_status_cell(level, _level_label(level, translator))}<br><b>{escape(analysis_title)}</b><br>{escape(analysis_summary)}</td>"
                f"<td>{escape(recommendation)}</td>"
                "</tr>"
            )
    else:
        rows.append(f"<tr><td colspan='7'>{escape(no_records)}</td></tr>")

    output_block = ""
    if report.current_output.strip():
        output_block = f"<h2>{escape(_t(translator, 'session_report.section.current_output', 'Aktuelle Protokollausgabe'))}</h2><pre>{escape(report.current_output.strip())}</pre>"

    html_lang = _lang(translator)

    return f"""<!doctype html>
<html lang="{escape(html_lang)}">
<head>
<meta charset="utf-8">
<title>{escape(APP_NAME)} - {escape(report_title)}</title>
<style>
:root {{
  --bg:#f4f6f9; --panel:#ffffff; --line:#d8e0ea; --line2:#e3e8ef;
  --text:#182234; --muted:#64748b; --blue:#176fc2;
  --ok-bg:#e8f6ee; --ok-fg:#146b37; --ok-line:#abd7bd;
  --warn-bg:#fff3d8; --warn-fg:#875b00; --warn-line:#e4c979;
  --err-bg:#fde8e8; --err-fg:#9b1c1c; --err-line:#e6b1b1;
  --info-bg:#e8f1fb; --info-fg:#176fc2; --info-line:#adcce8;
}}
body {{ font-family: Segoe UI, Arial, sans-serif; background:var(--bg); color:var(--text); margin:24px; }}
.container {{ max-width:1280px; margin:0 auto; background:var(--panel); border:1px solid var(--line); padding:24px; box-shadow:0 8px 24px rgba(15,23,42,.05); }}
.header {{ display:flex; align-items:flex-start; justify-content:space-between; gap:20px; border-bottom:1px solid var(--line); padding-bottom:18px; }}
h1 {{ margin:0 0 4px 0; font-size:25px; letter-spacing:-.02em; }}
h2 {{ margin-top:28px; font-size:17px; color:var(--blue); }}
.meta {{ color:var(--muted); line-height:1.55; }}
.overall {{ min-width:240px; border:1px solid var(--line); background:#f8fafc; padding:12px; }}
.status-cell {{ display:inline-block; min-width:70px; text-align:center; padding:3px 8px; border-radius:4px; border:1px solid var(--line); font-size:12px; font-weight:600; }}
.status-cell.success {{ background:var(--ok-bg); color:var(--ok-fg); border-color:var(--ok-line); }}
.status-cell.warning {{ background:var(--warn-bg); color:var(--warn-fg); border-color:var(--warn-line); }}
.status-cell.error {{ background:var(--err-bg); color:var(--err-fg); border-color:var(--err-line); }}
.status-cell.info {{ background:var(--info-bg); color:var(--info-fg); border-color:var(--info-line); }}
.cards {{ display:grid; grid-template-columns: repeat(5, minmax(120px,1fr)); gap:10px; margin-top:18px; }}
.card {{ border:1px solid var(--line); background:#f8fafc; padding:10px; }}
.card .label {{ color:var(--muted); font-size:12px; }}
.card .value {{ font-size:22px; font-weight:650; margin-top:2px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th {{ text-align:left; background:#eef2f6; border:1px solid var(--line); padding:8px; }}
td {{ vertical-align:top; border:1px solid var(--line2); padding:8px; }}
td.num {{ text-align:center; white-space:nowrap; }}
code, pre {{ font-family:Cascadia Mono, Consolas, monospace; font-size:12px; white-space:pre-wrap; }}
code {{ display:block; margin-top:4px; color:#334155; }}
pre {{ background:#f7f9fc; border:1px solid var(--line); padding:12px; max-height:520px; overflow:auto; }}
.footer {{ margin-top:24px; color:var(--muted); font-size:12px; border-top:1px solid var(--line); padding-top:12px; }}
@media print {{ body {{ margin:0; background:#fff; }} .container {{ box-shadow:none; border:0; }} pre {{ max-height:none; }} }}
</style>
</head>
<body>
<div class="container">
<div class="header">
  <div>
    <h1>{escape(APP_NAME)} - {escape(report_title)}</h1>
    <div class="meta">{escape(_t(translator, 'session_report.label.version', 'Version'))} {escape(APP_VERSION)} · {escape(APP_COPYRIGHT)}<br>
    {escape(_t(translator, 'session_report.label.session_started', 'Sitzung gestartet'))}: {report.session_started_at:%Y-%m-%d %H:%M:%S}<br>
    {escape(_t(translator, 'session_report.label.report_created', 'Bericht erzeugt'))}: {report.exported_at:%Y-%m-%d %H:%M:%S}<br>
    {escape(_t(translator, 'session_report.label.windows', 'Windows'))}: {escape(report.os_label)} ({escape(report.os_version)}) · {escape(_t(translator, 'session_report.label.admin', 'Administrator'))}: {escape(yes if report.admin_state else no)}</div>
  </div>
  <div class="overall">
    {_status_cell(overall_class, overall_title)}<br>
    <div style="margin-top:8px;color:#475569;line-height:1.4">{escape(overall_summary)}</div>
  </div>
</div>
<div class="cards">
  <div class="card"><div class="label">{escape(_t(translator, 'session_report.label.commands_short', 'Befehle'))}</div><div class="value">{len(report.records)}</div></div>
  <div class="card"><div class="label">{escape(_t(translator, 'session_report.label.ok', 'OK'))}</div><div class="value">{counts['success']}</div></div>
  <div class="card"><div class="label">{escape(_t(translator, 'session_report.label.warnings', 'Warnungen'))}</div><div class="value">{counts['warning']}</div></div>
  <div class="card"><div class="label">{escape(_t(translator, 'session_report.label.errors', 'Fehler'))}</div><div class="value">{counts['error']}</div></div>
  <div class="card"><div class="label">{escape(_t(translator, 'session_report.label.info', 'Info'))}</div><div class="value">{counts['info']}</div></div>
</div>
<h2>{escape(_t(translator, 'session_report.section.commands', 'Ausgeführte Befehle'))}</h2>
<table>
<thead><tr><th>#</th><th>{escape(_t(translator, 'session_report.label.command', 'Befehl'))}</th><th>{escape(_t(translator, 'session_report.label.category', 'Kategorie'))}</th><th>{escape(_t(translator, 'session_report.label.duration', 'Dauer'))}</th><th>Exit</th><th>{escape(_t(translator, 'session_report.label.analysis', 'Auswertung'))}</th><th>{escape(_t(translator, 'session_report.label.recommendation', 'Empfehlung'))}</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
{output_block}
<div class="footer">{escape(_t(translator, 'session_report.footer', 'Dieser Bericht dokumentiert die aktuelle Sitzung der App. Er ersetzt keine manuelle fachliche Prüfung bei schweren Systemfehlern.'))}</div>
</div>
</body>
</html>
"""


def export_session_report(report: SessionReport, translator: Any = None) -> tuple[Path, Path]:
    paths = allocate_report_paths(
        REPORT_DIR,
        "reparaturbericht",
        (".txt", ".html"),
        when=report.exported_at,
    )
    txt_path = paths[".txt"]
    html_path = paths[".html"]
    atomic_write_text(txt_path, build_text_report(report, translator=translator))
    atomic_write_text(html_path, build_html_report(report, translator=translator))
    return txt_path, html_path
