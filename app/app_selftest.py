from __future__ import annotations

from .recovery_log import note as _note_fallback
from dataclasses import dataclass
from pathlib import Path
import os
import platform
import shutil
import importlib
import subprocess
import sys
import tempfile
from datetime import datetime
from typing import Any

from .admin_tools import is_admin, is_windows
from .app_info import APP_NAME, APP_VERSION, APP_VERSION_NUMBER, DATA_DIR, LOG_DIR, REPORT_DIR, HISTORY_DB
from .command_catalog import COMMANDS, CATEGORIES
from .help_content import COMMAND_GUIDES, CATEGORY_GUIDES
from .localization import LOCALES_DIR, SUPPORTED_LANGUAGES, translation_reports
from .localization_audit import german_reststring_audit
from .os_compat import detect_windows_profile
from .runtime_paths import asset_dir
from .release_resources import release_document_root
from .runtime_audit_manifest import load_runtime_audit_manifest, synthetic_help_source, synthetic_main_window_source
from .windows_process_isolation import hidden_subprocess_kwargs


@dataclass(frozen=True)
class SelfTestItem:
    area: str
    name: str
    status: str
    severity: str
    detail: str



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


_SELFTEST_TEXT_KEYS: dict[str, str] = {
    "Zusammenfassung": "selftest.area.summary",
    "App": "selftest.area.app",
    "System": "selftest.area.system",
    "Schreibzugriff": "selftest.area.write_access",
    "Werkzeuge": "selftest.area.tools",
    "Diagnosemodule": "selftest.area.diagnostic_modules",
    "Oberfläche": "selftest.area.interface",
    "Hilfe": "selftest.area.help",
    "Katalog": "selftest.area.catalog",
    "Bedienmodus": "selftest.area.mode",
    "Katalog-Audit": "selftest.area.catalog_audit",
    "Release": "selftest.area.release",
    "Lokalisierung": "selftest.area.localization",
    "Sicherheit": "selftest.area.security",
    "Version": "selftest.name.version",
    "Python/Runtime": "selftest.name.python_runtime",
    "Windows": "selftest.name.windows",
    "Administratorrechte": "selftest.name.admin_rights",
    "App-Datenordner": "selftest.name.app_data_dir",
    "Logordner": "selftest.name.log_dir",
    "Berichteordner": "selftest.name.reports_dir",
    "Verlauf-Datenbankordner": "selftest.name.history_db_dir",
    "TEMP-Fallback": "selftest.name.temp_fallback",
    "CMD/Shell": "selftest.name.cmd_shell",
    "PowerShell": "selftest.name.powershell",
    "DISM": "selftest.name.dism",
    "SFC": "selftest.name.sfc",
    "winget": "selftest.name.winget",
    "Windows Terminal": "selftest.name.windows_terminal",
    "CMD-Test": "selftest.name.cmd_test",
    "CIM/WMI-Abfrage": "selftest.name.cim_wmi_query",
    "Historienordner": "selftest.name.history_folder",
    "Leistungscheck-Historie": "selftest.name.performance_history",
    "Stabilitätscheck-Historie": "selftest.name.stability_history",
    "Live-Systemmonitor": "selftest.name.live_monitor",
    "Hardware-Stabilitätscheck": "selftest.name.hardware_stability",
    "Diagnosemodule importierbar": "selftest.name.modules_importable",
    "Icon-Dateien": "selftest.name.icon_files",
    "Theme-Stylesheets": "selftest.name.theme_stylesheets",
    "Kategorie-Hilfen": "selftest.name.category_help",
    "Befehle": "selftest.name.commands",
    "Eindeutige IDs": "selftest.name.unique_ids",
    "COMMAND_GUIDES": "selftest.name.command_guides",
    "Verwaiste Guides": "selftest.name.orphan_guides",
    "Einsteigerfilter": "selftest.name.beginner_filter",
    "Einsteiger-Risiko": "selftest.name.beginner_risk",
    "Erweiterte Wartung im Einsteigerfilter": "selftest.name.advanced_maintenance_beginner",
    "Gate Erweiterte Wartung": "selftest.name.advanced_maintenance_gate",
    "PowerShell/cmd-Quoting": "selftest.name.powershell_cmd_quoting",
    "Eventlog-Backup": "selftest.name.eventlog_backup",
    "Eventlog-Leeren": "selftest.name.eventlog_clear",
    "Pflichtdokumente": "selftest.name.required_docs",
    "Root-Aufräumung": "selftest.name.root_cleanup",
    "Versionsbezug Dokumente": "selftest.name.docs_version_reference",
    "Handbuchabdeckung": "selftest.name.manual_coverage",
    "Sprachkataloge": "selftest.name.language_catalogs",
    "Katalogqualität": "selftest.name.catalog_quality",
    "Katalogordner": "selftest.name.catalog_folder",
    "Dialog-_tr-Audit": "selftest.name.dialog_tr_audit",
    "Deutsch-Reststring-Audit": "selftest.name.german_reststring_audit",
    "Datenpfad": "selftest.name.data_path",
    "Gesamtstatus": "selftest.name.overall_status",
    "Ja": "common.yes",
    "Nein": "common.no",
    "Warnungen": "status.warning_plural",
    "Fehler": "status.error",
    "Beschreibbar": "selftest.status.writable",
    "Blockiert": "selftest.status.blocked",
    "Gefunden": "selftest.status.found",
    "Nicht gefunden": "selftest.status.not_found",
    "Lesbar": "selftest.status.readable",
    "Problem": "status.problem",
    "Vorhanden": "selftest.status.present",
    "Unvollständig": "selftest.status.incomplete",
    "Fehlend": "selftest.status.missing",
    "Vollständig": "selftest.status.complete",
    "Doppelt": "selftest.status.duplicate",
    "Keine": "selftest.status.none",
    "Enthalten": "selftest.status.included",
    "Nicht enthalten": "selftest.status.not_included",
    "Prüfen": "selftest.status.check",
    "Fehlen": "selftest.status.missing_plural",
    "Geeignet": "selftest.status.suitable",
    "Inventar": "selftest.status.inventory",
    "Zeitüberschreitung": "selftest.status.timeout",
    "README aktuell": "selftest.name.readme_current",
    "Analyse-/Bericht-Smoke-Test": "selftest.name.analysis_report_smoke",
}

