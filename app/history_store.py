from __future__ import annotations

from .recovery_log import note as _note_fallback
import html
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .app_info import DATA_DIR, HISTORY_DB
from .atomic_io import atomic_write_text
from .localization import DEFAULT_LANGUAGE, normalize_language
from .report_paths import allocate_report_paths
from .session_report import CommandRunRecord


@dataclass(frozen=True)
class HistoryEntry:
    id: int
    session_started_at: str
    started_at: str
    finished_at: str
    os_label: str
    os_version: str
    admin_state: bool
    command_id: str
    title: str
    category: str
    command_text: str
    risk: str
    exit_code: int
    status_text: str
    analysis_title: str
    analysis_level: str
    analysis_summary: str
    recommendation: str
    log_path: str = ""
    report_txt_path: str = ""
    report_html_path: str = ""
    created_at: str = ""


SCHEMA = """
CREATE TABLE IF NOT EXISTS command_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_started_at TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    os_label TEXT NOT NULL,
    os_version TEXT NOT NULL,
    admin_state INTEGER NOT NULL,
    command_id TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    command_text TEXT NOT NULL,
    risk TEXT NOT NULL,
    exit_code INTEGER NOT NULL,
    status_text TEXT NOT NULL,
    analysis_title TEXT NOT NULL,
    analysis_level TEXT NOT NULL,
    analysis_summary TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    log_path TEXT NOT NULL DEFAULT '',
    report_txt_path TEXT NOT NULL DEFAULT '',
    report_html_path TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_command_history_started ON command_history(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_command_history_category ON command_history(category);
CREATE INDEX IF NOT EXISTS idx_command_history_command_id ON command_history(command_id);
CREATE INDEX IF NOT EXISTS idx_command_history_time_order ON command_history(julianday(started_at) DESC, id DESC);
"""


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


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat(sep=" ")


