from __future__ import annotations

from .recovery_log import note as _note_fallback
import html
import platform
from datetime import datetime
from typing import Any

from .admin_tools import is_admin, is_windows
from .app_info import APP_NAME, APP_VERSION, DATA_DIR, LOG_DIR, REPORT_DIR, HISTORY_DB
from .app_selftest import run_app_selftest, localize_selftest_text


def _t(translator: Any, key: str, default: str = "", **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return translator.text(key, default, **values)
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def _h(value: object) -> str:
    return html.escape(str(value), quote=True)


def trust_html(*, dark: bool = False, translator: Any = None) -> str:
    if dark:
        css = """
        body { font-family: Segoe UI, Arial, sans-serif; color: #e6edf6; background: #101722; font-size: 10pt; }
        h2 { color: #f2f6fb; margin: 0 0 8px 0; }
        h3 { color: #9ed0ff; margin: 16px 0 6px 0; }
        p, li { line-height: 1.45; }
        code { background: #0c1119; padding: 1px 4px; border-radius: 3px; color: #e8eef7; }
        .box { background: #121b28; border: 1px solid #344155; border-radius: 6px; padding: 10px; }
        """
    else:
        css = """
        body { font-family: Segoe UI, Arial, sans-serif; color: #182234; background: #ffffff; font-size: 10pt; }
        h2 { color: #102033; margin: 0 0 8px 0; }
        h3 { color: #12365a; margin: 16px 0 6px 0; }
        p, li { line-height: 1.45; }
        code { background: #f1f5f9; padding: 1px 4px; border-radius: 3px; }
        .box { background: #f7f9fc; border: 1px solid #d7dee8; border-radius: 6px; padding: 10px; }
        """
    return f"""
    <html>
    <head><style>{css}</style></head>
    <body>
        <h2>{_h(_t(translator, "trust.title", "Sicherheit, Datenschutz und Vertrauen"))}</h2>
        <div class="box">
            <p><b>{_h(APP_NAME)}</b> {_h(_t(translator, "trust.intro_body", "ist ein lokales Windows-Hilfswerkzeug. Die App bündelt Windows-eigene Befehle, erklärt sie verständlich und führt sie nur nach Nutzeraktion aus."))}</p>
        </div>

        <h3>{_h(_t(translator, "trust.does_heading", "Was die App macht"))}</h3>
        <ul>
            <li>{_h(_t(translator, "trust.does_commands", "zeigt Windows-Reparatur- und Diagnosebefehle mit Beschreibung, Risiko und Kontext"))}</li>
            <li>{_h(_t(translator, "trust.does_local_commands", "startet ausgewählte Windows-Befehle lokal auf dem eigenen PC"))}</li>
            <li>{_h(_t(translator, "trust.does_reports", "erstellt lokale Logs, Reparaturberichte, Diagnosepakete und Supportpakete"))}</li>
            <li>{_h(_t(translator, "trust.does_local_data", "speichert App-Daten lokal im App-Datenpfad"))}</li>
        </ul>

        <h3>{_h(_t(translator, "trust.not_heading", "Was die App nicht macht"))}</h3>
        <ul>
            <li>{_h(_t(translator, "trust.not_telemetry", "keine Telemetrie"))}</li>
            <li>{_h(_t(translator, "trust.not_cloud", "keine Cloud-Speicherung Ihrer Diagnosedaten"))}</li>
            <li>{_h(_t(translator, "trust.not_upload", "kein automatisches Hochladen von Logs oder Supportpaketen"))}</li>
            <li>{_h(_t(translator, "trust.not_extra_software", "keine heimliche Installation von Zusatzsoftware"))}</li>
            <li>{_h(_t(translator, "trust.not_hidden_repairs", "keine versteckten Hintergrundreparaturen ohne Nutzeraktion"))}</li>
        </ul>

        <h3>{_h(_t(translator, "trust.updates_heading", "App-Updates"))}</h3>
        <p>{_h(_t(translator, "trust.updates_body", "Für App-Updates kontaktiert die App GitHub. Automatische Prüfungen sind optional. Der Server sieht die IP-Adresse und die angeforderten Dateien; Diagnosen, Protokolle und persönliche Gerätekennungen werden nicht übertragen."))}</p>

        <h3>{_h(_t(translator, "trust.paths_heading", "Lokale Datenpfade"))}</h3>
        <p>{_h(_t(translator, "trust.paths_body", "App-Daten, Logs und Berichte liegen lokal. Aktuell verwendete Standardpfade:"))}</p>
        <ul>
            <li><b>{_h(_t(translator, "trust.path_app_data", "App-Daten"))}:</b> <code>{_h(DATA_DIR)}</code></li>
            <li><b>{_h(_t(translator, "trust.path_logs", "Logs"))}:</b> <code>{_h(LOG_DIR)}</code></li>
            <li><b>{_h(_t(translator, "trust.path_reports", "Berichte"))}:</b> <code>{_h(REPORT_DIR)}</code></li>
            <li><b>{_h(_t(translator, "trust.path_history", "Verlauf"))}:</b> <code>{_h(HISTORY_DB)}</code></li>
        </ul>

        <h3>{_h(_t(translator, "trust.support_heading", "Diagnose- und Supportpakete"))}</h3>
        <p>{_h(_t(translator, "trust.support_body", "Diagnose- und Supportpakete werden lokal erstellt. Sie werden nicht automatisch verschickt. Vor einer Weitergabe sollte der Nutzer den Inhalt prüfen."))}</p>

        <h3>{_h(_t(translator, "trust.false_positive_heading", "Windows Defender / False Positives"))}</h3>
        <p>{_h(_t(translator, "trust.false_positive_body1", "Bei nicht signierten Windows-Tools, kompakten Windows-EXE-Dateien und Reparaturwerkzeugen können Virenscanner gelegentlich Fehlalarme melden. Das ist besonders bei EXE-Dateien möglich, die Windows-Systembefehle starten oder administrative Aktionen vorbereiten."))}</p>
        <p>{_h(_t(translator, "trust.false_positive_body2", "Ein Verdacht sollte trotzdem ernst genommen werden. Sinnvoll sind: Hash prüfen, Datei aus der offiziellen Quelle laden, Virustotal/Defender prüfen und bei Bedarf bei Microsoft als Fehlalarm einreichen."))}</p>

        <h3>{_h(_t(translator, "trust.admin_heading", "Hinweis zu Administratorrechten"))}</h3>
        <p>{_h(_t(translator, "trust.admin_body", "Viele Reparaturbefehle benötigen Administratorrechte. Die App zeigt den Adminstatus sichtbar an und kennzeichnet Befehle, bei denen erhöhte Rechte sinnvoll oder erforderlich sind."))}</p>
    </body>
    </html>
    """


def forum_info_text(output_tail: str = "", translator: Any = None) -> str:
    selftest = run_app_selftest()
    summary = selftest[0] if selftest else None
    lines = [
        f"{APP_NAME} {APP_VERSION}",
        _t(translator, "forum_info.title", "Foreninfo"),
        "=" * 72,
        f"{_t(translator, 'forum_info.created', 'Erstellt')}: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"{_t(translator, 'forum_info.platform', 'Windows/Plattform')}: {platform.platform()}",
        f"{_t(translator, 'forum_info.admin', 'Admin')}: {_t(translator, 'common.yes', 'Ja') if is_admin() else _t(translator, 'common.no', 'Nein')}",
        f"{_t(translator, 'forum_info.data_dir', 'App-Datenpfad')}: {DATA_DIR}",
        f"{_t(translator, 'forum_info.log_dir', 'Logordner')}: {LOG_DIR}",
        f"{_t(translator, 'forum_info.report_dir', 'Berichteordner')}: {REPORT_DIR}",
    ]
    if summary:
        lines.append(f"{_t(translator, 'forum_info.selftest', 'App-Selbsttest')}: {localize_selftest_text(summary.status, translator)} ({localize_selftest_text(summary.detail, translator)})")
    warn = sum(1 for i in selftest if i.severity == "warning")
    err = sum(1 for i in selftest if i.severity == "error")
    lines.append(_t(translator, "forum_info.selftest_summary", "Selbsttest-Zusammenfassung: {errors} Fehler, {warnings} Warnungen, {checks} Prüfungen", errors=err, warnings=warn, checks=len(selftest)))
    if output_tail.strip():
        lines.extend(["", _t(translator, "forum_info.output_tail", "Aktuelle Ausgabe / gekürzt:"), "-" * 72, output_tail[-2500:]])
    return "\n".join(lines)
