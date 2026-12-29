from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

GERMAN_MARKER_RE = re.compile(
    r"[ÄÖÜäöüß]|\b("
    r"Abbrechen|Adminrechte|Aktuell|Ausgabe|Ausführen|Befehl|Befehle|Bericht|Beschreibbar|"
    r"Daten|Diagnose|Einstellungen|Empfehlung|Ergebnis|Fehler|Gefunden|Hinweis|"
    r"Keine|Kein|Lesbar|Nicht|Ordner|Prüfen|Reparatur|Schließen|Speichern|Sprache|"
    r"Verlauf|Warnung|Warnungen|Werkzeug|Wiederherstellungspunkt|Zeitüberschreitung|"
    r"aktualisiert|beendet|benötigt|erstellt|fehlgeschlagen|gefunden|geöffnet|gespeichert|"
    r"konnte|lokalisiert|nicht|übersetzt|verwenden|wurde|wird|öffnen"
    r")\b",
    re.IGNORECASE,
)

LOCALIZATION_CALLS = {
    "_tr", "tr", "text", "_t",
    "localized_command_title", "localized_command_short", "localized_command_runtime",
    "localized_command_description", "localized_command_when_to_use",
    "localize_selftest_text", "_localize_analysis_text", "_localize_matched_value",
}

DETECTION_CALLS = {
    "_has", "_has_error_access_denied", "_has_reboot_pending_hint",
    "_has_network_source_problem", "search", "findall", "fullmatch", "match",
}

SOURCE_TEXT_FILES = {"command_catalog.py", "help_content.py"}
INFRASTRUCTURE_NAMES = {"APP_SUBTITLE", "CATEGORY_ICONS", "OS_LABELS", "_OS_LABEL_KEYS", "_COMPAT_STATUS_KEYS", "_COMPAT_NOTE_KEYS", "COMMAND_OS_COMPAT", "APP_RUNTIME_NOTE", "STATUS_FULL", "STATUS_PARTIAL", "STATUS_UNSUPPORTED", "STATUS_WINRE", "STATUS_UNKNOWN", "LABEL_KEYS", "_SELFTEST_TEXT_KEYS", "_SELFTEST_EXACT_DETAIL_KEYS", "_OUTPUT_ANALYSIS_TEXT_KEYS", "_OUTPUT_ANALYSIS_MATCHED_KEYS", "_CHECK_NAME_KEYS", "_STATUS_TEXT_KEYS", "_DETAIL_EXACT_KEYS", "_DETAIL_REPLACEMENTS", "_STABILITY_TEXT_KEYS", "_STABILITY_DYNAMIC_PATTERNS"}
INFRASTRUCTURE_FUNCTIONS = {"localize_selftest_text", "_translate_stability_text", "_history_stability_text", "_translate_progress_status", "_localized_check_name", "_localized_status_text", "_localized_recommendation", "_performance_summary_text", "_stability_summary_text", "_localize_analysis_text", "_localize_matched_value", "_assessment", "_score", "_normalize_scores", "_score_delta", "_stability_detail_html", "run_app_selftest", "_run_probe", "_windows_build_selftest_detail", "_localization_dialog_audit_findings", "_catalog_audit_findings", "_check_jsonl_readable", "_add_runtime_selftests", "_add_catalog_selftests", "translation_reports", "advise_next_step", "parse", "_dirty_bit_status", "_bitlocker_status", "_service_start_type", "_service_state", "create_restore_point", "_level_label", "_dashboard_group_id_for_item", "_full", "compatibility_for", "_add_release_selftests", "_add_localization_selftests", "_assistant_status_label", "_command_status_for_assistant", "_status_colors", "_refresh_steps", "run_preflight", "report_to_html", "_pending_reboot", "_dirty_bit_c", "_update_policy_status", "_power_requests_status", "_bitlocker_status", "_system_protection_status", "_battery_status", "_update_services_status", "detect_windows_profile", "compatibility_warning_text", "compatibility_summary_for_current_os", "compatibility_table_rows", "localized_os_label", "localized_compat_status", "localized_compat_note", "localized_runtime_note", "_localize_report_item", "_localize_recommendation", "_localize_detail_text"}
INFRASTRUCTURE_CALLS = {"OutputAnalysis"}
TECHNICAL_PREFIXES = (
    "selftest.", "command.", "category.", "help.", "settings.", "status.", "common.",
    "preflight.", "live.", "report.", "history.", "assistant.", "details.", "dialog.",
)

@dataclass(frozen=True)
class GermanStringFinding:
    category: str
    file: str
    line: int
    context: str
    text: str


