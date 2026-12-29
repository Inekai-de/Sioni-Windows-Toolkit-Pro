from __future__ import annotations

from collections.abc import Callable

from app.shutdown_lifecycle import ShutdownBarrier, resource_is_running


class FakeSignal:
    def __init__(self) -> None:
        self.callbacks: list[Callable[[], None]] = []

    def connect(self, callback: Callable[[], None]) -> None:
        self.callbacks.append(callback)

    def emit(self) -> None:
        for callback in list(self.callbacks):
            callback()


class FakeThread:
    def __init__(self, running: bool = True) -> None:
        self.running = running
        self.finished = FakeSignal()

    def isRunning(self) -> bool:
        return self.running

    def finish(self) -> None:
        self.running = False
        self.finished.emit()


class FakeRunner:
    def __init__(self) -> None:
        self.finished = FakeSignal()


def test_resource_activity_supports_threads_and_signal_only_runners() -> None:
    assert resource_is_running(FakeThread(running=True)) is True
    assert resource_is_running(FakeThread(running=False)) is False
    assert resource_is_running(FakeRunner()) is True
    assert resource_is_running(None) is False


def test_barrier_calls_idle_only_after_all_resources_finish() -> None:
    idle_calls: list[str] = []
    first = FakeThread()
    second = FakeThread()
    barrier = ShutdownBarrier(lambda: idle_calls.append("idle"))

    assert barrier.watch_many((first, second)) == 2
    first.finish()
    assert barrier.pending_count == 1
    assert idle_calls == []

    second.finish()
    assert barrier.pending_count == 0
    assert idle_calls == ["idle"]


def test_barrier_deduplicates_repeated_watch_registration() -> None:
    idle_calls: list[str] = []
    worker = FakeThread()
    barrier = ShutdownBarrier(lambda: idle_calls.append("idle"))

    assert barrier.watch(worker) is True
    assert barrier.watch(worker) is True
    assert barrier.pending_count == 1
    assert len(worker.finished.callbacks) == 1

    worker.finish()
    assert idle_calls == ["idle"]


def test_inactive_thread_is_not_added_to_shutdown_barrier() -> None:
    idle_calls: list[str] = []
    worker = FakeThread(running=False)
    barrier = ShutdownBarrier(lambda: idle_calls.append("idle"))

    assert barrier.watch(worker) is False
    assert barrier.has_pending is False
    assert idle_calls == []


def test_signal_only_runner_stays_pending_until_finished_signal() -> None:
    idle_calls: list[str] = []
    runner = FakeRunner()
    barrier = ShutdownBarrier(lambda: idle_calls.append("idle"))

    assert barrier.watch(runner) is True
    assert barrier.has_pending is True
    runner.finished.emit()
    assert barrier.has_pending is False
    assert idle_calls == ["idle"]


def test_many_shutdown_resources_release_exactly_once() -> None:
    idle_calls: list[str] = []
    workers = [FakeThread() for _ in range(250)]
    barrier = ShutdownBarrier(lambda: idle_calls.append("idle"))

    assert barrier.watch_many(workers) == 250
    for worker in workers:
        worker.finish()
        worker.finished.emit()

    assert barrier.pending_count == 0
    assert idle_calls == ["idle"]
