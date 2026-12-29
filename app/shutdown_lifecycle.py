from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import suppress


def resource_is_running(resource: object | None) -> bool:
    """Return whether an asynchronous resource still owns active work.

    QThread-like resources expose ``isRunning()``. Signal-only resources such
    as the central command runner are considered active until their ``finished``
    signal releases them from the shutdown barrier.
    """

    if resource is None:
        return False
    is_running = getattr(resource, "isRunning", None)
    if callable(is_running):
        with suppress(RuntimeError):
            return bool(is_running())
        return False
    finished = getattr(resource, "finished", None)
    return callable(getattr(finished, "connect", None))


class ShutdownBarrier:
    """Keep the Qt event loop alive until watched asynchronous work is done."""

    def __init__(self, on_idle: Callable[[], None]) -> None:
        self._on_idle = on_idle
        self._pending: dict[int, object] = {}

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def has_pending(self) -> bool:
        return bool(self._pending)

    def watch(self, resource: object | None) -> bool:
        if not resource_is_running(resource):
            return False
        assert resource is not None
        marker = id(resource)
        if marker in self._pending:
            return True

        finished = getattr(resource, "finished", None)
        connect = getattr(finished, "connect", None)
        if not callable(connect):
            return False

        self._pending[marker] = resource

        def release() -> None:
            self.release(resource)

        try:
            connect(release)
        except RuntimeError:
            self._pending.pop(marker, None)
            return False

        # Close the race where a QThread stops between the first running check
        # and signal connection. Signal-only resources remain pending until they
        # emit ``finished``.
        is_running = getattr(resource, "isRunning", None)
        if callable(is_running) and not resource_is_running(resource):
            self.release(resource)
        return marker in self._pending

    def watch_many(self, resources: Iterable[object | None]) -> int:
        for resource in resources:
            self.watch(resource)
        return self.pending_count

    def release(self, resource: object) -> None:
        marker = id(resource)
        if self._pending.pop(marker, None) is None:
            return
        if not self._pending:
            self._on_idle()
