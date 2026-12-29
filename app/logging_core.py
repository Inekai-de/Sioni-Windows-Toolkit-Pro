from __future__ import annotations

import contextlib
import json
import traceback
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from threading import RLock
from typing import Final

_REDACTED: Final[str] = "<redacted>"
_MAX_DEPTH: Final[int] = 5
_MAX_ITEMS: Final[int] = 64
_MAX_TEXT: Final[int] = 2000
_SENSITIVE_KEY_MARKERS: Final[tuple[str, ...]] = (
    "password",
    "passwort",
    "passwd",
    "secret",
    "token",
    "authorization",
    "api_key",
    "apikey",
    "license_key",
    "lizenzschluessel",
    "private_key",
    "credential",
    "cookie",
)


def _normalize_key(value: object) -> str:
    return "".join(ch for ch in str(value).casefold() if ch.isalnum() or ch == "_")


def is_sensitive_key(value: object) -> bool:
    normalized = _normalize_key(value)
    return any(marker in normalized for marker in _SENSITIVE_KEY_MARKERS)


def _truncate_text(value: str, *, limit: int = _MAX_TEXT) -> str:
    if len(value) <= limit:
        return value
    omitted = len(value) - limit
    return f"{value[:limit]}… <{omitted} Zeichen gekürzt>"


def sanitize_log_value(
    value: object,
    *,
    key: object | None = None,
    _depth: int = 0,
    _seen: set[int] | None = None,
) -> object:
    """Return a JSON-safe, bounded and redacted representation for log context."""

    if key is not None and is_sensitive_key(key):
        return _REDACTED
    if _depth > _MAX_DEPTH:
        return "<max-depth>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _truncate_text(value)
    if isinstance(value, Path):
        return _truncate_text(str(value))
    if isinstance(value, bytes):
        return f"<bytes:{len(value)}>"
    if isinstance(value, BaseException):
        return {
            "type": type(value).__name__,
            "message": _truncate_text(str(value)),
        }

    seen = _seen if _seen is not None else set()
    object_id = id(value)
    if object_id in seen:
        return "<cycle>"

    if isinstance(value, Mapping):
        seen.add(object_id)
        result: dict[str, object] = {}
        try:
            for index, (item_key, item_value) in enumerate(value.items()):
                if index >= _MAX_ITEMS:
                    result["<truncated>"] = f"{len(value) - _MAX_ITEMS} weitere Einträge"
                    break
                text_key = _truncate_text(str(item_key), limit=160)
                result[text_key] = sanitize_log_value(
                    item_value,
                    key=text_key,
                    _depth=_depth + 1,
                    _seen=seen,
                )
        finally:
            seen.discard(object_id)
        return result

    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        seen.add(object_id)
        result_list: list[object] = []
        try:
            for index, item in enumerate(value):
                if index >= _MAX_ITEMS:
                    result_list.append(f"<{len(value) - _MAX_ITEMS} weitere Einträge>")
                    break
                result_list.append(
                    sanitize_log_value(
                        item,
                        _depth=_depth + 1,
                        _seen=seen,
                    )
                )
        finally:
            seen.discard(object_id)
        return result_list

    try:
        return _truncate_text(repr(value))
    except Exception:
        return f"<{type(value).__name__}>"


def compact_log_context(context: Mapping[str, object] | None) -> str:
    if not context:
        return ""
    sanitized = sanitize_log_value(context)
    return json.dumps(sanitized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def format_exception_trace(exc: BaseException, *, max_chars: int = 12000) -> str:
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return f"<Traceback um {omitted} Zeichen gekürzt>\n{text[-max_chars:]}"


class RotatingTextLog:
    """Small thread-safe UTF-8 text log with bounded numbered backups."""

    def __init__(self, path: Path, *, max_bytes: int = 4 * 1024 * 1024, backups: int = 4) -> None:
        self.path = Path(path)
        self.max_bytes = max(512, int(max_bytes))
        self.backups = max(0, int(backups))
        self._lock = RLock()

    def backup_path(self, index: int) -> Path:
        return self.path.with_name(f"{self.path.stem}.{index}{self.path.suffix}")

    def _rotate_locked(self) -> None:
        if self.backups <= 0:
            with self.path.open("w", encoding="utf-8", newline="\n"):
                pass
            return
        oldest = self.backup_path(self.backups)
        if oldest.exists():
            oldest.unlink()
        for index in range(self.backups - 1, 0, -1):
            source = self.backup_path(index)
            if source.exists():
                source.replace(self.backup_path(index + 1))
        if self.path.exists():
            self.path.replace(self.backup_path(1))

    def append(self, line: str) -> bool:
        return self.append_lines((line,))

    def append_lines(self, lines: Iterable[str]) -> bool:
        """Write a received batch with one open per rotation, preserving order."""
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                current_size = self.path.stat().st_size if self.path.exists() else 0
                pending: list[str] = []
                pending_size = 0

                def flush() -> None:
                    nonlocal current_size, pending_size
                    if not pending:
                        return
                    with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                        handle.writelines(pending)
                    current_size += pending_size
                    pending.clear()
                    pending_size = 0

                for line in lines:
                    normalized = str(line).rstrip("\r\n") + "\n"
                    payload_size = len(normalized.encode("utf-8", errors="replace"))
                    if current_size + pending_size > 0 and current_size + pending_size + payload_size > self.max_bytes:
                        flush()
                        # Keep logging even when Windows temporarily locks a backup.
                        with contextlib.suppress(OSError):
                            self._rotate_locked()
                        current_size = self.path.stat().st_size if self.path.exists() else 0
                    pending.append(normalized)
                    pending_size += payload_size
                flush()
                return True
            except OSError:
                return False
