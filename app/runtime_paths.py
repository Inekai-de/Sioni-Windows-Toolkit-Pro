from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable

_SOURCE_ROOT = Path(__file__).resolve().parents[1]


def is_frozen() -> bool:
    """Return whether the app currently runs from a frozen executable."""
    return bool(getattr(sys, "frozen", False) or getattr(sys, "_MEIPASS", None))


def source_root() -> Path:
    """Return the project/package root visible to this Python module."""
    return _SOURCE_ROOT


def bundle_root() -> Path:
    """Return the read-only PyInstaller bundle root or the source root."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass).expanduser().resolve()
    return source_root()


def distribution_root() -> Path:
    """Return the directory containing the distributed executable or source tree.

    PyInstaller onefile resources live below ``bundle_root()``, while optional
    external release documents live next to the executable. Keeping both roots
    separate prevents accidental writes into the temporary bundle directory.
    """
    if is_frozen():
        try:
            return Path(sys.executable).expanduser().resolve().parent
        except (OSError, RuntimeError, ValueError):
            return Path(sys.executable).expanduser().parent
    return source_root()


def _relative_path(parts: Iterable[object]) -> Path:
    values = tuple(str(part) for part in parts)
    if not values:
        return Path()

    relative = Path()
    for value in values:
        if not value or "\x00" in value:
            raise ValueError("Resource path parts must be non-empty and contain no NUL bytes")
        windows_path = PureWindowsPath(value)
        posix_path = PurePosixPath(value)
        if windows_path.is_absolute() or windows_path.drive or posix_path.is_absolute():
            raise ValueError(f"Absolute resource paths are not allowed: {value!r}")
        if ".." in windows_path.parts or ".." in posix_path.parts:
            raise ValueError(f"Parent traversal is not allowed in resource paths: {value!r}")
        relative /= Path(value)
    return relative


def resource_candidates(*parts: object) -> tuple[Path, ...]:
    """Return trusted candidate locations for an application resource."""
    relative = _relative_path(parts)
    roots = (bundle_root(), source_root())
    candidates: list[Path] = []
    for root in roots:
        candidate = root / relative
        if candidate not in candidates:
            candidates.append(candidate)
    return tuple(candidates)


def resource_path(*parts: object, required: bool = False) -> Path:
    """Resolve a bundled/source resource without accepting path traversal."""
    candidates = resource_candidates(*parts)
    for candidate in candidates:
        if candidate.exists():
            return candidate
    if required:
        searched = ", ".join(str(path) for path in candidates)
        raise FileNotFoundError(f"Required application resource not found; searched: {searched}")
    return candidates[0]


def asset_dir() -> Path:
    return resource_path("app", "assets")


def locales_dir() -> Path:
    return resource_path("app", "locales")


def distribution_path(*parts: object) -> Path:
    """Return a validated path below the external distribution directory."""
    return distribution_root() / _relative_path(parts)


def is_writable_directory(path: Path) -> bool:
    """Safely test whether *path* can be created and written to.

    A unique temporary probe avoids overwriting a fixed marker file or following
    a pre-existing marker symlink. The probe is always removed best-effort.
    """
    descriptor: int | None = None
    probe_path: Path | None = None
    try:
        path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            return False
        descriptor, raw_path = tempfile.mkstemp(prefix=".swt-write-probe-", suffix=".tmp", dir=str(path))
        probe_path = Path(raw_path)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(b"ok")
            handle.flush()
            os.fsync(handle.fileno())
        return True
    except (OSError, RuntimeError, ValueError):
        return False
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if probe_path is not None:
            try:
                probe_path.unlink(missing_ok=True)
            except OSError:
                pass
