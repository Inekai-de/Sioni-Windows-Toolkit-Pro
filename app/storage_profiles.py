from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .runtime_paths import distribution_root, is_writable_directory

STORAGE_MODE_INSTALLED = "installed"
STORAGE_MODE_PORTABLE = "portable"
STORAGE_MODE_CUSTOM = "custom"
STORAGE_MODES = (STORAGE_MODE_INSTALLED, STORAGE_MODE_PORTABLE, STORAGE_MODE_CUSTOM)

PORTABLE_FLAG_NAME = "portable.flag"
PORTABLE_DATA_DIR_NAME = "Data"
ROUTING_CONFIG_NAME = "storage_location.json"
ROUTING_SCHEMA = 1

_REQUIRED_DIRS = ("logs", "reparaturberichte")
_SIONI_DATA_MARKERS = {
    "app_settings.json",
    "history.sqlite",
    "logs",
    "reparaturberichte",
    "diagnose_history",
    "diagnosepakete",
    "powercfg",
    "dxdiag_reports",
    "eventlog_backup",
    "eventlog_backup_clear",
    "windows_fehleranalyse",
    "geraete_treiberberichte",
    "stability_reports",
    ROUTING_CONFIG_NAME,
}


@dataclass(frozen=True)
class StorageSelection:
    mode: str
    data_dir: Path
    custom_path: Path | None = None
    fallback_reason: str = ""


@dataclass(frozen=True)
class StorageSwitchResult:
    changed: bool
    source: Path
    target: Path
    mode: str
    migrated: bool
    backup_path: Path | None = None


def portable_flag_path() -> Path:
    return distribution_root() / PORTABLE_FLAG_NAME


def portable_data_dir() -> Path:
    return distribution_root() / PORTABLE_DATA_DIR_NAME


def portable_mode_enabled() -> bool:
    try:
        return portable_flag_path().is_file()
    except (OSError, RuntimeError, ValueError):
        return False


def installed_data_candidates() -> tuple[Path, ...]:
    candidates: list[Path] = []
    local_appdata = os.environ.get("LOCALAPPDATA")
    appdata = os.environ.get("APPDATA")
    if local_appdata:
        candidates.append(Path(local_appdata).expanduser() / "Sioni" / "Windows Toolkit Pro")
    if appdata:
        candidate = Path(appdata).expanduser() / "Sioni" / "Windows Toolkit Pro"
        if candidate not in candidates:
            candidates.append(candidate)
    home_candidate = Path.home() / ".sioni" / "windows_toolkit_pro"
    if home_candidate not in candidates:
        candidates.append(home_candidate)
    temp_candidate = Path(tempfile.gettempdir()) / "Sioni" / "Windows Toolkit Pro"
    if temp_candidate not in candidates:
        candidates.append(temp_candidate)
    return tuple(candidates)


def installed_data_dir(*, require_writable: bool = True) -> Path:
    candidates = installed_data_candidates()
    if not require_writable:
        return candidates[0]
    for candidate in candidates:
        if is_writable_directory(candidate):
            return candidate
    return candidates[-1]


def routing_config_path() -> Path:
    # The routing pointer must live at a stable profile location; it cannot live
    # inside a custom data root because that root would then be impossible to find.
    return installed_data_dir(require_writable=False) / ROUTING_CONFIG_NAME


def _read_routing_config() -> dict[str, object]:
    path = routing_config_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return raw


def configured_custom_data_dir() -> Path | None:
    raw = _read_routing_config()
    if str(raw.get("mode", "")).strip().lower() != STORAGE_MODE_CUSTOM:
        return None
    text = str(raw.get("custom_path", "")).strip()
    if not text or "\x00" in text:
        return None
    try:
        return Path(text).expanduser()
    except (OSError, RuntimeError, ValueError):
        return None


def configured_storage_mode() -> str:
    if portable_mode_enabled():
        return STORAGE_MODE_PORTABLE
    if os.environ.get("SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR"):
        return STORAGE_MODE_CUSTOM
    return STORAGE_MODE_CUSTOM if configured_custom_data_dir() is not None else STORAGE_MODE_INSTALLED