def _ensure_column(con: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {str(row[1]) for row in con.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(HISTORY_DB))
    try:
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
        _ensure_column(con, "command_history", "log_path", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(con, "command_history", "report_txt_path", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(con, "command_history", "report_html_path", "TEXT NOT NULL DEFAULT ''")
    except BaseException:
        con.close()
        raise
    return con


def add_history_record(
    *,
    record: CommandRunRecord,
    session_started_at: datetime,
    os_label: str,
    os_version: str,
    admin_state: bool,
    risk: str,
    log_path: str = "",
) -> int:
    with closing(_connect()) as con, con:
        cur = con.execute(
            """
            INSERT INTO command_history (
                session_started_at, started_at, finished_at, os_label, os_version, admin_state,
                command_id, title, category, command_text, risk, exit_code, status_text,
                analysis_title, analysis_level, analysis_summary, recommendation,
                log_path, report_txt_path, report_html_path, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _iso(session_started_at),
                _iso(record.started_at),
                _iso(record.finished_at),
                os_label,
                os_version,
                1 if admin_state else 0,
                record.command_id,
                record.title,
                record.category,
                record.command_text,
                risk,
                int(record.exit_code),
                record.status_text,
                record.analysis_title,
                record.analysis_level,
                record.analysis_summary,
                record.recommendation,
                str(log_path or ""),
                "",
                "",
                _iso(datetime.now()),
            ),
        )
        return int(cur.lastrowid)


def _entry_from_row(row: sqlite3.Row) -> HistoryEntry:
    keys = set(row.keys())
    return HistoryEntry(
        id=int(row["id"]),
        session_started_at=str(row["session_started_at"]),
        started_at=str(row["started_at"]),
        finished_at=str(row["finished_at"]),
        os_label=str(row["os_label"]),
        os_version=str(row["os_version"]),
        admin_state=bool(row["admin_state"]),
        command_id=str(row["command_id"]),
        title=str(row["title"]),
        category=str(row["category"]),
        command_text=str(row["command_text"]),
        risk=str(row["risk"]),
        exit_code=int(row["exit_code"]),
        status_text=str(row["status_text"]),
        analysis_title=str(row["analysis_title"]),
        analysis_level=str(row["analysis_level"]),
        analysis_summary=str(row["analysis_summary"]),
        recommendation=str(row["recommendation"]),
        log_path=str(row["log_path"] if "log_path" in keys else ""),
        report_txt_path=str(row["report_txt_path"] if "report_txt_path" in keys else ""),
        report_html_path=str(row["report_html_path"] if "report_html_path" in keys else ""),
        created_at=str(row["created_at"]),
    )


def recent_history(limit: int = 250) -> list[HistoryEntry]:
    with closing(_connect()) as con, con:
        rows = con.execute(
            "SELECT * FROM command_history ORDER BY julianday(started_at) DESC, id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [_entry_from_row(r) for r in rows]


def clear_history() -> None:
    with closing(_connect()) as con, con:
        con.execute("DELETE FROM command_history")


def update_history_report_paths(entry_id: int, txt_path: Path | str = "", html_path: Path | str = "") -> None:
    with closing(_connect()) as con, con:
        con.execute(
            "UPDATE command_history SET report_txt_path = ?, report_html_path = ? WHERE id = ?",
            (str(txt_path or ""), str(html_path or ""), int(entry_id)),
        )


def export_entry_report(entry: HistoryEntry, translator: Any = None) -> tuple[Path, Path]:
    out_dir = DATA_DIR / "verlauf_berichte"
    created_at = datetime.now()
    paths = allocate_report_paths(
        out_dir,
        f"verlaufseintrag_{entry.id}",
        (".txt", ".html"),
        when=created_at,
    )
    txt_path = paths[".txt"]
    html_path = paths[".html"]
    yes = _t(translator, "common.yes", "Ja")
    no = _t(translator, "common.no", "Nein")
    not_stored = _t(translator, "history.not_stored", "nicht hinterlegt")
    title = _t(translator, "history_report.title", "Verlaufsbericht")

    lines = [
        f"Sioni Windows Toolkit Pro - {title}",
        "=" * 80,
        f"{_t(translator, 'history_report.label.history_id', 'Verlauf-ID')}: {entry.id}",
        f"{_t(translator, 'history.detail.start', 'Start')}: {entry.started_at}",
        f"{_t(translator, 'history.detail.end', 'Ende')}: {entry.finished_at}",
        f"{_t(translator, 'history.detail.windows', 'Windows')}: {entry.os_label} ({entry.os_version})",
        f"{_t(translator, 'history.detail.admin', 'Administrator')}: {yes if entry.admin_state else no}",
        "",
        f"{_t(translator, 'history.detail.command', 'Befehl')}: {entry.title}",
        f"{_t(translator, 'history.detail.category', 'Kategorie')}: {entry.category}",
        f"{_t(translator, 'history.detail.risk', 'Risiko')}: {entry.risk.upper()}",
        f"{_t(translator, 'history.detail.exitcode', 'Exitcode')}: {entry.exit_code}",
        f"{_t(translator, 'history.detail.status', 'Status')}: {entry.status_text}",
        "",
        _t(translator, "history.detail.analysis", "Auswertung"),
        "-" * 80,
        f"{entry.analysis_title} ({entry.analysis_level})",
        entry.analysis_summary,
        "",
        _t(translator, "history.detail.recommendation", "Empfehlung"),
        "-" * 80,
        entry.recommendation,
        "",
        _t(translator, "history_report.section.command_text", "Kommando"),
        "-" * 80,
        entry.command_text,
        "",
        f"{_t(translator, 'history.detail.log_file', 'Logdatei')}: {entry.log_path or not_stored}",
    ]
    atomic_write_text(txt_path, "\n".join(lines))

    def esc(value: object) -> str:
        return html.escape(str(value))

    html_lang = _lang(translator)
    html_doc = f"""<!doctype html>
<html lang=\"{html_lang}\"><head><meta charset=\"utf-8\"><title>Sioni Windows Toolkit Pro - {esc(title)}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#f4f6f9;color:#172033;margin:24px}}
.main{{max-width:1120px;margin:0 auto;background:#fff;border:1px solid #d8e0ea;padding:22px}}
h1{{margin-top:0}} h2{{color:#176fc2;font-size:17px;margin-top:24px}}
.grid{{display:grid;grid-template-columns:180px 1fr;gap:6px 12px}}
.k{{color:#64748b}} .cell{{border:1px solid #d8e0ea;background:#f8fafc;padding:10px;margin:8px 0}}
pre{{white-space:pre-wrap;background:#f7f9fc;border:1px solid #d8e0ea;padding:10px;font-family:Cascadia Mono,Consolas,monospace}}
</style></head><body><div class=\"main\">
<h1>Sioni Windows Toolkit Pro - {esc(title)}</h1>
<div class=\"grid\">
<div class=\"k\">{esc(_t(translator, 'history_report.label.history_id', 'Verlauf-ID'))}</div><div>{entry.id}</div>
<div class=\"k\">{esc(_t(translator, 'history.detail.start', 'Start'))}</div><div>{esc(entry.started_at)}</div>
<div class=\"k\">{esc(_t(translator, 'history.detail.end', 'Ende'))}</div><div>{esc(entry.finished_at)}</div>
<div class=\"k\">{esc(_t(translator, 'history.detail.windows', 'Windows'))}</div><div>{esc(entry.os_label)} ({esc(entry.os_version)})</div>
<div class=\"k\">{esc(_t(translator, 'history.detail.admin', 'Administrator'))}</div><div>{esc(yes if entry.admin_state else no)}</div>
</div>
<h2>{esc(_t(translator, 'history.detail.command', 'Befehl'))}</h2><div class=\"cell\"><b>{esc(entry.title)}</b><br>{esc(entry.category)} · {esc(_t(translator, 'history.detail.risk', 'Risiko'))}: {esc(entry.risk.upper())} · {esc(_t(translator, 'history.detail.exitcode', 'Exitcode'))}: {entry.exit_code}<pre>{esc(entry.command_text)}</pre></div>
<h2>{esc(_t(translator, 'history.detail.analysis', 'Auswertung'))}</h2><div class=\"cell\"><b>{esc(entry.analysis_title)}</b><br>{esc(entry.analysis_summary)}</div>
<h2>{esc(_t(translator, 'history.detail.recommendation', 'Empfehlung'))}</h2><div class=\"cell\">{esc(entry.recommendation)}</div>
<h2>{esc(_t(translator, 'history.detail.log_file', 'Logdatei'))}</h2><div class=\"cell\">{esc(entry.log_path or not_stored)}</div>
</div></body></html>"""
    atomic_write_text(html_path, html_doc)
    update_history_report_paths(entry.id, txt_path, html_path)
    return txt_path, html_path


def export_history(entries: Iterable[HistoryEntry] | None = None, translator: Any = None) -> tuple[Path, Path]:
    entries_list = list(entries) if entries is not None else recent_history(1000)
    out_dir = DATA_DIR / "verlauf_exporte"
    created_at = datetime.now()
    paths = allocate_report_paths(
        out_dir,
        "verlauf",
        (".txt", ".html"),
        when=created_at,
    )
    now_text = _iso(created_at)
    txt_path = paths[".txt"]
    html_path = paths[".html"]
    not_stored = _t(translator, "history.not_stored", "nicht hinterlegt")
    not_created = _t(translator, "history.report_not_created", "nicht erzeugt")
    title = _t(translator, "history_export.title", "Verlauf")

    lines = [f"Sioni Windows Toolkit Pro - {title}", f"{_t(translator, 'history_export.label.exported', 'Export')}: {now_text}", ""]
    for e in entries_list:
        lines.extend([
            f"[{e.started_at}] {e.title}",
            f"{_t(translator, 'history.detail.category', 'Kategorie')}: {e.category} | {_t(translator, 'history.detail.risk', 'Risiko')}: {e.risk} | {_t(translator, 'history.detail.exitcode', 'Exitcode')}: {e.exit_code}",
            f"{_t(translator, 'history.detail.status', 'Status')}: {e.status_text} | {_t(translator, 'history.detail.analysis', 'Auswertung')}: {e.analysis_title}",
            f"{_t(translator, 'history.detail.recommendation', 'Empfehlung')}: {e.recommendation}",
            f"{_t(translator, 'history.detail.command', 'Befehl')}: {e.command_text}",
            f"{_t(translator, 'history.detail.log_file', 'Logdatei')}: {e.log_path or not_stored}",
            f"{_t(translator, 'history_export.label.report_html', 'Bericht HTML')}: {e.report_html_path or not_created}",
            "-" * 80,
        ])
    atomic_write_text(txt_path, "\n".join(lines))

    rows = []
    for e in entries_list:
        rows.append(
            "<tr>"
            f"<td>{html.escape(e.started_at)}</td>"
            f"<td>{html.escape(e.title)}</td>"
            f"<td>{html.escape(e.category)}</td>"
            f"<td>{html.escape(e.risk)}</td>"
            f"<td>{e.exit_code}</td>"
            f"<td>{html.escape(e.analysis_title)}</td>"
            f"<td>{html.escape(e.recommendation)}</td>"
            f"<td>{html.escape(e.report_html_path or '')}</td>"
            "</tr>"
        )
    html_lang = _lang(translator)
    html_doc = f"""<!doctype html>
<html lang=\"{html_lang}\"><head><meta charset=\"utf-8\"><title>Sioni Windows Toolkit Pro - {html.escape(title)}</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#172033}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #d8e0ea;padding:7px;text-align:left;vertical-align:top}}th{{background:#eef2f6}}tr:nth-child(even){{background:#f8fafc}}code{{white-space:pre-wrap}}</style>
</head><body><h1>Sioni Windows Toolkit Pro - {html.escape(title)}</h1><p>{html.escape(_t(translator, 'history_export.label.exported', 'Export'))}: {html.escape(now_text)}</p>
<table><thead><tr><th>{html.escape(_t(translator, 'history.detail.start', 'Start'))}</th><th>{html.escape(_t(translator, 'history.detail.command', 'Befehl'))}</th><th>{html.escape(_t(translator, 'history.detail.category', 'Kategorie'))}</th><th>{html.escape(_t(translator, 'history.detail.risk', 'Risiko'))}</th><th>{html.escape(_t(translator, 'history.detail.exitcode', 'Exitcode'))}</th><th>{html.escape(_t(translator, 'history.detail.analysis', 'Auswertung'))}</th><th>{html.escape(_t(translator, 'history.detail.recommendation', 'Empfehlung'))}</th><th>{html.escape(_t(translator, 'history.detail.report', 'Bericht'))}</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
</body></html>"""
    atomic_write_text(html_path, html_doc)
    return txt_path, html_path


_HISTORY_SORT_COLUMNS = ('started_at', 'title', 'category', 'risk', 'exit_code', 'analysis_title')


def history_page(*, column: int = 0, descending: bool = True, limit: int | None = 100,
                 offset: int = 0, query: str = "", level: str = "",
                 since: str = "") -> tuple[list[HistoryEntry], int]:
    """Globally ordered SQLite page, not a sort of the latest limited rows.

    Column identifiers are allowlisted, values parameterized; schema is unchanged.
    """
    from .view_sorting import natural_key
    if type(column) is not int or not 0 <= column < len(_HISTORY_SORT_COLUMNS):
        raise ValueError('Invalid history sort column')
    if offset < 0 or (limit is not None and limit < 1):
        raise ValueError('Invalid history page')
    field = _HISTORY_SORT_COLUMNS[column]
    expression = f'julianday({field})' if column == 0 else field if column == 4 else f'{field} COLLATE SIONI_NATURAL'
    order = 'DESC' if descending else 'ASC'
    clauses, params = [], []
    if query.strip():
        clauses.append('(SIONI_CONTAINS(title, ?) OR SIONI_CONTAINS(command_id, ?) OR SIONI_CONTAINS(analysis_summary, ?))')
        params.extend([query.strip()] * 3)
    if level:
        if level not in {'success', 'warning', 'error'}:
            raise ValueError('Invalid history result filter')
        clauses.append('analysis_level = ?')
        params.append(level)
    if since:
        datetime.fromisoformat(since)
        clauses.append('julianday(started_at) >= julianday(?)')
        params.append(since)
    where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
    with closing(_connect()) as con, con:
        def compare(a, b):
            x, y = natural_key(a), natural_key(b)
            return (x > y) - (x < y)
        con.create_collation('SIONI_NATURAL', compare)
        con.create_function('SIONI_CONTAINS', 2, lambda value, term: str(term).casefold() in str(value).casefold(), deterministic=True)
        total = int(con.execute('SELECT COUNT(*) FROM command_history' + where, params).fetchone()[0])
        rows = con.execute(f'SELECT * FROM command_history{where} ORDER BY {expression} {order}, id {order} LIMIT ? OFFSET ?',
                           (*params, -1 if limit is None else int(limit), int(offset))).fetchall()
    return [_entry_from_row(row) for row in rows], total
