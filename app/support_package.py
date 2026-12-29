from __future__ import annotations

from .recovery_log import note as _note_fallback
from datetime import datetime
from pathlib import Path
import json
import os
import platform
import zipfile

from .admin_tools import is_admin, is_windows
from .app_info import APP_NAME, APP_VERSION, DATA_DIR, LOG_DIR, REPORT_DIR, HISTORY_DB
from .app_selftest import run_app_selftest, selftest_report_text
from .atomic_io import atomic_zip_output
from .localization import Translator, DEFAULT_LANGUAGE, normalize_language
from .report_paths import allocate_report_path
from .release_resources import release_document_root
from .support_privacy import SupportSnapshot, PrivacyOptions, render_support_preview, write_support_preview


PACKAGE_ROOT = release_document_root()


def _release_doc_suffix() -> str:
    short = APP_VERSION.replace(" Pro", "").strip()
    return "v" + short.replace(".", "_").replace(" ", "_")

def _ordered_with_current(files, current):
    ordered = []
    if current and current.exists():
        ordered.append(current)
    for path in files:
        if path not in ordered:
            ordered.append(path)
    return ordered


def _redaction_pairs() -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    env_map = [
        ("USERPROFILE", "%USERPROFILE%"),
        ("LOCALAPPDATA", "%LOCALAPPDATA%"),
        ("APPDATA", "%APPDATA%"),
        ("TEMP", "%TEMP%"),
        ("TMP", "%TEMP%"),
    ]
    for key, token in env_map:
        value = os.environ.get(key)
        if value:
            pairs.append((value, token))
            pairs.append((value.replace("\\", "/"), token.replace("\\", "/")))

    home = str(Path.home())
    if home:
        pairs.append((home, "%USERPROFILE%"))
        pairs.append((home.replace("\\", "/"), "%USERPROFILE%"))

    username = os.environ.get("USERNAME") or os.environ.get("USER")
    if username:
        pairs.append((username, "%USERNAME%"))

    computer = os.environ.get("COMPUTERNAME") or platform.node()
    if computer:
        pairs.append((computer, "%COMPUTERNAME%"))

    # Längere Werte zuerst ersetzen, damit Unterpfade nicht übrig bleiben.
    pairs.sort(key=lambda p: len(p[0]), reverse=True)
    return pairs


def redact_text(text: str) -> str:
    out = text or ""
    for value, token in _redaction_pairs():
        if value:
            out = out.replace(value, token)
    # Häufige Pfadformen mit Benutzername zusätzlich defensiv abdecken.
    out = out.replace("\\Users\\%USERNAME%\\", "\\Users\\%USERNAME%\\")
    return out


def _safe_read_text(path: Path, max_chars: int = 20000, translator=None) -> str:
    try:
        if path.is_symlink():
            return "[SYMLINK EXCLUDED]"
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - max_chars * 4))
            text = handle.read(max_chars * 4).decode("utf-8", errors="replace")
        if len(text) > max_chars:
            return text[-max_chars:]
        return text
    except Exception as exc:
        return _t(translator, "support_package.read_error", "Konnte Datei nicht lesen: {error}", error=f"{type(exc).__name__}: {exc}")


def _tail_text(path: Path, max_lines: int = 180, translator=None) -> str:
    try:
        if path.is_symlink():
            return "[SYMLINK EXCLUDED]"
        with path.open("rb") as handle:
            handle.seek(max(0, path.stat().st_size - 262144))
            text = handle.read(262144).decode("utf-8", errors="replace")
        lines = text.splitlines()
        return "\n".join(lines[-max_lines:])
    except Exception as exc:
        return _t(translator, "support_package.log_read_error", "Konnte Log nicht lesen: {error}", error=f"{type(exc).__name__}: {exc}")


def _write_text(zf: zipfile.ZipFile, name: str, text: str) -> None:
    zf.writestr(name, redact_text(text))


def _t(translator, key: str, default: str = "", **values: object) -> str:
    try:
        if translator is not None:
            return translator.text(key, default, **values)
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def _support_readme(translator) -> str:
    return "\n\n".join([
        _t(translator, "support.preview.readme_title", "Sioni Windows Toolkit Pro – Supportpaket"),
        _t(translator, "support.preview.readme_notice", "Dateiauswahl und Datenschutzoptionen stehen in SUPPORT_MANIFEST.json. Musterbasierte Schwärzung garantiert keine Anonymität. Vor dem Teilen prüfen; kein automatischer Upload."),
        _t(translator, "support_package.readme_intro", "Dieses Paket ist für Supportfälle gedacht, z. B. im Forum."),
    ])


