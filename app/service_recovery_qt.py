"""Non-blocking helper processes and journal for bounded Update service recovery."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from .app_info import LOG_DIR
from .atomic_io import atomic_write_json
from .service_recovery import (CAPTURE_SCRIPT, VERIFY_STOPPED_SCRIPT, decode_envelope,
    validate_snapshot, net_service_command, stopped_roots, recovery_plan, restore_script, recovery_verified)
from .windows_process_isolation import configure_windows_process_isolation
from .windows_system_tools import system_tool
from .console_encoding import decode_console_output


class ServiceRecoveryGuard(QObject):
    output = Signal(str)

    def __init__(self, parent=None, log_dir: Path = LOG_DIR):
        super().__init__(parent)
        self.snapshot = ()
        self.started_by_us: set[str] = set()
        self.attempts: list[str] = []
        self.completed = False
        self.recovered = True
        self.process = None
        self.phase = 'new'
        self.journal = log_dir / f'service-recovery-{uuid4().hex}.json'
        self.journal_data = {'schema': 1, 'created': datetime.now(timezone.utc).isoformat(), 'phase': 'new'}

    def _write_journal(self, phase, **fields):
        self.phase = phase
        self.journal_data.update(phase=phase, **fields)
        atomic_write_json(self.journal, self.journal_data)

    def _run(self, script, callback, *, timeout_ms=30000):
        if self.process is not None:
            raise RuntimeError('Concurrent service recovery operation')
        try:
            executable = system_tool('powershell')
        except Exception as exc:
            callback(None, str(exc))
            return
        process = QProcess(self)
        self.process = process
        process.setProgram(executable)
        process.setArguments(['-NoProfile', '-NonInteractive', '-Command', script])
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        configure_windows_process_isolation(process, enabled=True)
        timer = QTimer(process)
        timer.setSingleShot(True)
        chunks = bytearray()
        reason = []
        def drain():
            chunks.extend(bytes(process.readAllStandardOutput()))
            if len(chunks) > 2_000_000:
                reason.append('Service response exceeds safety limit')
                process.kill()
        def finish(code=0, *_):
            if self.process is not process:
                return
            timer.stop()
            drain()
            self.process = None
            process.deleteLater()
            data, error = None, ''
            try:
                if reason or code != 0:
                    raise RuntimeError('; '.join(reason) or decode_console_output(bytes(chunks)) or f'Exit {code}')
                data = decode_envelope(decode_console_output(bytes(chunks)))
            except Exception as exc:
                error = str(exc)
            callback(data, error)
        def timeout():
            reason.append('Service operation timed out; recovery is not confirmed')
            process.kill()
        def failed(error):
            if error == QProcess.ProcessError.FailedToStart:
                reason.append(process.errorString())
                finish(-1)
        process.readyReadStandardOutput.connect(drain)
        process.finished.connect(finish)
        process.errorOccurred.connect(failed)
        timer.timeout.connect(timeout)
        timer.start(timeout_ms)
        process.start()
        process.closeWriteChannel()

    def capture(self, callback):
        def ready(data, error):
            try:
                if data is None:
                    raise RuntimeError(error)
                self.snapshot = validate_snapshot(data)
                self._write_journal('prepared', snapshot=data['services'], attempted=[], started_by_us=[])
            except Exception as exc:
                self.snapshot = ()
                callback(False, str(exc))
                return
            self.output.emit('[SERVICE-SNAPSHOT] ' + '; '.join(f'{s.name}={s.status}' for s in self.snapshot) + '\n')
            callback(True, '')
        self._run(CAPTURE_SCRIPT, ready)

    def note_attempt(self, command):
        # Called before mutation. Failure aborts the sequence rather than losing the journal.
        self.attempts.append(command)
        self._write_journal('executing', attempted=list(self.attempts))

    def note_result(self, command, code):
        parsed = net_service_command(command)
        if parsed and parsed[0] == 'start' and code == 0:
            self.started_by_us.add(parsed[1])
        self._write_journal('executing', started_by_us=sorted(self.started_by_us), last_command=command, last_exit=int(code))

    def verify_cache_safe(self, callback):
        self._run(VERIFY_STOPPED_SCRIPT, lambda data, error: callback(bool(data and stopped_roots(data)), error))

    def restore(self, *, aborted, callback):
        if self.completed:
            callback(self.recovered)
            return
        if not self.snapshot or not self.attempts:
            # A cancelled read-only snapshot must never itself start a service.
            self.completed = True
            self.recovered = True
            if self.snapshot:
                try:
                    self._write_journal('complete', reason='No command was attempted')
                except OSError as exc:
                    self.recovered = False
                    self.output.emit(f'[SERVICE-JOURNAL-ERROR] {exc}\n')
            callback(self.recovered)
            return
        attempted_starts = {parsed[1] for command in self.attempts if (parsed := net_service_command(command)) and parsed[0] == 'start'}
        plan = recovery_plan(self.snapshot, aborted=aborted, started_by_us=self.started_by_us, attempted_starts=attempted_starts)
        journal_ok = True
        try:
            self._write_journal('recovering', aborted=bool(aborted), recovery_plan=plan)
        except OSError as exc:
            journal_ok = False
            self.output.emit(f'[SERVICE-JOURNAL-ERROR] {exc}\n')
        self.output.emit('[SERVICE-RECOVERY] ' + '; '.join(f"{r['name']} -> {r['target']}" for r in plan) + '\n')
        def done(data, error):
            success = bool(data is not None and recovery_verified(plan, data))
            self.recovered = success and journal_ok
            self.completed = True
            try:
                self._write_journal('complete' if self.recovered else 'incomplete', result=data, error=error)
            except OSError as exc:
                self.recovered = False
                error = f'{error} {exc}'.strip()
            if data:
                for row in data.get('results', []):
                    self.output.emit(f"[SERVICE-STATE] {row.get('name')}: {row.get('after')} | {row.get('error', '')}\n")
            if not self.recovered:
                self.output.emit(f'[SERVICE-RECOVERY-INCOMPLETE] {error} | {self.journal}\n')
            callback(self.recovered)
        self._run(restore_script(plan), done, timeout_ms=min(300000, max(30000, (len(plan) * 31 + 15) * 1000)))
