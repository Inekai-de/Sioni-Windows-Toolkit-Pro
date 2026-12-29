from __future__ import annotations

import contextlib
import csv
import io
import json
import os
import stat
import tempfile
import zipfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class AtomicWriteError(OSError):
    """Raised when an atomic file replacement cannot be completed."""


def _fsync_parent_directory(path: Path) -> None:
    """Best-effort directory sync on platforms that support it."""
    flags = getattr(os, "O_DIRECTORY", 0) | os.O_RDONLY
    try:
        descriptor = os.open(str(path), flags)
    except OSError:
        return
    try:
        with contextlib.suppress(OSError):
            os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    """Write *payload* beside *path* and atomically replace the target.

    The temporary file is created in the target directory so ``os.replace``
    stays on the same filesystem. Existing file permissions are preserved
    where possible. Temporary files are removed after any failed write.
    """

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor = -1
    temp_path: Path | None = None
    try:
        descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=str(target.parent),
        )
        temp_path = Path(temp_name)
        if target.exists():
            with contextlib.suppress(OSError):
                mode = stat.S_IMODE(target.stat().st_mode)
                os.chmod(temp_path, mode)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
        temp_path = None
        _fsync_parent_directory(target.parent)
    except OSError as exc:
        raise AtomicWriteError(f"Atomisches Schreiben fehlgeschlagen: {target}: {exc}") from exc
    finally:
        if descriptor >= 0:
            with contextlib.suppress(OSError):
                os.close(descriptor)
        if temp_path is not None:
            with contextlib.suppress(OSError):
                temp_path.unlink()


def atomic_write_text(
    path: Path,
    text: str,
    *,
    encoding: str = "utf-8",
    newline: str | None = None,
) -> None:
    normalized = str(text)
    if newline is not None:
        normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
        if newline != "\n":
            normalized = normalized.replace("\n", newline)
    atomic_write_bytes(Path(path), normalized.encode(encoding))


def atomic_write_json(
    path: Path,
    data: Any,
    *,
    ensure_ascii: bool = False,
    indent: int | None = 2,
    sort_keys: bool = False,
    trailing_newline: bool = False,
) -> None:
    text = json.dumps(
        data,
        ensure_ascii=ensure_ascii,
        indent=indent,
        sort_keys=sort_keys,
    )
    if trailing_newline:
        text += "\n"
    atomic_write_text(Path(path), text, encoding="utf-8")


@contextmanager
def atomic_output_path(path: Path) -> Iterator[Path]:
    """Yield a temporary sibling path and atomically publish it on success."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor = -1
    temp_path: Path | None = None
    try:
        descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=str(target.parent),
        )
        os.close(descriptor)
        descriptor = -1
        temp_path = Path(temp_name)
        if target.exists():
            with contextlib.suppress(OSError):
                mode = stat.S_IMODE(target.stat().st_mode)
                os.chmod(temp_path, mode)
        yield temp_path
        os.replace(temp_path, target)
        temp_path = None
        _fsync_parent_directory(target.parent)
    except OSError as exc:
        raise AtomicWriteError(f"Atomisches Veröffentlichen fehlgeschlagen: {target}: {exc}") from exc
    finally:
        if descriptor >= 0:
            with contextlib.suppress(OSError):
                os.close(descriptor)
        if temp_path is not None:
            with contextlib.suppress(OSError):
                temp_path.unlink()


@contextmanager
def atomic_zip_output(
    path: Path,
    *,
    compression: int = zipfile.ZIP_DEFLATED,
) -> Iterator[zipfile.ZipFile]:
    """Create a ZIP beside *path* and publish it only after a clean close."""

    with atomic_output_path(Path(path)) as temp_path:
        with zipfile.ZipFile(temp_path, "w", compression) as archive:
            yield archive


def atomic_write_csv_rows(
    path: Path,
    rows: Iterable[Sequence[object]],
    *,
    delimiter: str = ";",
    encoding: str = "utf-8-sig",
) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    writer.writerows(rows)
    atomic_write_text(Path(path), buffer.getvalue(), encoding=encoding)


def atomic_write_dict_csv(
    path: Path,
    fieldnames: Sequence[str],
    rows: Iterable[Mapping[str, object]],
    *,
    delimiter: str = ";",
    encoding: str = "utf-8-sig",
) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(
        buffer,
        fieldnames=list(fieldnames),
        delimiter=delimiter,
        lineterminator="\r\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_text(Path(path), buffer.getvalue(), encoding=encoding)