def collect_support_snapshot(session_output: str = "", language: str = DEFAULT_LANGUAGE) -> SupportSnapshot:
    created_at = datetime.now()
    entries: list[tuple[str, str]] = []
    def add(name: str, text: str) -> None:
        entries.append((name, text))

    translator = Translator(normalize_language(language))
    selftest_items = run_app_selftest()
    selftest_text = selftest_report_text(selftest_items, translator=translator)

    app_info = {
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "created_at": created_at.isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "is_windows": is_windows(),
        "is_admin": is_admin(),
        "data_dir": str(DATA_DIR),
        "log_dir": str(LOG_DIR),
        "report_dir": str(REPORT_DIR),
        "history_db": str(HISTORY_DB),
    }

    readme = _support_readme(translator)

    add("README_SUPPORTPAKET.txt", readme)
    add("app_info.json", json.dumps(app_info, ensure_ascii=False, indent=2))
    from .build_identity import update_support_snapshot
    add("app_update_diagnostics.json", json.dumps(update_support_snapshot(), ensure_ascii=False, indent=2))
    add("app_selftest.txt", selftest_text)

    for filename in [
        "BUILD_INFO.txt",
        "README.txt",
        "KNOWN_ISSUES.txt",
    ]:
        path = PACKAGE_ROOT / filename
        if path.exists():
            add(f"docs/{filename}", _safe_read_text(path, translator=translator))

    release_notes_dir = PACKAGE_ROOT / "release_notes"
    if release_notes_dir.exists():
        suffix = _release_doc_suffix()
        current_release = release_notes_dir / f"RELEASE_NOTES_{suffix}.txt"
        recent_release_files = sorted(release_notes_dir.glob("RELEASE_NOTES*.txt"))[-10:]
        for release_file in _ordered_with_current(recent_release_files, current_release):
            add(f"release_notes/{release_file.name}", _safe_read_text(release_file, max_chars=16000, translator=translator))

    release_checklist = PACKAGE_ROOT / "release_checklists"
    if release_checklist.exists():
        suffix = _release_doc_suffix()
        current_checklist = release_checklist / f"RELEASE_CHECKLIST_{suffix}.txt"
        recent_checklists = sorted(release_checklist.glob("*.txt"))[-5:]
        for checklist_file in _ordered_with_current(recent_checklists, current_checklist):
            add(f"release_checklists/{checklist_file.name}", _safe_read_text(checklist_file, max_chars=16000, translator=translator))

    readme_current_dir = PACKAGE_ROOT / "readme_aktuell"
    if readme_current_dir.exists():
        suffix = _release_doc_suffix()
        current_readme = readme_current_dir / f"README_AKTUELL_{suffix}.txt"
        recent_readmes = sorted(readme_current_dir.glob("README_AKTUELL*.txt"))[-6:]
        for readme_file in _ordered_with_current(recent_readmes, current_readme):
            add(f"readme_aktuell/{readme_file.name}", _safe_read_text(readme_file, max_chars=16000, translator=translator))

    notes_dir = PACKAGE_ROOT / "notes"
    if notes_dir.exists():
        for note in sorted(notes_dir.glob("*.txt"))[-12:]:
            add(f"notes/{note.name}", _safe_read_text(note, max_chars=12000, translator=translator))

    if LOG_DIR.exists():
        for log_number, log_file in enumerate(sorted((p for p in LOG_DIR.iterdir() if p.suffix.lower() in (".log", ".txt") and p.is_file() and not p.is_symlink()), key=lambda p: p.stat().st_mtime)[-5:], 1):
            add(f"logs_tail/log_{log_number:02d}_tail.txt", _tail_text(log_file, translator=translator))

    if LOG_DIR.exists():
        journals = sorted((p for p in LOG_DIR.glob("service-recovery-*.json")
                           if p.is_file() and not p.is_symlink()), key=lambda p: p.stat().st_mtime)[-5:]
        for number, journal in enumerate(journals, 1):
            add(f"service_recovery/journal_{number:02d}.json", _safe_read_text(journal, max_chars=100000, translator=translator))

    if session_output:
        trimmed = session_output[-30000:]
        add("current_output_panel_tail.txt", trimmed)

    return SupportSnapshot(tuple(entries))


def create_forum_support_package(session_output: str = "", language: str = DEFAULT_LANGUAGE) -> Path:
    """Compatibility API; the UI uses collect/preview/approve/write instead."""
    snapshot = collect_support_snapshot(session_output, language)
    return write_support_preview(render_support_preview(snapshot, PrivacyOptions()), REPORT_DIR / "supportpakete")
