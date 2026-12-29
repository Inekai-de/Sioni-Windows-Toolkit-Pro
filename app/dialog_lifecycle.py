from __future__ import annotations

from collections.abc import Iterable
from contextlib import suppress
from typing import Protocol


class TransientModalDialog(Protocol):
    """Minimal contract used by the modal-dialog lifecycle helper."""

    def exec(self) -> int: ...

    def setParent(self, parent: None) -> None: ...

    def deleteLater(self) -> None: ...


def _release_dialog(dialog: TransientModalDialog) -> None:
    with suppress(RuntimeError):
        dialog.setParent(None)
    with suppress(RuntimeError):
        dialog.deleteLater()


def _worker_is_running(worker: object | None) -> bool:
    if worker is None:
        return False
    is_running = getattr(worker, "isRunning", None)
    if not callable(is_running):
        return False
    with suppress(RuntimeError):
        return bool(is_running())
    return False


def _dialog_workers(dialog: TransientModalDialog) -> tuple[object, ...]:
    """Return unique workers whose lifetime is owned by a transient dialog.

    Most dialogs expose one conventional ``_worker`` attribute. Composite
    dialogs may additionally provide ``lifecycle_workers()`` so nested panels
    can keep the dialog alive until their own QThread has stopped as well.
    """

    candidates: list[object | None] = [getattr(dialog, "_worker", None)]
    provider = getattr(dialog, "lifecycle_workers", None)
    if callable(provider):
        with suppress(RuntimeError, TypeError, AttributeError):
            provided = provider()
            if isinstance(provided, Iterable):
                candidates.extend(provided)

    unique: list[object] = []
    seen: set[int] = set()
    for worker in candidates:
        if worker is None:
            continue
        marker = id(worker)
        if marker in seen:
            continue
        seen.add(marker)
        unique.append(worker)
    return tuple(unique)


def _defer_release_until_workers_finish(dialog: TransientModalDialog) -> bool:
    """Keep a closed dialog alive until all currently running owned workers stop."""

    workers = tuple(worker for worker in _dialog_workers(dialog) if _worker_is_running(worker))
    if not workers:
        return False

    released = False

    def release_when_safe() -> None:
        nonlocal released
        if released or any(_worker_is_running(worker) for worker in workers):
            return
        released = True
        _release_dialog(dialog)

    connected = False
    for worker in workers:
        finished = getattr(worker, "finished", None)
        connect = getattr(finished, "connect", None)
        if not callable(connect):
            continue
        with suppress(RuntimeError):
            connect(release_when_safe)
            connected = True

    # Close races where a worker stops between the initial running check and
    # signal connection. If all workers have already stopped, the caller can
    # release immediately. Otherwise at least one connected worker must own the
    # final callback; if no signal could be connected we cannot safely defer.
    if not any(_worker_is_running(worker) for worker in workers):
        return False
    return connected


def exec_transient_dialog(dialog: TransientModalDialog) -> int:
    """Execute a parented modal dialog and release it from the Qt object tree.

    ``QDialog.close()``, ``accept()`` and ``reject()`` end the nested event loop
    but do not delete a dialog that still belongs to its parent. Repeatedly
    opening such dialogs can therefore retain hidden widgets until the main
    window exits.

    If the dialog still owns one or more running workers, release is deferred
    until every worker has emitted ``finished``. Composite dialogs can expose
    nested workers through ``lifecycle_workers()``. Cleanup also runs after
    exceptions and tolerates Qt objects that were already deleted by Qt itself.
    """

    try:
        return dialog.exec()
    finally:
        if not _defer_release_until_workers_finish(dialog):
            _release_dialog(dialog)
