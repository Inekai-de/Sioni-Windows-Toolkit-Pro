from __future__ import annotations

import os
import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from threading import RLock

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WHITESPACE = re.compile(r"\s+")
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}
_RESERVATION_LOCK = RLock()
_RESERVED_PATHS: set[str] = set()


class ReportPathError(ValueError):
    """Raised when a safe report path cannot be allocated."""


def sanitize_filename_component(
    value: object,
    *,
    fallback: str = "report",
    max_length: int = 96,
) -> str:
    """Return a Windows-safe filename component without path separators."""

    limit = max(8, int(max_length))
    text = _WHITESPACE.sub("_", str(value or "").strip())
    text = _INVALID_FILENAME_CHARS.sub("_", text)
    text = re.sub(r"_+", "_", text).strip(" ._")
    if not text:
        text = _INVALID_FILENAME_CHARS.sub("_", str(fallback or "report")).strip(" ._") or "report"
    if text.upper() in _WINDOWS_RESERVED_NAMES:
        text = f"_{text}"
    text = text[:limit].rstrip(" ._")
    return text or "report"


def _normalized_extensions(extensions: Iterable[str]) -> tuple[str, ...]:
    result: list[str] = []
    for raw in extensions:
        suffix = str(raw or "").strip().lower()
        if not suffix:
            raise ReportPathError("Eine leere Dateiendung ist nicht zulässig.")
        if not suffix.startswith("."):
            suffix = f".{suffix}"
        if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
            raise ReportPathError(f"Ungültige Dateiendung: {raw!r}")
        if suffix not in result:
            result.append(suffix)
    if not result:
        raise ReportPathError("Mindestens eine Dateiendung ist erforderlich.")
    return tuple(result)


def _reservation_key(path: Path) -> str:
    normalized = str(path.resolve(strict=False))
    return normalized.casefold() if os.name == "nt" else normalized


def allocate_report_paths(
    directory: Path,
    prefix: object,
    extensions: Iterable[str],
    *,
    when: datetime | None = None,
) -> dict[str, Path]:
    """Allocate a collision-free group of report paths in *directory*.

    All returned files share the same stem. Existing files and paths already
    allocated by this process are respected. The function never accepts path
    separators from *prefix* and therefore cannot escape the target directory.
    """

    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_prefix = sanitize_filename_component(prefix, fallback="SWT_Report")
    suffixes = _normalized_extensions(extensions)
    stamp = (when or datetime.now()).strftime("%Y%m%d_%H%M%S")

    with _RESERVATION_LOCK:
        for index in range(1, 10000):
            sequence = "" if index == 1 else f"_{index}"
            stem = f"{safe_prefix}_{stamp}{sequence}"
            candidates = {suffix: target_dir / f"{stem}{suffix}" for suffix in suffixes}
            keys = {_reservation_key(path) for path in candidates.values()}
            if any(path.exists() for path in candidates.values()) or keys & _RESERVED_PATHS:
                continue
            _RESERVED_PATHS.update(keys)
            return candidates

    raise ReportPathError(f"Kein freier Berichtsdateiname in {target_dir} verfügbar.")


def allocate_report_path(
    directory: Path,
    prefix: object,
    extension: str,
    *,
    when: datetime | None = None,
) -> Path:
    suffix = _normalized_extensions((extension,))[0]
    return allocate_report_paths(directory, prefix, (suffix,), when=when)[suffix]
