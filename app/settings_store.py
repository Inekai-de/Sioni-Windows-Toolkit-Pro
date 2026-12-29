from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .atomic_io import atomic_write_bytes, atomic_write_json


class SettingsFormatError(ValueError):
    """Raised when a settings file is valid JSON but not a JSON object."""


@dataclass(frozen=True)
class JsonObjectLoadResult:
    data: dict[str, Any]
    recovered: bool = False
    backup_path: Path | None = None
    error: str | None = None


_LOCK = threading.RLock()
_BACKUP_CACHE: dict[tuple[str, str], Path] = {}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SettingsFormatError(f"Doppelter JSON-Schlüssel: {key}")
        result[key] = value
    return result


def _backup_name(path: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    suffix = path.suffix or ".json"
    return path.with_name(f"{path.stem}.corrupt-{stamp}{suffix}")


def _backup_corrupt_payload(path: Path, payload: bytes) -> Path | None:
    digest = hashlib.sha256(payload).hexdigest()
    key = (str(path.resolve()), digest)
    with _LOCK:
        cached = _BACKUP_CACHE.get(key)
        if cached is not None and cached.exists():
            return cached
        backup_path = _backup_name(path)
        try:
            atomic_write_bytes(backup_path, payload)
        except OSError:
            return None
        _BACKUP_CACHE[key] = backup_path
        return backup_path


def load_json_object(path: Path, *, backup_corrupt: bool = True) -> JsonObjectLoadResult:
    """Load a UTF-8 JSON object without letting malformed settings break startup.

    Invalid JSON, duplicate keys and non-object roots are treated as a recoverable
    configuration problem. The original bytes are preserved in a timestamped
    ``*.corrupt-*.json`` backup before callers continue with safe defaults.
    """

    target = Path(path)
    if not target.exists():
        return JsonObjectLoadResult({})

    try:
        payload = target.read_bytes()
    except OSError as exc:
        return JsonObjectLoadResult({}, error=f"{type(exc).__name__}: {exc}")

    try:
        text = payload.decode("utf-8-sig")
        loaded = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
        if not isinstance(loaded, dict):
            raise SettingsFormatError("Die JSON-Wurzel muss ein Objekt sein.")
        return JsonObjectLoadResult(dict(loaded))
    except (UnicodeDecodeError, json.JSONDecodeError, SettingsFormatError) as exc:
        backup_path = _backup_corrupt_payload(target, payload) if backup_corrupt else None
        return JsonObjectLoadResult(
            {},
            recovered=True,
            backup_path=backup_path,
            error=f"{type(exc).__name__}: {exc}",
        )


def read_json_object(path: Path, *, backup_corrupt: bool = True) -> dict[str, Any]:
    return load_json_object(path, backup_corrupt=backup_corrupt).data


def write_json_object(path: Path, data: Mapping[str, Any]) -> None:
    atomic_write_json(Path(path), dict(data))


def update_json_object(
    path: Path,
    updates: Mapping[str, Any],
    *,
    remove_keys: Iterable[str] = (),
) -> dict[str, Any]:
    """Merge settings atomically while preserving unknown/future keys."""

    target = Path(path)
    with _LOCK:
        result = load_json_object(target)
        if result.error and (not result.recovered or result.backup_path is None):
            raise OSError(f"Cannot safely update settings: {target}: {result.error}")
        data = result.data
        data.update(dict(updates))
        for key in remove_keys:
            data.pop(str(key), None)
        write_json_object(target, data)
        return dict(data)


def coerce_bool(value: object, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "ja", "on", "enabled", "aktiv"}:
            return True
        if normalized in {"0", "false", "no", "nein", "off", "disabled", "inaktiv"}:
            return False
    return bool(default)