_SELFTEST_EXACT_DETAIL_KEYS: dict[str, str] = {
    "System-Shell wurde nicht gefunden.": "selftest.detail.shell_not_found",
    "PowerShell/pwsh wurde nicht im PATH gefunden.": "selftest.detail.powershell_not_found",
    "Worker, Dialog, Datenträgerkontext, VRAM-Ermittlung sowie Snapshot-/CSV-Export sind im Code vorhanden.": "selftest.detail.live_monitor_ok",
    "Stabilitätscheck-Codepfad wirkt unvollständig.": "selftest.detail.stability_incomplete",
    "CPU-/RAM-/GPU-Prüfpfad und Historienablage sind vorhanden.": "selftest.detail.stability_ok",
    "Alle Kategorien haben Hilfetext.": "selftest.detail.category_help_ok",
    "Keine doppelten Command-IDs.": "selftest.detail.no_duplicate_ids",
    "Keine verwaisten Hilfetexte.": "selftest.detail.no_orphan_guides",
    "Keine Hochrisiko-Befehle im Einsteigerfilter.": "selftest.detail.no_high_risk_beginner",
    "Erweiterte Wartung ist nicht im Einsteigerfilter.": "selftest.detail.advanced_not_beginner",
    "Standard gesperrt, Menü-/Einstellungsfreischaltung vorhanden.": "selftest.detail.advanced_gate_ok",
    "Gate-Mechanik im MainWindow unvollständig.": "selftest.detail.advanced_gate_incomplete",
    "Keine PowerShell-$Variablen in shell=cmd und keine verschachtelten PowerShell-Aufrufe über cmd.": "selftest.detail.quoting_ok",
    "Reiner Backup-Befehl exportiert nur und löscht nicht.": "selftest.detail.eventlog_backup_ok",
    "eventlogs_backup ist nicht korrekt abgesichert.": "selftest.detail.eventlog_backup_bad",
    "Backup steht vor Leeren; nur erfolgreich exportierte Protokolle werden geleert.": "selftest.detail.eventlog_clear_ok",
    "eventlogs_clear_after_backup erfüllt die Sicherheitsregeln nicht.": "selftest.detail.eventlog_clear_bad",
    "README, Known Issues, Build-Info, Release Notes, aktuelle README und Release-Checkliste sind vorhanden.": "selftest.detail.required_docs_ok",
    "README_AKTUELL und RELEASE_NOTES liegen nicht mehr im Paket-Root.": "selftest.detail.root_cleanup_ok",
    "Handbuch deckt Leistungscheck, Stabilitätscheck, Geräte-/Treibercheck, Windows-Fehleranalyse, Historie, Live-Monitor, Mehrsprachigkeit, Modi und Erweiterte Wartung ab.": "selftest.detail.manual_coverage_ok",
    "Geräte-/Treibercheck und Windows-Fehleranalyse: Parser, Auswertung sowie TXT/JSON/HTML-Berichte erfolgreich geprüft.": "selftest.detail.analysis_report_smoke_ok",
    "Keine leeren Werte, keine offensichtlichen Platzhalter, keine zusätzlichen Schlüssel.": "selftest.detail.catalog_quality_ok",
    "Alle Dialogklassen mit self._tr(...) besitzen eine eigene Methode oder LocalizedDialogMixin.": "selftest.detail.dialog_tr_ok",
    "App läuft erhöht.": "selftest.detail.app_elevated",
    "main_window.py nicht lesbar": "selftest.detail.main_window_unreadable",
    "Noch nicht vorhanden:": "selftest.detail.not_yet_available_prefix",
}


def localize_selftest_text(text: object, translator: Any = None) -> str:
    raw = str(text)
    key = _SELFTEST_TEXT_KEYS.get(raw)
    if key:
        return _t(translator, key, raw)
    key = _SELFTEST_EXACT_DETAIL_KEYS.get(raw)
    if key:
        return _t(translator, key, raw)

    if raw.startswith("Fehlend: "):
        return _t(translator, "selftest.detail.prefix_missing", "Fehlend: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Im Root gefunden: "):
        return _t(translator, "selftest.detail.prefix_root_found", "Im Root gefunden: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Riskante Dialogpfade: "):
        return _t(translator, "selftest.detail.prefix_risky_dialogs", "Riskante Dialogpfade: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Leere Werte: "):
        return _t(translator, "selftest.detail.prefix_empty_values", "Leere Werte: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Platzhalter/Schlüsselwerte: "):
        return _t(translator, "selftest.detail.prefix_placeholder_values", "Platzhalter/Schlüsselwerte: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Zusatzschlüssel: "):
        return _t(translator, "selftest.detail.prefix_extra_keys", "Zusatzschlüssel: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Identische Fach-/Produktbegriffe gegenüber Deutsch: "):
        return _t(translator, "selftest.detail.prefix_identical_terms", "Identische Fach-/Produktbegriffe gegenüber Deutsch: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Noch nicht vorhanden: "):
        return _t(translator, "selftest.detail.not_yet_available", "Noch nicht vorhanden: {path}", path=raw.split(": ", 1)[1])
    if raw.startswith("Fehlende Kataloge: "):
        return _t(translator, "selftest.detail.missing_catalogs", "Fehlende Kataloge: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Fehlende Schlüssel gegenüber de.json: "):
        return _t(translator, "selftest.detail.missing_keys_against_german", "Fehlende Schlüssel gegenüber de.json: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Ohne ") and "-Bezug: " in raw:
        left, items = raw.split(": ", 1)
        version = left.removeprefix("Ohne ").removesuffix("-Bezug")
        return _t(translator, "selftest.detail.docs_version_missing", "Ohne {version}-Bezug: {items}", version=version, items=items)
    if raw.startswith("Live-Monitor-Codepfad wirkt unvollständig. Fehlend: "):
        return _t(translator, "selftest.detail.live_monitor_missing", "Live-Monitor-Codepfad wirkt unvollständig. Fehlend: {items}", items=raw.split(": ", 1)[1])
    if raw.startswith("Aktueller Datenpfad: "):
        rest = raw.split(": ", 1)[1]
        safe_suffix = ". Liegt nicht in typischen überwachten Benutzerordnern."
        protected_suffix = ". Liegt möglicherweise in einem überwachten Benutzerordner."
        if rest.endswith(safe_suffix):
            path = rest[:-len(safe_suffix)]
            note = _t(translator, "selftest.detail.data_path_safe", "Liegt nicht in typischen überwachten Benutzerordnern.")
            return _t(translator, "selftest.detail.current_data_path_with_note", "Aktueller Datenpfad: {path}. {note}", path=path, note=note)
        if rest.endswith(protected_suffix):
            path = rest[:-len(protected_suffix)]
            note = _t(translator, "selftest.detail.data_path_protected", "Liegt möglicherweise in einem überwachten Benutzerordner.")
            return _t(translator, "selftest.detail.current_data_path_with_note", "Aktueller Datenpfad: {path}. {note}", path=path, note=note)
        return _t(translator, "selftest.detail.current_data_path", "Aktueller Datenpfad: {path}", path=rest)

    import re
    match = re.match(r"^(.+?) wurde nicht im PATH gefunden\. Optionales Komfortwerkzeug\.$", raw)
    if match:
        return _t(translator, "selftest.detail.tool_not_in_path_optional", "{tool} wurde nicht im PATH gefunden. Optionales Komfortwerkzeug.", tool=match.group(1))
    match = re.match(r"^(.+?) wurde nicht im PATH gefunden\.$", raw)
    if match:
        return _t(translator, "selftest.detail.tool_not_in_path", "{tool} wurde nicht im PATH gefunden.", tool=match.group(1))
    match = re.match(r"^(.+?) · (\d+) lesbare Einträge$", raw)
    if match:
        return _t(translator, "selftest.detail.readable_entries", "{path} · {count} lesbare Einträge", path=match.group(1), count=match.group(2))
    match = re.match(r"^(.+?) · (\d+) lesbare Einträge, (\d+) fehlerhafte Zeile\(n\)$", raw)
    if match:
        return _t(translator, "selftest.detail.readable_entries_with_errors", "{path} · {count} lesbare Einträge, {errors} fehlerhafte Zeile(n)", path=match.group(1), count=match.group(2), errors=match.group(3))
    match = re.match(r"^main_window\.py nicht parsebar: (.*)$", raw)
    if match:
        return _t(translator, "selftest.detail.main_window_parse_error", "main_window.py nicht parsebar: {error}", error=match.group(1))
    match = re.match(r"^(\d+) Fehler · (\d+) Warnungen · (\d+) fachliche Prüfungen$", raw)
    if match:
        return _t(translator, "selftest.detail.summary_counts", "{errors} Fehler · {warnings} Warnungen · {checks} fachliche Prüfungen", errors=match.group(1), warnings=match.group(2), checks=match.group(3))
    match = re.match(r"^(\d+) Sprachen \(([^)]*)\), (\d+) Schlüssel insgesamt\. Deutsch bleibt Fallback\.$", raw)
    if match:
        return _t(translator, "selftest.detail.language_catalogs_ok", "{languages} Sprachen ({codes}), {keys} Schlüssel insgesamt. Deutsch bleibt Fallback.", languages=match.group(1), codes=match.group(2), keys=match.group(3))
    match = re.match(r"^(\d+)/(\d+) Pflichticons vorhanden\.$", raw)
    if match:
        return _t(translator, "selftest.detail.required_icons_ok", "{present}/{total} Pflichticons vorhanden.", present=match.group(1), total=match.group(2))
    match = re.match(r"^(\d+) Kategorien · (\d+) eindeutige IDs$", raw)
    if match:
        return _t(translator, "selftest.detail.catalog_counts", "{categories} Kategorien · {ids} eindeutige IDs", categories=match.group(1), ids=match.group(2))
    match = re.match(r"^(\d+) Einsteiger-IDs\. Fehlend im Katalog: (.*)$", raw)
    if match:
        return _t(translator, "selftest.detail.beginner_ids", "{count} Einsteiger-IDs. Fehlend im Katalog: {missing}", count=match.group(1), missing=match.group(2))
    match = re.match(r"^(\d+)/(\d+) Guides\. Fehlend: (.*)$", raw)
    if match:
        return _t(translator, "selftest.detail.command_guides", "{present}/{total} Guides. Fehlend: {missing}", present=match.group(1), total=match.group(2), missing=match.group(3))
    match = re.match(r"^Alle zentralen Release-Dokumente verweisen auf (.*)\.$", raw)
    if match:
        return _t(translator, "selftest.detail.docs_version_ok", "Alle zentralen Release-Dokumente verweisen auf {version}.", version=match.group(1))
    match = re.match(r"^Betriebssystembuild: (.*)$", raw)
    if match:
        return _t(translator, "selftest.detail.os_build", "Betriebssystembuild: {build}", build=match.group(1))
    match = re.match(r"^Windows-Version: (.*)$", raw)
    if match:
        return _t(translator, "selftest.detail.windows_version", "Windows-Version: {version}", version=match.group(1))
    return raw


