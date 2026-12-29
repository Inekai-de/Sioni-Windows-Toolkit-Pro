from __future__ import annotations

from collections.abc import MutableSequence
from contextlib import suppress


def bind_finished_thread_cleanup(
    worker: object,
    *,
    owner: object | None = None,
    attribute: str | None = None,
    registry: MutableSequence[object] | None = None,
) -> None:
    """Release a finished Qt thread and clear only its own owner reference.

    The identity check prevents an older worker from clearing a replacement
    worker that may already be stored in the same attribute. An optional
    registry entry is removed before ``deleteLater()`` is requested.
    """

    finished = getattr(worker, "finished", None)
    connect = getattr(finished, "connect", None)
    if not callable(connect):
        raise TypeError("worker.finished.connect is required")

    cleaned = False

    def cleanup() -> None:
        nonlocal cleaned
        if cleaned:
            return
        cleaned = True

        if registry is not None:
            with suppress(ValueError):
                registry.remove(worker)

        if owner is not None and attribute:
            with suppress(RuntimeError, AttributeError):
                if getattr(owner, attribute, None) is worker:
                    setattr(owner, attribute, None)

        delete_later = getattr(worker, "deleteLater", None)
        if callable(delete_later):
            with suppress(RuntimeError):
                delete_later()

    connect(cleanup)