def _is_docstring(node: ast.Constant, parents: dict[ast.AST, ast.AST]) -> bool:
    parent = parents.get(node)
    if not isinstance(parent, ast.Expr) or getattr(parent, "value", None) is not node:
        return False
    owner = parents.get(parent)
    return isinstance(owner, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and bool(owner.body) and owner.body[0] is parent


def _enclosing_call_name(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    current = node
    while current in parents:
        current = parents[current]
        if isinstance(current, ast.Call):
            func = current.func
            if isinstance(func, ast.Name):
                return func.id
            if isinstance(func, ast.Attribute):
                return func.attr
    return ""




def _enclosing_function_name(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    current = node
    while current in parents:
        current = parents[current]
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return current.name
    return ""

def _assigned_infrastructure_name(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    current = node
    while current in parents:
        current = parents[current]
        if isinstance(current, ast.Assign):
            for target in current.targets:
                if isinstance(target, ast.Name) and target.id in INFRASTRUCTURE_NAMES:
                    return True
        if isinstance(current, ast.AnnAssign):
            target = current.target
            if isinstance(target, ast.Name) and target.id in INFRASTRUCTURE_NAMES:
                return True
    return False


def _looks_technical(text: str) -> bool:
    stripped = text.strip()
    if stripped.startswith(TECHNICAL_PREFIXES):
        return True
    if re.fullmatch(r"[A-Za-z0-9_.:/\\{}$%\-\s]+", stripped) and not GERMAN_MARKER_RE.search(stripped):
        return True
    if stripped.startswith(("^", "(?", ".*")) or "\\d" in stripped or "\\." in stripped:
        return True
    return False


def _shorten(text: str, limit: int = 180) -> str:
    one_line = " ".join(str(text).split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1] + "…"


def scan_python_file(path: Path, root: Path) -> list[GermanStringFinding]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except Exception as exc:
        return [GermanStringFinding("scan_error", str(path.relative_to(root)), 0, "parse", f"{type(exc).__name__}: {exc}")]

    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node

    findings: list[GermanStringFinding] = []
    rel = str(path.relative_to(root)).replace("\\", "/")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        text = node.value.strip()
        if len(text) < 3 or _is_docstring(node, parents) or _looks_technical(text):
            continue
        if not GERMAN_MARKER_RE.search(text):
            continue

        call_name = _enclosing_call_name(node, parents)
        func_name = _enclosing_function_name(node, parents)
        if path.name in SOURCE_TEXT_FILES:
            category = "source_catalog_help"
        elif call_name in LOCALIZATION_CALLS:
            category = "localized_fallback"
        elif _assigned_infrastructure_name(node, parents) or func_name in INFRASTRUCTURE_FUNCTIONS or call_name in INFRASTRUCTURE_FUNCTIONS or call_name in {"SelfTestItem", "startswith"} or call_name in DETECTION_CALLS or call_name in INFRASTRUCTURE_CALLS:
            category = "localization_infrastructure"
        else:
            category = "hardcoded_candidate"
        findings.append(GermanStringFinding(category, rel, int(getattr(node, "lineno", 0) or 0), call_name or "literal", _shorten(text)))
    return findings


def german_reststring_audit(app_dir: Path | None = None) -> dict[str, object]:
    base = app_dir or Path(__file__).resolve().parent
    root = base.parent
    findings: list[GermanStringFinding] = []
    for path in sorted(base.glob("*.py")):
        if path.name == "localization_audit.py":
            continue
        findings.extend(scan_python_file(path, root))

    counts: dict[str, int] = {}
    for finding in findings:
        counts[finding.category] = counts.get(finding.category, 0) + 1

    candidates = [f for f in findings if f.category == "hardcoded_candidate"]
    by_file: dict[str, int] = {}
    for finding in candidates:
        by_file[finding.file] = by_file.get(finding.file, 0) + 1

    return {
        "counts": counts,
        "candidate_count": len(candidates),
        "localized_fallback_count": counts.get("localized_fallback", 0),
        "source_catalog_help_count": counts.get("source_catalog_help", 0),
        "localization_infrastructure_count": counts.get("localization_infrastructure", 0),
        "candidate_files": dict(sorted(by_file.items(), key=lambda item: (-item[1], item[0]))),
        "top_candidates": candidates[:80],
        "total_findings": len(findings),
    }


def audit_report_text(app_dir: Path | None = None) -> str:
    audit = german_reststring_audit(app_dir)
    counts = audit["counts"]
    lines = [
        "Sioni Windows Toolkit Pro - Deutsch-Reststring-Audit",
        "=" * 72,
        "",
        "Zweck:",
        "Dieses Audit sucht deutsche Textliterale in Python-Dateien und trennt sie grob nach Risiko.",
        "Es ersetzt keinen GUI-Test, hilft aber beim gezielten Abarbeiten sichtbarer Resttexte.",
        "",
        "Kategorien:",
        "- hardcoded_candidate: potenziell sichtbarer Text ohne direkten Übersetzungsaufruf",
        "- localized_fallback: deutscher Fallback in _tr/_t/Translator.text, grundsätzlich erwartbar",
        "- source_catalog_help: deutsche Quelltexte in Katalog/Hilfe; häufig bewusst als Fallback/Quelle vorhanden",
        "- localization_infrastructure: Mapping-/Audit-Infrastruktur, normalerweise nicht direkt nutzerkritisch",
        "",
        "Zusammenfassung:",
        f"- Kandidaten ohne direkten Übersetzungsaufruf: {audit['candidate_count']}",
        f"- Lokalisierte deutsche Fallbacks: {audit['localized_fallback_count']}",
        f"- Katalog-/Hilfetextquellen: {audit['source_catalog_help_count']}",
        f"- Lokalisierungsinfrastruktur: {audit['localization_infrastructure_count']}",
        f"- Gesamtfundstellen: {audit['total_findings']}",
        "",
        "Kandidaten nach Datei:",
    ]
    candidate_files = audit["candidate_files"]
    if candidate_files:
        for file, count in candidate_files.items():
            lines.append(f"- {file}: {count}")
    else:
        lines.append("- keine Kandidaten")
    lines.extend(["", "Erste Kandidatenliste:"])
    top_candidates = audit["top_candidates"]
    if top_candidates:
        for finding in top_candidates:
            lines.append(f"- {finding.file}:{finding.line} [{finding.context}] {finding.text}")
    else:
        lines.append("- keine Kandidaten")
    lines.extend([
        "",
        "Hinweis:",
        "Viele Kandidaten können bewusst technische Fallbacks, Mappingtexte oder Diagnoseformulierungen sein.",
        "Die nächsten Übersetzungsrunden sollten zuerst Kandidaten in MainWindow-/Dialog-/Berichtspfaden prüfen.",
    ])
    return "\n".join(lines)


if __name__ == "__main__":
    print(audit_report_text())