def _check_writable_dir(path: Path) -> tuple[bool, str]:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".sioni_write_test"
        probe.write_text("ok", encoding="utf-8")
        try:
            probe.unlink()
        except OSError:
            pass
        return True, str(path)
    except Exception as exc:
        return False, f"{path} · {type(exc).__name__}: {exc}"


def _which(name: str) -> str:
    try:
        return shutil.which(name) or ""
    except Exception:
        return ""


def _run_probe(cmd: list[str], timeout: float = 4.0) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            **hidden_subprocess_kwargs(enabled=is_windows()),
        )
        text = (completed.stdout or completed.stderr or "").strip()
        text = " ".join(text.split())[:240]
        if completed.returncode == 0:
            return True, text or "OK"
        return False, f"Exit {completed.returncode}: {text}"
    except FileNotFoundError:
        return False, "Nicht gefunden"
    except subprocess.TimeoutExpired:
        return False, "Zeitüberschreitung"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _windows_build_selftest_detail() -> str:
    """Return a user-readable Windows build line for the self-test table.

    platform.platform() produces raw strings such as
    "Windows-11-10.0.26200-SP0". For users and support reports the
    Windows registry build + UBR value is clearer, e.g.
    "Betriebssystembuild: 26200.8524".
    """
    if not is_windows():
        return platform.platform()

    profile = detect_windows_profile()
    build = str(profile.build or "").strip()
    ubr = ""

    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            def read_value(name: str) -> str:
                try:
                    value, _typ = winreg.QueryValueEx(key, name)
                    return str(value).strip()
                except OSError:
                    return ""

            build = read_value("CurrentBuildNumber") or build
            ubr = read_value("UBR")
    except Exception:
        # Fallback bleibt bewusst harmlos: RtlGetVersion liefert zumindest die
        # Hauptbuildnummer; platform.platform() nur als letzte technische Reserve.
        _note_fallback()

    full_build = build
    if build and ubr and not build.endswith(f".{ubr}"):
        full_build = f"{build}.{ubr}"
    if full_build:
        return f"Betriebssystembuild: {full_build}"
    if profile.version_text:
        return f"Windows-Version: {profile.version_text}"
    return platform.platform()


def _powershell_command() -> str:
    return _which("pwsh.exe") or _which("powershell.exe") or _which("pwsh") or _which("powershell")


def _beginner_command_ids_from_source() -> set[str]:
    try:
        tree = __import__("ast").parse(_main_window_source_text())
    except Exception:
        return set()
    ids: set[str] = set()
    for node in tree.body:
        if isinstance(node, __import__("ast").Assign):
            for target in node.targets:
                if isinstance(target, __import__("ast").Name) and target.id == "BEGINNER_COMMAND_IDS":
                    if isinstance(node.value, __import__("ast").Set):
                        for item in node.value.elts:
                            if isinstance(item, __import__("ast").Constant) and isinstance(item.value, str):
                                ids.add(item.value)
    return ids


def _main_window_source_text() -> str:
    try:
        return Path(__file__).with_name("main_window.py").read_text(encoding="utf-8")
    except Exception:
        try:
            return synthetic_main_window_source()
        except Exception:
            return ""


def _help_source_text() -> str:
    try:
        return Path(__file__).with_name("help_content.py").read_text(encoding="utf-8")
    except Exception:
        try:
            return synthetic_help_source()
        except Exception:
            return ""


