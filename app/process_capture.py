from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from .console_encoding import decode_console_output
from .windows_process_isolation import hidden_subprocess_kwargs as _hidden_subprocess_kwargs

CancellationCheck = Callable[[], bool]


@dataclass(frozen=True, slots=True)
class CapturedProcessResult:
    """Decoded result of a subprocess executed without a command shell."""

    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


class ProcessCaptureError(RuntimeError):
    """Base class for controlled subprocess capture failures."""


class ProcessCaptureTimeout(ProcessCaptureError):
    """The process did not finish before the configured timeout."""


class ProcessCaptureLaunchError(ProcessCaptureError):
    """The process could not be created by the operating system."""


class ProcessCaptureCancelled(ProcessCaptureError):
    """The caller requested cancellation while the process was running."""


def find_powershell(*, encoded_command: bool) -> list[str] | None:
    """Return a PowerShell argv prefix without invoking a command shell."""

    for name in ("powershell.exe", "powershell", "pwsh.exe", "pwsh"):
        executable = shutil.which(name)
        if executable:
            command_flag = "-EncodedCommand" if encoded_command else "-Command"
            return [
                executable,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                command_flag,
            ]
    return None


def hidden_subprocess_kwargs() -> dict[str, Any]:
    """Return the shared Windows hidden/process-group settings."""

    return _hidden_subprocess_kwargs(enabled=os.name == "nt")


def decode_captured_output(raw: bytes | None) -> str:
    """Decode process bytes through SWT's shared Windows console decoder."""

    return decode_console_output(bytes(raw or b""))


def _cancellation_requested(callback: CancellationCheck | None) -> bool:
    if callback is None:
        return False
    try:
        return bool(callback())
    except Exception:
        # A UI callback must never destabilize process cleanup.
        return False


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    """Terminate a child process and reap it without leaving a zombie behind."""

    if process.poll() is not None:
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            process.communicate(timeout=0.2)
        return

    with contextlib.suppress(OSError):
        process.terminate()
    try:
        process.communicate(timeout=2.0)
        return
    except (OSError, subprocess.TimeoutExpired):
        pass

    with contextlib.suppress(OSError):
        process.kill()
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        process.communicate(timeout=2.0)


def run_captured_process(
    argv: Sequence[str],
    *,
    timeout: int,
    cancel_requested: CancellationCheck | None = None,
    poll_interval: float = 0.15,
) -> CapturedProcessResult:
    """Run a controlled process and return decoded stdout/stderr.

    The caller provides an argv sequence. ``shell=True`` is intentionally not
    supported. The process is polled in short intervals so a QThread
    interruption request can cancel a long-running PowerShell query. Timeout,
    cancellation and operating-system launch failures are mapped to explicit
    exception types. Every exit path reaps the child process.
    """

    normalized_argv = tuple(str(part) for part in argv)
    if not normalized_argv or not normalized_argv[0].strip():
        raise ProcessCaptureLaunchError("Leerer Prozessaufruf.")
    if _cancellation_requested(cancel_requested):
        raise ProcessCaptureCancelled("Vorgang wurde vor dem Prozessstart abgebrochen.")

    try:
        process = subprocess.Popen(
            list(normalized_argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            **hidden_subprocess_kwargs(),
        )
    except OSError as exc:
        raise ProcessCaptureLaunchError(f"{type(exc).__name__}: {exc}") from exc

    deadline = time.monotonic() + max(1, int(timeout))
    wait_slice = max(0.05, min(float(poll_interval), 0.5))
    stdout_raw = b""
    stderr_raw = b""
    try:
        while True:
            if _cancellation_requested(cancel_requested):
                _stop_process(process)
                raise ProcessCaptureCancelled("Vorgang wurde abgebrochen.")

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _stop_process(process)
                raise ProcessCaptureTimeout(f"Prozess überschritt das Zeitlimit von {max(1, int(timeout))} Sekunden.")

            try:
                stdout_raw, stderr_raw = process.communicate(timeout=min(wait_slice, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
    except BaseException:
        if process.poll() is None:
            _stop_process(process)
        raise

    return CapturedProcessResult(
        argv=normalized_argv,
        returncode=int(process.returncode or 0),
        stdout=decode_captured_output(stdout_raw).strip(),
        stderr=decode_captured_output(stderr_raw).strip(),
    )