def resolve_storage_selection() -> StorageSelection:
    # Explicit portable marker deliberately wins over profile and developer paths.
    if portable_mode_enabled():
        target = portable_data_dir()
        if is_writable_directory(target):
            return StorageSelection(STORAGE_MODE_PORTABLE, target)
        fallback = installed_data_dir()
        return StorageSelection(
            STORAGE_MODE_PORTABLE,
            fallback,
            fallback_reason=f"Portable-Datenordner nicht beschreibbar: {target}",
        )

    override = os.environ.get("SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR")
    if override:
        try:
            target = Path(override).expanduser()
            if is_writable_directory(target):
                return StorageSelection(STORAGE_MODE_CUSTOM, target, target)
        except (OSError, RuntimeError, ValueError):
            pass

    custom = configured_custom_data_dir()
    if custom is not None:
        if is_writable_directory(custom):
            return StorageSelection(STORAGE_MODE_CUSTOM, custom, custom)
        fallback = installed_data_dir()
        return StorageSelection(
            STORAGE_MODE_CUSTOM,
            fallback,
            custom,
            fallback_reason=f"Benutzerdefinierter Datenordner nicht verfügbar oder nicht beschreibbar: {custom}",
        )

    target = installed_data_dir()
    return StorageSelection(STORAGE_MODE_INSTALLED, target)


def data_dir_for_mode(mode: str, custom_path: Path | str | None = None) -> Path:
    normalized = str(mode).strip().lower()
    if normalized == STORAGE_MODE_INSTALLED:
        return installed_data_dir()
    if normalized == STORAGE_MODE_PORTABLE:
        return portable_data_dir()
    if normalized == STORAGE_MODE_CUSTOM:
        if custom_path is None or not str(custom_path).strip():
            raise ValueError("Für den benutzerdefinierten Modus ist ein Datenordner erforderlich.")
        target = Path(custom_path).expanduser()
        if "\x00" in str(target):
            raise ValueError("Der benutzerdefinierte Datenpfad ist ungültig.")
        return target
    raise ValueError(f"Unbekannter Speichermodus: {mode}")