def _german_reststring_audit_data() -> dict[str, object]:
    source_dir = Path(__file__).resolve().parent
    if any(source_dir.glob("*.py")):
        return german_reststring_audit(source_dir)
    try:
        data = load_runtime_audit_manifest().get("german_reststring_audit", {})
        return dict(data) if isinstance(data, dict) else {}
    except Exception:
        return {}


def _localization_dialog_audit_findings(source: str) -> list[str]:
    """Detect dialog classes that call self._tr(...) without a local or inherited fallback."""
    if not source:
        return ["main_window.py nicht lesbar"]
    try:
        import ast
        tree = ast.parse(source)
    except Exception as exc:
        return [f"main_window.py nicht parsebar: {type(exc).__name__}: {exc}"]

    findings: list[str] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases: set[str] = set()
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.add(base.id)
            elif isinstance(base, ast.Attribute):
                bases.add(base.attr)
        methods = {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
        uses_self_tr = any(
            isinstance(item, ast.Attribute)
            and isinstance(item.value, ast.Name)
            and item.value.id == "self"
            and item.attr == "_tr"
            for item in ast.walk(node)
        )
        if uses_self_tr and "_tr" not in methods and "LocalizedDialogMixin" not in bases:
            findings.append(f"{node.name}: self._tr ohne lokale Methode/Mixin")
    return findings


def _catalog_audit_findings() -> list[str]:
    findings: list[str] = []
    for spec in COMMANDS:
        for command in spec.commands:
            command_text = str(command)
            lower = command_text.lower().strip()
            shell = spec.shell
            if shell == "cmd" and __import__("re").search(r"(?<!%)\$[A-Za-z_][A-Za-z0-9_]*", command_text):
                findings.append(f"{spec.id}: PowerShell-$Variable in shell=cmd")
            if shell == "cmd" and __import__("re").match(r"(?i)^(powershell|powershell\.exe)\b", lower):
                findings.append(f"{spec.id}: verschachteltes PowerShell über shell=cmd")
            if shell == "powershell" and __import__("re").match(r"(?i)^(powershell|powershell\.exe)\b", lower):
                findings.append(f"{spec.id}: shell=powershell enthält PowerShell-Präfix")
    return findings



def _check_jsonl_readable(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return True, f"Noch nicht vorhanden: {path}"
    valid = 0
    invalid = 0
    try:
        import json
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                if isinstance(data, dict):
                    valid += 1
                else:
                    invalid += 1
            except Exception:
                invalid += 1
        if invalid:
            return False, f"{path} · {valid} lesbare Einträge, {invalid} fehlerhafte Zeile(n)"
        return True, f"{path} · {valid} lesbare Einträge"
    except Exception as exc:
        return False, f"{path} · {type(exc).__name__}: {exc}"


def _add_runtime_selftests(items: list[SelfTestItem]) -> None:
    source = _main_window_source_text()
    history_dir = DATA_DIR / "diagnose_history"
    ok, detail = _check_writable_dir(history_dir)
    items.append(SelfTestItem(
        "Diagnosemodule",
        "Historienordner",
        "Beschreibbar" if ok else "Blockiert",
        "ok" if ok else "error",
        detail,
    ))

    for filename, label in [
        ("leistungscheck_history.jsonl", "Leistungscheck-Historie"),
        ("stabilitaetscheck_history.jsonl", "Stabilitätscheck-Historie"),
    ]:
        ok, detail = _check_jsonl_readable(history_dir / filename)
        items.append(SelfTestItem(
            "Diagnosemodule",
            label,
            "Lesbar" if ok else "Problem",
            "ok" if ok else "warning",
            detail,
        ))

    telemetry_tokens = [
        "class TelemetrySampleWorker",
        "class LiveTelemetryPanel",
        "class LiveSystemMonitorDialog",
        "sample_ready = Signal(object)",
        "gpu_vram_gb",
        "disk_scope",
        "disk_count",
        "save_snapshot_report",
        "export_samples_csv",
    ]
    missing_telemetry_tokens = [token for token in telemetry_tokens if token not in source]
    telemetry_ok = not missing_telemetry_tokens
    items.append(SelfTestItem(
        "Diagnosemodule",
        "Live-Systemmonitor",
        "Vorhanden" if telemetry_ok else "Unvollständig",
        "ok" if telemetry_ok else "warning",
        "Worker, Dialog, Datenträgerkontext, VRAM-Ermittlung sowie Snapshot-/CSV-Export sind im Code vorhanden." if telemetry_ok else "Live-Monitor-Codepfad wirkt unvollständig. Fehlend: " + ", ".join(missing_telemetry_tokens),
    ))

    stability_tokens = [
        "class HardwareStabilityWorker",
        "def _cpu_probe",
        "def _memory_probe",
        "def _gpu_probe",
        "save_stability_history(result)",
    ]
    stability_ok = all(token in source for token in stability_tokens)
    items.append(SelfTestItem(
        "Diagnosemodule",
        "Hardware-Stabilitätscheck",
        "Vorhanden" if stability_ok else "Unvollständig",
        "ok" if stability_ok else "error",
        "CPU-/RAM-/GPU-Prüfpfad und Historienablage sind vorhanden." if stability_ok else "Stabilitätscheck-Codepfad wirkt unvollständig.",
    ))

    modules = ["diagnostics", "status_dashboard", "windows_update_center", "history_store", "support_package", "device_driver_check", "windows_event_analysis"]
    failed: list[str] = []
    for name in modules:
        try:
            importlib.import_module(f".{name}", package=__package__ or "app")
        except Exception as exc:
            failed.append(f"{name}: {type(exc).__name__}")
    items.append(SelfTestItem(
        "App",
        "Diagnosemodule importierbar",
        "OK" if not failed else "Problem",
        "ok" if not failed else "error",
        "Import erfolgreich: " + ", ".join(modules) if not failed else " · ".join(failed),
    ))

    smoke_ok, smoke_detail = _diagnostic_report_smoke_test()
    items.append(SelfTestItem(
        "Diagnosemodule",
        "Analyse-/Bericht-Smoke-Test",
        "OK" if smoke_ok else "Problem",
        "ok" if smoke_ok else "error",
        smoke_detail,
    ))

    assets_dir = asset_dir()
    required_icons = [
        "app_icon.svg",
        "ico_status_ready.svg",
        "ico_refresh.svg",
        "ico_copy.svg",
        "ico_close.svg",
        "cat_hardware.svg",
        "ico_status_cpu.svg",
        "ico_status_ram.svg",
        "ico_status_gpu.svg",
        "ico_status_disk.svg",
        "ico_status_history.svg",
        "ico_device.svg",
        "ico_event.svg",
        "ico_export.svg",
    ]
    missing_icons = [name for name in required_icons if not (assets_dir / name).exists()]
    items.append(SelfTestItem(
        "Oberfläche",
        "Icon-Dateien",
        "OK" if not missing_icons else "Fehlend",
        "ok" if not missing_icons else "warning",
        f"{len(required_icons) - len(missing_icons)}/{len(required_icons)} Pflichticons vorhanden." if not missing_icons else "Fehlend: " + ", ".join(missing_icons),
    ))

    try:
        from .styles import stylesheet_for_theme
        themes = {
            "light": stylesheet_for_theme("light"),
            "light_elegant": stylesheet_for_theme("light_elegant"),
            "dark": stylesheet_for_theme("dark"),
            "dark_gray": stylesheet_for_theme("dark_gray"),
        }
        ok = all(bool(value.strip()) for value in themes.values()) and len(set(themes.values())) == len(themes)
        detail = " · ".join(f"{name}: {len(value)} Zeichen" for name, value in themes.items())
    except Exception as exc:
        ok = False
        detail = f"{type(exc).__name__}: {exc}"
    items.append(SelfTestItem(
        "Oberfläche",
        "Theme-Stylesheets",
        "OK" if ok else "Problem",
        "ok" if ok else "warning",
        detail,
    ))

    missing_category_guides = sorted(set(CATEGORIES) - set(CATEGORY_GUIDES))
    items.append(SelfTestItem(
        "Hilfe",
        "Kategorie-Hilfen",
        "Vollständig" if not missing_category_guides else "Unvollständig",
        "ok" if not missing_category_guides else "warning",
        "Alle Kategorien haben Hilfetext." if not missing_category_guides else "Fehlend: " + ", ".join(missing_category_guides),
    ))


def _diagnostic_report_smoke_test() -> tuple[bool, str]:
    """Exercise both read-only diagnostic analysis/report pipelines without Windows access."""
    try:
        import base64
        import json
        from tempfile import TemporaryDirectory
        from .device_driver_check import analyse_device_driver_data, write_reports as write_device_reports
        from .windows_event_analysis import analyse_event_data, write_reports as write_event_reports, _load_json_from_stdout

        device_data = {
            "Timestamp": "2026-06-16 12:00:00",
            "ComputerName": "SWT-RC-TEST",
            "PnpAvailable": True,
            "Devices": [
                {"Status": "OK", "FriendlyName": "Testgerät OK", "Class": "System", "Problem": "", "InstanceId": "TEST\\OK"},
                {"Status": "Unknown", "FriendlyName": "Unbekanntes Testgerät", "Class": "USB", "Problem": "28", "InstanceId": "TEST\\UNKNOWN"},
            ],
            "Drivers": [
                {"Manufacturer": "Sioni Test", "DeviceName": "Testgerät OK", "DriverDate": "2025-01-01", "DeviceClass": "System", "DriverVersion": "1.0", "InfName": "test.inf", "IsSigned": "True", "Signer": "Sioni Test"},
                {"Manufacturer": "Sioni Test", "DeviceName": "Altes Testgerät", "DriverDate": "2015-01-01", "DeviceClass": "USB", "DriverVersion": "0.9", "InfName": "old.inf", "IsSigned": "False", "Signer": ""},
            ],
        }
        event_data = {
            "Timestamp": "2026-06-16 12:00:00",
            "ComputerName": "SWT-RC-TEST",
            "Since": "2026-06-09 12:00:00",
            "Days": 7,
            "LogStats": [
                {"LogName": "System", "Available": True, "Count": 4, "Error": ""},
                {"LogName": "Application", "Available": True, "Count": 1, "Error": ""},
                {"LogName": "Setup", "Available": True, "Count": 1, "Error": ""},
            ],
            "Events": [
                {"LogName": "System", "TimeCreated": "2026-06-16 10:00:00", "Level": 1, "LevelDisplayName": "Critical", "ProviderName": "Microsoft-Windows-Kernel-Power", "Id": 41, "Message": "The system rebooted without cleanly shutting down."},
                {"LogName": "System", "TimeCreated": "2026-06-16 09:00:00", "Level": 2, "LevelDisplayName": "Error", "ProviderName": "Microsoft-Windows-WHEA-Logger", "Id": 18, "Message": "A fatal hardware error has occurred."},
                {"LogName": "System", "TimeCreated": "2026-06-15 09:00:00", "Level": 2, "LevelDisplayName": "Error", "ProviderName": "Disk", "Id": 153, "Message": "The IO operation was retried."},
                {"LogName": "System", "TimeCreated": "2026-06-14 09:00:00", "Level": 3, "LevelDisplayName": "Warning", "ProviderName": "Microsoft-Windows-DistributedCOM", "Id": 10016, "Message": "Application-specific permission settings do not grant Local Activation permission."},
                {"LogName": "Application", "TimeCreated": "2026-06-13 09:00:00", "Level": 2, "LevelDisplayName": "Error", "ProviderName": "Application Error", "Id": 1000, "Message": "Faulting application test.exe"},
                {"LogName": "Setup", "TimeCreated": "2026-06-12 09:00:00", "Level": 2, "LevelDisplayName": "Error", "ProviderName": "Microsoft-Windows-WindowsUpdateClient", "Id": 20, "Message": "Installation failure."},
            ],
        }

        from .console_encoding import decode_console_output
        umlaut_sample = "1092096 Datensätze verarbeitet.\n17651 große Datensätze\nPhasendauer (Indexüberprüfung):\nfür"
        if decode_console_output(umlaut_sample.encode("cp1252"), preferred="cp850") != umlaut_sample:
            return False, "ANSI-Ausgabe wurde im Konsolen-Encoding-Test nicht korrekt dekodiert."
        if decode_console_output(umlaut_sample.encode("cp850"), preferred="cp850") != umlaut_sample:
            return False, "OEM-Ausgabe wurde im Konsolen-Encoding-Test nicht korrekt dekodiert."

        direct = json.dumps({"ok": True}, ensure_ascii=False)
        encoded = base64.b64encode(direct.encode("utf-8")).decode("ascii")
        if _load_json_from_stdout(direct).get("ok") is not True or _load_json_from_stdout(encoded).get("ok") is not True:
            return False, "JSON-/Base64-JSON-Parser lieferte kein gültiges Ergebnis."

        with TemporaryDirectory(prefix="swt_rc_smoke_") as tmp:
            root = Path(tmp)
            device_analysis = analyse_device_driver_data(device_data)
            d_txt, d_json, _ = write_device_reports(root / "device", device_data, device_analysis)
            event_analysis = analyse_event_data(event_data)
            e_txt, e_json, e_html, _ = write_event_reports(root / "event", event_data, event_analysis)
            paths = [d_txt, d_json, e_txt, e_json, e_html]
            if not all(path.exists() and path.stat().st_size > 0 for path in paths):
                return False, "Mindestens eine erwartete Berichtsdatei fehlt oder ist leer."
            json.loads(d_json.read_text(encoding="utf-8"))
            json.loads(e_json.read_text(encoding="utf-8"))
            if int(event_analysis.get("summary", {}).get("critical", 0)) < 1:
                return False, "Synthetisches kritisches Ereignis wurde nicht erkannt."
            if not event_analysis.get("recommendations"):
                return False, "Synthetische Ereignisse erzeugten keine Empfehlungen."
            if int(device_analysis.get("summary", {}).get("problem_devices", 0)) < 1:
                return False, "Synthetisches Problemgerät wurde nicht erkannt."
        return True, "Geräte-/Treibercheck und Windows-Fehleranalyse: Parser, Auswertung sowie TXT/JSON/HTML-Berichte erfolgreich geprüft."
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"

def _add_catalog_selftests(items: list[SelfTestItem]) -> None:
    command_ids = [spec.id for spec in COMMANDS]
    unique_ids = set(command_ids)
    duplicate_ids = sorted({cid for cid in command_ids if command_ids.count(cid) > 1})
    guide_missing = sorted(set(command_ids) - set(COMMAND_GUIDES))
    guide_orphans = sorted(set(COMMAND_GUIDES) - set(command_ids))

    items.append(SelfTestItem(
        "Katalog",
        "Befehle",
        str(len(COMMANDS)),
        "ok" if len(COMMANDS) >= 1 else "error",
        f"{len(CATEGORIES)} Kategorien · {len(unique_ids)} eindeutige IDs",
    ))
    items.append(SelfTestItem(
        "Katalog",
        "Eindeutige IDs",
        "OK" if not duplicate_ids else "Doppelt",
        "ok" if not duplicate_ids else "error",
        "Keine doppelten Command-IDs." if not duplicate_ids else ", ".join(duplicate_ids),
    ))
    items.append(SelfTestItem(
        "Katalog",
        "COMMAND_GUIDES",
        "Vollständig" if not guide_missing else "Unvollständig",
        "ok" if not guide_missing else "error",
        f"{len(COMMAND_GUIDES)}/{len(COMMANDS)} Guides. Fehlend: {', '.join(guide_missing) if guide_missing else 'keine'}",
    ))
    items.append(SelfTestItem(
        "Katalog",
        "Verwaiste Guides",
        "Keine" if not guide_orphans else "Vorhanden",
        "ok" if not guide_orphans else "warning",
        "Keine verwaisten Hilfetexte." if not guide_orphans else ", ".join(guide_orphans[:12]),
    ))

    beginner_ids = _beginner_command_ids_from_source()
    missing_beginner_ids = sorted(beginner_ids - unique_ids)
    beginner_specs = [spec for spec in COMMANDS if spec.id in beginner_ids]
    beginner_high = sorted(spec.id for spec in beginner_specs if spec.risk == "hoch")
    beginner_maintenance = sorted(spec.id for spec in beginner_specs if spec.category == "Erweiterte Wartung")

    items.append(SelfTestItem(
        "Bedienmodus",
        "Einsteigerfilter",
        "OK" if beginner_ids and not missing_beginner_ids else "Problem",
        "ok" if beginner_ids and not missing_beginner_ids else "error",
        f"{len(beginner_ids)} Einsteiger-IDs. Fehlend im Katalog: {', '.join(missing_beginner_ids) if missing_beginner_ids else 'keine'}",
    ))
    items.append(SelfTestItem(
        "Bedienmodus",
        "Einsteiger-Risiko",
        "OK" if not beginner_high else "Problem",
        "ok" if not beginner_high else "error",
        "Keine Hochrisiko-Befehle im Einsteigerfilter." if not beginner_high else ", ".join(beginner_high),
    ))
    items.append(SelfTestItem(
        "Bedienmodus",
        "Erweiterte Wartung im Einsteigerfilter",
        "Nicht enthalten" if not beginner_maintenance else "Enthalten",
        "ok" if not beginner_maintenance else "error",
        "Erweiterte Wartung ist nicht im Einsteigerfilter." if not beginner_maintenance else ", ".join(beginner_maintenance),
    ))

    main_source = _main_window_source_text()
    gate_ok = all(token in main_source for token in [
        "advanced_maintenance_enabled_setting",
        "def _advanced_maintenance_visible",
        'if spec.category == "Erweiterte Wartung":',
        "Erweiterte Wartung im Expertenmodus freischalten",
    ])
    default_locked = any(
        token in main_source
        for token in (
            'data.get("advanced_maintenance_enabled", False)',
            'coerce_bool(data.get("advanced_maintenance_enabled"), False)',
        )
    )
    items.append(SelfTestItem(
        "Bedienmodus",
        "Gate Erweiterte Wartung",
        "OK" if gate_ok and default_locked else "Problem",
        "ok" if gate_ok and default_locked else "error",
        "Standard gesperrt, Menü-/Einstellungsfreischaltung vorhanden." if gate_ok and default_locked else "Gate-Mechanik im MainWindow unvollständig.",
    ))

    audit_findings = _catalog_audit_findings()
    items.append(SelfTestItem(
        "Katalog-Audit",
        "PowerShell/cmd-Quoting",
        "OK" if not audit_findings else "Problem",
        "ok" if not audit_findings else "error",
        "Keine PowerShell-$Variablen in shell=cmd und keine verschachtelten PowerShell-Aufrufe über cmd." if not audit_findings else " · ".join(audit_findings[:8]),
    ))

    by_id = {spec.id: spec for spec in COMMANDS}
    backup = by_id.get("eventlogs_backup")
    clear = by_id.get("eventlogs_clear_after_backup")
    backup_ok = bool(backup and backup.shell == "powershell" and "wevtutil epl" in backup.commands[0] and "wevtutil cl" not in backup.commands[0])
    clear_cmd = clear.commands[0] if clear else ""
    clear_ok = bool(
        clear and clear.shell == "powershell" and clear.risk == "hoch"
        and "wevtutil epl" in clear_cmd and "wevtutil cl" in clear_cmd
        and clear_cmd.find("wevtutil epl") < clear_cmd.find("wevtutil cl")
        and "$exported += $name" in clear_cmd and "foreach($name in $exported)" in clear_cmd
    )
    items.append(SelfTestItem(
        "Katalog-Audit",
        "Eventlog-Backup",
        "OK" if backup_ok else "Problem",
        "ok" if backup_ok else "error",
        "Reiner Backup-Befehl exportiert nur und löscht nicht." if backup_ok else "eventlogs_backup ist nicht korrekt abgesichert.",
    ))
    items.append(SelfTestItem(
        "Katalog-Audit",
        "Eventlog-Leeren",
        "OK" if clear_ok else "Problem",
        "ok" if clear_ok else "error",
        "Backup steht vor Leeren; nur erfolgreich exportierte Protokolle werden geleert." if clear_ok else "eventlogs_clear_after_backup erfüllt die Sicherheitsregeln nicht.",
    ))




def _release_doc_suffix() -> str:
    """Return the current release identifier used in bundled release document names."""
    return "v" + APP_VERSION_NUMBER.replace(".", "_")


def _release_doc_label() -> str:
    return APP_VERSION.replace(" Pro", "").strip()


def _add_release_selftests(items: list[SelfTestItem]) -> None:
    package_root = release_document_root()
    suffix = _release_doc_suffix()
    label = _release_doc_label()

    release_notes_file = package_root / "release_notes" / f"RELEASE_NOTES_{suffix}.txt"
    readme_current_file = package_root / "readme_aktuell" / f"README_AKTUELL_{suffix}.txt"
    checklist_file = package_root / "release_checklists" / f"RELEASE_CHECKLIST_{suffix}.txt"

    expected_files = [
        (package_root / "README.txt", "README.txt"),
        (package_root / "KNOWN_ISSUES.txt", "KNOWN_ISSUES.txt"),
        (package_root / "BUILD_INFO.txt", "BUILD_INFO.txt"),
        (release_notes_file, f"Release Notes {label}"),
        (readme_current_file, f"README aktuell {label}"),
        (checklist_file, f"Release-Checkliste {label}"),
    ]
    missing = [name for path, name in expected_files if not path.exists()]
    items.append(SelfTestItem(
        "Release",
        "Pflichtdokumente",
        "OK" if not missing else "Fehlend",
        "ok" if not missing else "warning",
        "README, Known Issues, Build-Info, Release Notes, aktuelle README und Release-Checkliste sind vorhanden." if not missing else "Fehlend: " + ", ".join(missing),
    ))

    root_readmes = sorted(package_root.glob("README_AKTUELL*.txt"))
    root_release_notes = sorted(package_root.glob("RELEASE_NOTES*.txt"))
    clutter = [p.name for p in root_readmes + root_release_notes]
    items.append(SelfTestItem(
        "Release",
        "Root-Aufräumung",
        "OK" if not clutter else "Prüfen",
        "ok" if not clutter else "warning",
        "README_AKTUELL und RELEASE_NOTES liegen nicht mehr im Paket-Root." if not clutter else "Im Root gefunden: " + ", ".join(clutter[:8]),
    ))

    def _safe_text(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""

    docs = {
        "README": _safe_text(package_root / "README.txt"),
        "Known Issues": _safe_text(package_root / "KNOWN_ISSUES.txt"),
        "Release Notes": _safe_text(release_notes_file),
        "Release-Checkliste": _safe_text(checklist_file),
        "aktuelle README": _safe_text(readme_current_file),
    }
    stale = [name for name, text in docs.items() if label not in text]
    items.append(SelfTestItem(
        "Release",
        "Versionsbezug Dokumente",
        "OK" if not stale else "Prüfen",
        "ok" if not stale else "warning",
        f"Alle zentralen Release-Dokumente verweisen auf {label}." if not stale else f"Ohne {label}-Bezug: " + ", ".join(stale),
    ))

    help_source = _help_source_text()
    help_tokens = [
        "Sioni Leistungscheck",
        "Hardware-Stabilitätscheck",
        "Diagnose-Historie",
        "Live-Systemmonitor",
        "Mehrsprachigkeit",
        "help.localization_status_title",
        "Diagnosepaket exportieren",
        "Supportpaket",
        "Verlauf",
        "Einsteiger-, Expertenmodus",
        "Erweiterte Wartung",
        "Geräte- & Treibercheck",
        "Windows-Fehleranalyse",
        "Muster statt Ereignisflut:",
        "Empfehlungen",
        "HTML",
        "CSV",
        APP_VERSION,
    ]
    missing_help = [token for token in help_tokens if token not in help_source]
    items.append(SelfTestItem(
        "Hilfe",
        "Handbuchabdeckung",
        "OK" if not missing_help else "Unvollständig",
        "ok" if not missing_help else "warning",
        "Handbuch deckt Leistungscheck, Stabilitätscheck, Geräte-/Treibercheck, Windows-Fehleranalyse, Historie, Live-Monitor, Mehrsprachigkeit, Modi und Erweiterte Wartung ab." if not missing_help else "Fehlend: " + ", ".join(missing_help),
    ))


def _add_localization_selftests(items: list[SelfTestItem]) -> None:
    reports = translation_reports()
    missing_files = [r.language for r in reports if not r.exists]
    missing_keys = [f"{r.language}: {r.missing_from_german}" for r in reports if r.missing_from_german]
    extra_keys = [f"{r.language}: {r.extra_keys}" for r in reports if r.extra_keys]
    empty_values = [f"{r.language}: {r.empty_values}" for r in reports if r.empty_values]
    placeholder_values = [f"{r.language}: {r.placeholder_values}" for r in reports if r.placeholder_values]
    identical_counts = [f"{r.language}: {r.identical_to_german}" for r in reports if r.identical_to_german]
    total_keys = sum(r.keys for r in reports)
    if missing_files:
        items.append(SelfTestItem("Lokalisierung", "Sprachkataloge", "Fehlen", "error", "Fehlende Kataloge: " + ", ".join(missing_files)))
    elif missing_keys:
        items.append(SelfTestItem("Lokalisierung", "Sprachkataloge", "Unvollständig", "warning", "Fehlende Schlüssel gegenüber de.json: " + "; ".join(missing_keys)))
    else:
        items.append(SelfTestItem(
            "Lokalisierung",
            "Sprachkataloge",
            "OK",
            "ok",
            f"{len(reports)} Sprachen ({', '.join(SUPPORTED_LANGUAGES.keys())}), {total_keys} Schlüssel insgesamt. Deutsch bleibt Fallback.",
        ))

    quality_problem = bool(empty_values or placeholder_values)
    quality_detail_parts = []
    if empty_values:
        quality_detail_parts.append("Leere Werte: " + "; ".join(empty_values))
    if placeholder_values:
        quality_detail_parts.append("Platzhalter/Schlüsselwerte: " + "; ".join(placeholder_values))
    if extra_keys:
        quality_detail_parts.append("Zusatzschlüssel: " + "; ".join(extra_keys))
    if identical_counts:
        quality_detail_parts.append("Identische Fach-/Produktbegriffe gegenüber Deutsch: " + "; ".join(identical_counts))
    items.append(SelfTestItem(
        "Lokalisierung",
        "Katalogqualität",
        "Prüfen" if quality_problem else "OK",
        "warning" if quality_problem else "ok",
        " · ".join(quality_detail_parts) if quality_detail_parts else "Keine leeren Werte, keine offensichtlichen Platzhalter, keine zusätzlichen Schlüssel.",
    ))

    items.append(SelfTestItem(
        "Lokalisierung",
        "Katalogordner",
        "OK" if LOCALES_DIR.exists() else "Fehlt",
        "ok" if LOCALES_DIR.exists() else "error",
        str(LOCALES_DIR),
    ))

    dialog_findings = _localization_dialog_audit_findings(_main_window_source_text())
    items.append(SelfTestItem(
        "Lokalisierung",
        "Dialog-_tr-Audit",
        "OK" if not dialog_findings else "Prüfen",
        "ok" if not dialog_findings else "warning",
        "Alle Dialogklassen mit self._tr(...) besitzen eine eigene Methode oder LocalizedDialogMixin." if not dialog_findings else "Riskante Dialogpfade: " + "; ".join(dialog_findings[:12]),
    ))

    try:
        audit = _german_reststring_audit_data()
        items.append(SelfTestItem(
            "Lokalisierung",
            "Deutsch-Reststring-Audit",
            "Inventar",
            "info",
            "Deutsch-Reststring-Audit: candidates={candidates}; fallbacks={fallbacks}; sources={sources}".format(
                candidates=audit.get("candidate_count", "?"),
                fallbacks=audit.get("localized_fallback_count", "?"),
                sources=audit.get("source_catalog_help_count", "?"),
            ),
        ))
    except Exception as exc:
        items.append(SelfTestItem(
            "Lokalisierung",
            "Deutsch-Reststring-Audit",
            "Prüfen",
            "warning",
            f"Deutsch-Reststring-Audit konnte nicht ausgeführt werden: {type(exc).__name__}: {exc}",
        ))

def run_app_selftest() -> list[SelfTestItem]:
    items: list[SelfTestItem] = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    items.append(SelfTestItem("App", "Version", APP_VERSION, "ok", f"{APP_NAME} · Selbsttest: {now}"))
    items.append(SelfTestItem("App", "Python/Runtime", platform.python_version(), "ok", sys.executable))
    items.append(SelfTestItem("System", "Windows", "Ja" if is_windows() else "Nein", "ok" if is_windows() else "warning", _windows_build_selftest_detail()))
    items.append(SelfTestItem("System", "Administratorrechte", "Ja" if is_admin() else "Nein", "ok" if is_admin() else "info", "Viele Reparaturbefehle benötigen erhöhte Rechte; der Selbsttest selbst ist auch ohne Adminrechte aussagekräftig." if not is_admin() else "App läuft erhöht."))

    for label, path in [
        ("App-Datenordner", DATA_DIR),
        ("Logordner", LOG_DIR),
        ("Berichteordner", REPORT_DIR),
        ("Verlauf-Datenbankordner", HISTORY_DB.parent),
    ]:
        ok, detail = _check_writable_dir(path)
        items.append(SelfTestItem("Schreibzugriff", label, "Beschreibbar" if ok else "Blockiert", "ok" if ok else "error", detail))

    # TEMP ist wichtig für Supportpakete, PyInstaller-Laufzeit und Logfalle.
    ok, detail = _check_writable_dir(Path(tempfile.gettempdir()) / "Sioni" / "Windows Toolkit Pro" / "selftest")
    items.append(SelfTestItem("Schreibzugriff", "TEMP-Fallback", "Beschreibbar" if ok else "Blockiert", "ok" if ok else "warning", detail))

    cmd_path = _which("cmd.exe" if is_windows() else "sh")
    items.append(SelfTestItem("Werkzeuge", "CMD/Shell", "Gefunden" if cmd_path else "Nicht gefunden", "ok" if cmd_path else "error", cmd_path or "System-Shell wurde nicht gefunden."))

    ps = _powershell_command()
    if ps:
        ok, detail = _run_probe([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "$PSVersionTable.PSVersion.ToString()"], timeout=5.0)
        items.append(SelfTestItem("Werkzeuge", "PowerShell", "OK" if ok else "Problem", "ok" if ok else "warning", detail if detail else ps))
    else:
        items.append(SelfTestItem("Werkzeuge", "PowerShell", "Nicht gefunden", "error", "PowerShell/pwsh wurde nicht im PATH gefunden."))

    for exe, label, required in [
        ("dism.exe", "DISM", True),
        ("sfc.exe", "SFC", True),
        ("winget.exe", "winget", False),
        ("wt.exe", "Windows Terminal", False),
    ]:
        path = _which(exe)
        if path:
            items.append(SelfTestItem("Werkzeuge", label, "Gefunden", "ok", path))
        else:
            items.append(SelfTestItem("Werkzeuge", label, "Nicht gefunden", "info" if not required else "error", f"{exe} wurde nicht im PATH gefunden. {'Optionales Komfortwerkzeug.' if not required else ''}".strip()))

    # Schnelle Befehlsprobe ohne Reparaturwirkung.
    if is_windows():
        ok, detail = _run_probe(["cmd.exe", "/c", "ver"], timeout=4.0)
        items.append(SelfTestItem("Werkzeuge", "CMD-Test", "OK" if ok else "Problem", "ok" if ok else "warning", detail))
        if ps:
            ok, detail = _run_probe([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "Get-CimInstance Win32_OperatingSystem | Select-Object -ExpandProperty BuildNumber"], timeout=6.0)
            items.append(SelfTestItem("System", "CIM/WMI-Abfrage", "OK" if ok else "Problem", "ok" if ok else "warning", detail))

    _add_runtime_selftests(items)
    _add_catalog_selftests(items)
    _add_release_selftests(items)
    _add_localization_selftests(items)

    # Ransomware-Schutz-Hinweis: keine Umgehung, nur Pfadprüfung.
    data_text = str(DATA_DIR)
    lower = data_text.lower()
    protected_hint = any(token in lower for token in ["\\documents", "\\dokumente", "\\desktop", "\\downloads"])
    items.append(SelfTestItem(
        "Sicherheit",
        "Datenpfad",
        "Geeignet" if not protected_hint else "Prüfen",
        "ok" if not protected_hint else "warning",
        f"Aktueller Datenpfad: {DATA_DIR}. {'Liegt nicht in typischen überwachten Benutzerordnern.' if not protected_hint else 'Liegt möglicherweise in einem überwachten Benutzerordner.'}",
    ))

    err = sum(1 for i in items if i.severity == "error")
    warn = sum(1 for i in items if i.severity == "warning")
    checked = len(items)
    overall = "OK" if err == 0 and warn == 0 else ("Warnungen" if err == 0 else "Fehler")
    items.insert(0, SelfTestItem("Zusammenfassung", "Gesamtstatus", overall, "ok" if overall == "OK" else ("warning" if overall == "Warnungen" else "error"), f"{err} Fehler · {warn} Warnungen · {checked} fachliche Prüfungen"))
    return items


def selftest_report_text(items: list[SelfTestItem], translator: Any = None) -> str:
    title = _t(translator, "selftest.report.title", "App-Selbsttest")
    lines = [
        f"{APP_NAME} {APP_VERSION} – {title}",
        "=" * 72,
        "",
    ]
    for item in items:
        area = localize_selftest_text(item.area, translator)
        name = localize_selftest_text(item.name, translator)
        status = localize_selftest_text(item.status, translator)
        detail = localize_selftest_text(item.detail, translator)
        lines.append(f"[{item.severity.upper()}] {area} / {name}: {status}")
        if detail:
            lines.append(f"    {detail}")
    return "\n".join(lines)