def _atomic_write_json(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _write_routing_mode(mode: str, custom_path: Path | None = None) -> None:
    path = routing_config_path()
    if mode == STORAGE_MODE_CUSTOM:
        if custom_path is None:
            raise ValueError("Benutzerdefinierter Datenpfad fehlt.")
        _atomic_write_json(
            path,
            {
                "schema": ROUTING_SCHEMA,
                "mode": STORAGE_MODE_CUSTOM,
                "custom_path": str(custom_path.resolve()),
            },
        )
    else:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise OSError(f"Speicher-Routing konnte nicht zurückgesetzt werden: {path}") from exc


def _apply_mode_route(mode: str, custom_path: Path | None = None) -> None:
    flag = portable_flag_path()
    if mode == STORAGE_MODE_PORTABLE:
        _write_routing_mode(STORAGE_MODE_INSTALLED)
        try:
            flag.parent.mkdir(parents=True, exist_ok=True)
            flag.write_text("", encoding="utf-8")
        except OSError as exc:
            raise OSError(f"Portable-Marker konnte nicht angelegt werden: {flag}") from exc
        return

    if flag.exists():
        try:
            flag.unlink()
        except OSError as exc:
            raise OSError(f"Portable-Marker konnte nicht entfernt werden: {flag}") from exc
    _write_routing_mode(mode, custom_path)


def _paths_overlap(source: Path, target: Path) -> bool:
    try:
        source_resolved = source.resolve()
        target_resolved = target.resolve()
    except (OSError, RuntimeError, ValueError):
        source_resolved = source.absolute()
        target_resolved = target.absolute()
    if source_resolved == target_resolved:
        return False
    try:
        target_resolved.relative_to(source_resolved)
        return True
    except ValueError:
        pass
    try:
        source_resolved.relative_to(target_resolved)
        return True
    except ValueError:
        return False


def _looks_like_sioni_data_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    try:
        names = {item.name for item in path.iterdir()}
    except OSError:
        return False
    return bool(names & _SIONI_DATA_MARKERS)


def _validate_target(path: Path, *, source: Path) -> None:
    if _paths_overlap(source, path):
        raise ValueError("Quell- und Zielordner dürfen nicht ineinander liegen.")
    if path.exists() and not path.is_dir():
        raise ValueError(f"Das Ziel ist kein Ordner: {path}")
    if path.exists():
        try:
            nonempty = any(path.iterdir())
        except OSError as exc:
            raise OSError(f"Zielordner konnte nicht gelesen werden: {path}") from exc
        if nonempty and not _looks_like_sioni_data_dir(path):
            raise ValueError(
                "Der gewählte Zielordner enthält bereits fremde Dateien. "
                "Bitte einen leeren Ordner oder einen vorhandenen Sioni-Datenordner wählen."
            )
    probe = path if path.exists() else path.parent
    if not is_writable_directory(probe):
        raise OSError(f"Der Zielpfad ist nicht beschreibbar: {path}")


def _copy_source_to_stage(source: Path, stage: Path) -> None:
    if not source.exists():
        stage.mkdir(parents=True, exist_ok=True)
        return

    def ignore(_directory: str, names: list[str]) -> set[str]:
        return {ROUTING_CONFIG_NAME} if ROUTING_CONFIG_NAME in names else set()

    shutil.copytree(source, stage, copy_function=shutil.copy2, ignore=ignore)


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_migration_copy(source: Path, stage: Path) -> None:
    if not source.exists():
        return
    for source_file in source.rglob("*"):
        if not source_file.is_file() or source_file.name == ROUTING_CONFIG_NAME:
            continue
        relative = source_file.relative_to(source)
        copied = stage / relative
        if not copied.is_file():
            raise OSError(f"Migration unvollständig; Datei fehlt: {relative}")
        if source_file.stat().st_size != copied.stat().st_size or _file_digest(source_file) != _file_digest(copied):
            raise OSError(f"Migration konnte nicht verifiziert werden: {relative}")


def _initialize_fresh_data_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for relative in _REQUIRED_DIRS:
        (path / relative).mkdir(parents=True, exist_ok=True)
    settings = path / "app_settings.json"
    if not settings.exists():
        _atomic_write_json(settings, {})


def _replace_prefix(value: str, source: Path, target: Path) -> str:
    text = str(value or "")
    if not text:
        return text
    source_text = str(source)
    source_resolved = str(source.resolve()) if source.exists() else source_text
    target_text = str(target)
    lowered = text.casefold()
    for prefix in (source_text, source_resolved):
        if prefix and lowered.startswith(prefix.casefold()):
            return target_text + text[len(prefix):]
    return text


def _rewrite_history_paths(stage: Path, source: Path, target: Path) -> None:
    database = stage / "history.sqlite"
    if not database.is_file():
        return
    try:
        with sqlite3.connect(str(database)) as con:
            columns = {str(row[1]) for row in con.execute("PRAGMA table_info(command_history)").fetchall()}
            path_columns = [name for name in ("log_path", "report_txt_path", "report_html_path") if name in columns]
            if path_columns:
                rows = con.execute(
                    f"SELECT id, {', '.join(path_columns)} FROM command_history"
                ).fetchall()
                for row in rows:
                    entry_id = int(row[0])
                    old_values = list(row[1:])
                    new_values = [_replace_prefix(str(value or ""), source, target) for value in old_values]
                    if new_values != [str(value or "") for value in old_values]:
                        assignments = ", ".join(f"{column} = ?" for column in path_columns)
                        con.execute(
                            f"UPDATE command_history SET {assignments} WHERE id = ?",
                            (*new_values, entry_id),
                        )
            integrity = con.execute("PRAGMA integrity_check").fetchone()
            if not integrity or str(integrity[0]).lower() != "ok":
                raise sqlite3.DatabaseError(f"SQLite-Integritätsprüfung: {integrity}")
            con.commit()
    except sqlite3.DatabaseError as exc:
        raise OSError(f"Verlauf-Datenbank konnte für den neuen Pfad nicht angepasst werden: {database}") from exc


def _backup_name(target: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = target.with_name(f"{target.name}.sioni-backup-{stamp}")
    candidate = base
    counter = 1
    while candidate.exists():
        candidate = target.with_name(f"{base.name}-{counter}")
        counter += 1
    return candidate



def first_run_storage_choice_needed() -> bool:
    """Return True only when no storage profile/data has ever been established.

    Existing installed data, an explicit portable marker or a custom routing
    pointer all count as an already configured installation. This keeps upgrades
    from interrupting established users with the onboarding dialog.
    """
    if os.environ.get("SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR"):
        return False
    if portable_mode_enabled():
        return False
    if configured_custom_data_dir() is not None:
        return False
    installed = installed_data_dir(require_writable=False)
    return not _looks_like_sioni_data_dir(installed)


def initialize_storage_for_first_run(
    *,
    mode: str,
    custom_path: Path | str | None = None,
) -> StorageSelection:
    """Create/activate the selected storage root for a genuine first start.

    No migration is performed here because this path is used only when no
    existing Sioni data profile has been detected. Existing recognized Sioni
    data in a deliberately selected custom target is preserved and completed
    with any required base files/directories. Foreign non-empty folders are
    rejected rather than overwritten.
    """
    normalized_mode = str(mode).strip().lower()
    if normalized_mode not in STORAGE_MODES:
        raise ValueError(f"Unbekannter Speichermodus: {mode}")

    target = data_dir_for_mode(normalized_mode, custom_path)
    source = installed_data_dir(require_writable=False)
    _validate_target(target, source=source)
    _initialize_fresh_data_dir(target)
    _apply_mode_route(
        normalized_mode,
        target if normalized_mode == STORAGE_MODE_CUSTOM else None,
    )
    return StorageSelection(
        normalized_mode,
        target,
        target if normalized_mode == STORAGE_MODE_CUSTOM else None,
    )

def switch_storage(
    *,
    current_data_dir: Path,
    mode: str,
    custom_path: Path | str | None = None,
    migrate_existing: bool,
) -> StorageSwitchResult:
    normalized_mode = str(mode).strip().lower()
    if normalized_mode not in STORAGE_MODES:
        raise ValueError(f"Unbekannter Speichermodus: {mode}")

    source = Path(current_data_dir)
    target = data_dir_for_mode(normalized_mode, custom_path)
    try:
        source_cmp = source.resolve()
    except (OSError, RuntimeError, ValueError):
        source_cmp = source.absolute()
    try:
        target_cmp = target.resolve()
    except (OSError, RuntimeError, ValueError):
        target_cmp = target.absolute()

    if source_cmp == target_cmp:
        _apply_mode_route(normalized_mode, target if normalized_mode == STORAGE_MODE_CUSTOM else None)
        return StorageSwitchResult(False, source, target, normalized_mode, migrate_existing)

    _validate_target(target, source=source)
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = target.parent / f".{target.name}.sioni-stage-{uuid.uuid4().hex}"
    backup: Path | None = None
    try:
        if migrate_existing:
            _copy_source_to_stage(source, stage)
            _verify_migration_copy(source, stage)
        else:
            stage.mkdir(parents=True, exist_ok=False)
        _initialize_fresh_data_dir(stage)
        if migrate_existing:
            _rewrite_history_paths(stage, source, target)

        if target.exists():
            try:
                nonempty = any(target.iterdir())
            except OSError as exc:
                raise OSError(f"Zielordner konnte nicht gelesen werden: {target}") from exc
            if nonempty:
                backup = _backup_name(target)
                target.replace(backup)
            else:
                target.rmdir()
        stage.replace(target)

        try:
            _apply_mode_route(normalized_mode, target if normalized_mode == STORAGE_MODE_CUSTOM else None)
        except Exception:
            # Routing is the final commit. If it fails, restore the previous target.
            failed_target = target.parent / f".{target.name}.sioni-failed-{uuid.uuid4().hex}"
            if target.exists():
                target.replace(failed_target)
            if backup is not None and backup.exists():
                backup.replace(target)
            shutil.rmtree(failed_target, ignore_errors=True)
            raise

        return StorageSwitchResult(True, source, target, normalized_mode, migrate_existing, backup)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
