from __future__ import annotations

from .recovery_log import note as _note_fallback
import ctypes
import locale
import ntpath
import subprocess
from typing import Any

from PySide6.QtCore import QByteArray, QObject, QProcess, Signal, QTimer

from .admin_tools import is_windows
from .command_catalog import CommandSpec
from .repair_source import SourceError, source_arguments, source_for, terminal_script
from .command_execution_policy import (
    aggregate_command_exit_code,
    rotate_update_cache_backup,
    update_cache_rename_decision,
    update_reset_confirmation_response,
    update_reset_preemptive_confirmation_payload,
)
from .console_encoding import ConsoleOutputDecoder
from .process_lifecycle import owns_process, release_process_object
from .windows_process_isolation import configure_windows_process_isolation
from .service_recovery import RESET_IDS, net_service_command
from .service_recovery_qt import ServiceRecoveryGuard
from .windows_system_tools import system_tool


def _set_process_arguments(process: QProcess, program: str, args: list[str]) -> None:
    # cmd.exe does not consume CommandLineToArgvW/CRT escaping. In particular,
    # Qt's ordinary argv serialization turns embedded quotes into literal \"
    # in /output paths. /s strips only our outer pair; preserve the command.
    if is_windows() and ntpath.basename(program).casefold() == "cmd.exe" and args[:3] == ["/d", "/s", "/c"] and len(args) == 4:
        process.setArguments([])
        process.setNativeArguments(f'/d /s /c "{args[3]}"')
    else:
        process.setArguments(args)


def _windows_ui_locale_name() -> str:
    """Return the Windows user UI locale used by localized console prompts."""
    if not is_windows():
        return ""
    try:
        lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        mapped = locale.windows_locale.get(lang_id)
        if mapped:
            return str(mapped)
    except Exception:
        _note_fallback()
    try:
        current = locale.getlocale()[0]
        return str(current or "")
    except Exception:
        return ""


def _t(translator: Any, key: str, default: str = "", **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return str(translator.text(key, default, **values))
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else (default or key)
    except Exception:
        return default or key


from PySide6.QtCore import QThread
from . import repair_safety as safety


class _SafetyCheck(QThread):
    """Hold the runner until the worker has exited, also during cancellation."""
    def __init__(self, owner, phase):
        super().__init__(owner)
        self.cid = owner.spec.id
        self.phase = phase
        self.result = False, 'unconfirmed'

    def run(self):
        try:
            if self.phase == 'after':
                self.result = safety.verify(self.cid)
            else:
                from .preflight import _pending_reboot
                pending, detail = _pending_reboot()
                reason = safety.block_reason(self.cid, pending is True or
                    (pending is None and not detail.startswith('Nur PendingFileRenameOperations')), fast=True, continuing=self.phase == "between")
                self.result = not reason, reason
        except Exception as exc:
            self.result = False, type(exc).__name__


class RunnerHandle(QObject):
    """Non-blocking command runner based on QProcess.

    v0.1.3 replaces the former subprocess+QThread runner. The older runner could
    destroy/collect the QThread while long Windows repair commands were still
    unwinding, which could close the whole GUI after starting commands such as
    `sfc /scannow`. QProcess keeps the execution inside Qt's event loop and is
    markedly safer for a GUI app.
    """

    output = Signal(str)
    started = Signal(str)
    finished = Signal(int)
    failed = Signal(str)
    START_TIMEOUT_MS = 3000

    def __init__(self, spec: CommandSpec, translator: Any = None, parent: QObject | None = None):
        super().__init__(parent)
        self.spec = spec
        self.verification_only = False
        self.verification_result = None
        self._translator = translator
        self._index = 0
        self._last_code = 0
        self._cancel_requested = False
        self._process: QProcess | None = None
        self._released_process_ids: set[int] = set()
        self._encoding = self._preferred_output_encoding()
        self._decoder = ConsoleOutputDecoder(self._encoding)
        self._output_ended_with_cr = False
        self._start_timer: QTimer | None = None
        self._launch_failed = False
        self._step_output_parts: list[str] = []
        self._interaction_tail = ""
        self._confirmation_sent = False
        self._service_guard: ServiceRecoveryGuard | None = None
        self._snapshot_pending = False
        self._helper_pending = False
        self._cache_checked_index = -1
        self._finish_pending_code: int | None = None
        self._completed = False

    def start(self) -> None:
        self._index = 0
        self._last_code = 0
        self._cancel_requested = False
        self._released_process_ids.clear()
        self._completed = False
        self._finish_pending_code = None
        self._audited = False
        self._checked_index = -1
        if self.spec.id == safety.DISABLED:
            self._finish_with_recovery(-1)
            return
        if self.verification_only:
            self._audited = True
            self._finish_pending_code = 0
            self._safety_probe("after")
            return
        if is_windows() and safety.needs_check(self.spec.id):
            self._safety_probe("before")
            return
        self._begin_run()

    def _safety_probe(self, phase):
        self._helper_pending = True
        self._probe = _SafetyCheck(self, phase)
        self._probe.finished.connect(self._probe_finished)
        self.output.emit("[Safety] " + phase + " …\n")
        self._probe.start()

    def _probe_finished(self):
        self._helper_pending = False
        ok, detail = self._probe.result
        self.verification_result = ok, detail
        if self._probe.phase in ('before', 'between'):
            if not ok or self._cancel_requested:
                self.output.emit("[STOP] " + detail + "\n")
                self._finish_with_recovery(-1)
            elif self._probe.phase == 'between':
                self._checked_index = self._index
                self._start_next()
            else:
                self._begin_run()
            return
        if self._cancel_requested:
            self.output.emit("[CHECK CANCELLED] " + _t(self._translator, "s311.open", "Wirkung ungeprüft") + "\n")
        elif ok is None:
            self.output.emit("[CHECK OPEN] " + _t(self._translator, "s311.open", "Wirkung ungeprüft") + "\n")
        self.output.emit(("[CHECK FAILED] " if ok is False else "[CHECK] ") + detail + "\n")
        self._complete(-1 if self._cancel_requested else (1 if ok is False else 0), detail, ok)

    def _begin_run(self):
        source = source_for(self.spec)
        if source is not None:
            try:
                source.validate()
            except SourceError as exc:
                self.output.emit(_t(self._translator, "repair_source." + exc.key, "Die Reparaturquelle ist nicht mehr verfügbar. Bitte erneut prüfen.") + "\n")
                self._finish_with_recovery(-1)
                return
        if is_windows() and self.spec.id not in safety.DIAGNOSTICS:
            try:
                safety.record(self.spec.id, "started", source_index=source.index if source else None)
                self._audited = True
            except OSError as exc:
                self.output.emit("[STOP] " + str(exc) + "\n")
                self._finish_with_recovery(-1)
                return
        if is_windows() and self.spec.id in RESET_IDS:
            self._service_guard = ServiceRecoveryGuard(self)
            self._service_guard.output.connect(self.output.emit)
            self._snapshot_pending = True
            self.output.emit(_t(self._translator, "runner.service_snapshot", "Dienstzustände und Abhängigkeiten werden vor der Reparatur erfasst …") + "\n")
            self._service_guard.capture(self._service_snapshot_ready)
            return
        self._start_next()

    def _service_snapshot_ready(self, ok: bool, detail: str) -> None:
        self._snapshot_pending = False
        if not ok:
            self.output.emit("[SERVICE-SNAPSHOT-FAILED] " + detail + "\n")
            self._finish_with_recovery(-1)
        elif self._cancel_requested:
            self._finish_with_recovery(-1)
        else:
            self._start_next()

    def isRunning(self) -> bool:
        return not self._completed

    def cancel(self) -> None:
        if self._completed:
            return
        self._cancel_requested = True
        probe = getattr(self, "_probe", None)
        if self._helper_pending and probe is not None and probe.isRunning():
            probe.requestInterruption()
            return
        guard = self._service_guard
        if self._finish_pending_code is not None or (guard is not None and guard.phase == "recovering"):
            self.output.emit(_t(self._translator, "runner.service_recovery_wait", "Abbruch vorgemerkt. Die Dienstwiederherstellung wird noch abgeschlossen.") + "\n")
            return
        self.output.emit("\n" + _t(self._translator, "runner.cancelled_output", "[ABBRUCH] Ausführung wurde durch den Benutzer beendet.") + "\n")
        process = self._process
        if process and process.state() != QProcess.ProcessState.NotRunning:
            process.terminate()
            # Do not block the GUI while waiting for a Windows console process.
            def kill_if_same():
                if owns_process(self, process) and process.state() != QProcess.ProcessState.NotRunning:
                    process.kill()
            QTimer.singleShot(1500, kill_if_same)
        elif not self._snapshot_pending and not self._helper_pending:
            self._finish_with_recovery(-1)

    def _finish_with_recovery(self, code: int) -> None:
        if self._completed or self._finish_pending_code is not None:
            return
        self._finish_pending_code = int(code)
        guard = self._service_guard
        if guard is None:
            self._emit_final_result(True)
            return
        self.output.emit(_t(self._translator, "runner.service_recovering", "Dienstwiederherstellung wird geprüft; bitte die App noch nicht beenden.") + "\n")
        guard.restore(aborted=self._cancel_requested or code != 0, callback=self._emit_final_result)

    def _emit_final_result(self, recovered: bool) -> None:
        if self._completed:
            return
        code = -1 if self._cancel_requested else int(self._finish_pending_code or 0)
        if not recovered:
            self.output.emit(_t(self._translator, "runner.service_incomplete", "Dienstwiederherstellung unvollständig. Details stehen im Protokoll; kein vollständiger Erfolg.") + "\n")
            if code == 0:
                code = 1
        if code == 0 and getattr(self, "_audited", False) and safety.needs_check(self.spec.id):
            self._safety_probe("after")
            return
        self._complete(code, "exit" if recovered else "service recovery incomplete", None)

    def _complete(self, code, detail, verified):
        if getattr(self, "_audited", False):
            event = "failed" if code else ("verified" if verified else "prerequisite_only")
            if self._cancel_requested and getattr(getattr(self, "_probe", None), "phase", "") == "after":
                event = "check_cancelled"
            if self.verification_only:
                event = "rechecked" if code == 0 else "recheck_incomplete"
            try:
                safety.record(self.spec.id, event, code=code, check=detail)
            except OSError as exc:
                self.output.emit("[AUDIT ERROR] " + str(exc) + "\n")
                code = -1
        self._completed = True
        self.finished.emit(code)

    def _cache_services_checked(self, ok: bool, detail: str, index: int) -> None:
        self._helper_pending = False
        if self._cancel_requested:
            self._finish_with_recovery(-1)
            return
        if index != self._index or self._completed:
            return
        self._cache_checked_index = index
        if not ok:
            self.output.emit("[UPDATE-CACHE-SERVICE-BLOCKED] " + self.spec.commands[index] + " | " + detail + "\n[Exitcode: 1]\n")
            self._last_code = aggregate_command_exit_code(self._last_code, self.spec.commands[index], 1, detail)
            self._index += 1
        self._start_next()

    def _before_health_recovered(self, recovered: bool) -> None:
        self._helper_pending = False
        if not recovered:
            if self._last_code == 0:
                self._last_code = 1
            self._finish_with_recovery(self._last_code)
            return
        if self._cancel_requested:
            self._finish_with_recovery(-1)
        else:
            self._start_next()

    def _preferred_output_encoding(self) -> str:
        # Windows-Konsolenprogramme liefern häufig OEM-Codepage-Ausgabe, Python/Qt selbst
        # läuft oft mit ANSI/UTF-8. Für Diagnose reicht eine robuste Ersatzdecodierung.
        if is_windows():
            try:
                import ctypes

                cp = ctypes.windll.kernel32.GetOEMCP()
                if cp:
                    return f"cp{cp}"
            except Exception:
                _note_fallback()
        return locale.getpreferredencoding(False) or "utf-8"

    def _build_program_args(self, command: str) -> tuple[str, list[str]]:
        if self.spec.id == "quick_safe_mode":
            if command != "shutdown /r /o /t 0":
                raise ValueError("Unexpected safe-mode restart command")
            return system_tool("shutdown"), ["/r", "/o", "/t", "0"]
        try:
            local_args = source_arguments(self.spec, command)
        except SourceError as exc:
            raise ValueError(_t(self._translator, "repair_source." + exc.key, "Die Reparaturquelle ist nicht mehr verfügbar. Bitte erneut prüfen.") + ("\n" + exc.detail if exc.detail else "")) from exc
        if local_args is not None:
            return system_tool("dism"), ["/English", *local_args]
        if is_windows() and command.split()[0].casefold() in {"sfc", "dism"}:
            tool, *args = command.split()
            if tool.lower() == 'dism':
                args.insert(0, '/English')
            return system_tool(tool.lower()), args
        if self._service_guard is not None:
            parsed = net_service_command(command)
            if parsed is not None:
                return system_tool("net"), list(parsed)
            return system_tool("cmd"), ["/d", "/s", "/c", command]
        if self.spec.shell == "powershell":
            return (system_tool("powershell") if is_windows() else "powershell.exe"), ["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command]
        return (system_tool("cmd") if is_windows() else "cmd.exe"), ["/d", "/s", "/c", command]

    def _start_next(self) -> None:
        if self._cancel_requested:
            self._finish_with_recovery(-1)
            return

        if self._last_code != 0:
            self._finish_with_recovery(self._last_code)
            return
        if self._index >= len(self.spec.commands):
            self._finish_with_recovery(self._last_code)
            return

        command = self.spec.commands[self._index]
        guard = self._service_guard
        if guard is not None and command.lstrip().casefold().startswith("ren ") and self._cache_checked_index != self._index:
            self._helper_pending = True
            index = self._index
            guard.verify_cache_safe(lambda ok, detail: self._cache_services_checked(ok, detail, index))
            return
        if guard is not None and not guard.completed and command.casefold().startswith("dism "):
            # Resume dependent services as soon as the reset block ends, not after a long DISM/SFC run.
            self._helper_pending = True
            guard.restore(aborted=False, callback=self._before_health_recovered)
            return
        if (self._index > 0 and self._audited and self._checked_index != self._index
                and command.lower().startswith(("dism ", "sfc "))):
            self._safety_probe("between")
            return
        self._step_output_parts = []
        self._decoder = ConsoleOutputDecoder(self._encoding)
        self._output_ended_with_cr = False
        self._launch_failed = False
        self._interaction_tail = ""
        self._confirmation_sent = False
        if getattr(self, "_audited", False):
            try:
                safety.record(self.spec.id, "step", index=self._index,
                              command_line=command if not source_for(self.spec) else command.split("/Source:")[0])
            except OSError as exc:
                self.output.emit("[STOP] " + str(exc) + "\n")
                self._finish_with_recovery(-1)
                return
        self.started.emit(command)
        self.output.emit(f"\n> {command}\n")

        cache_decision = update_cache_rename_decision(self.spec.id, command) if is_windows() else None
        if cache_decision is not None and cache_decision.action == "rotate":
            try:
                archive_path = rotate_update_cache_backup(cache_decision)
            except Exception as exc:
                step_code = 1
                step_output = _t(
                    self._translator,
                    "runner.update_cache_rotation_failed",
                    "[UPDATE-CACHE-ROTATION-FEHLER] Vorhandenes Sicherungsziel konnte nicht verlustfrei rotiert werden. Keine Datei wird gelöscht oder überschrieben: {target} | {detail}",
                    target=cache_decision.target,
                    detail=str(exc),
                )
                self._step_output_parts.append(step_output)
                self.output.emit(step_output + "\n")
                self._last_code = aggregate_command_exit_code(
                    self._last_code, command, step_code, step_output
                )
                self.output.emit(f"[Exitcode: {step_code}]\n")
                self._index += 1
                self._start_next()
                return
            rotation_output = _t(
                self._translator,
                "runner.update_cache_rotated",
                "[UPDATE-CACHE-ROTATION] Vorhandenes Sicherungsziel wurde verlustfrei archiviert: {target} -> {archive}",
                target=cache_decision.target,
                archive=archive_path,
            )
            self._step_output_parts.append(rotation_output)
            self.output.emit(rotation_output + "\n")

        if cache_decision is not None and cache_decision.action not in ("run", "rotate"):
            if cache_decision.action == "noop":
                step_code = 0
                step_output = _t(
                    self._translator,
                    "runner.update_cache_noop",
                    "[UPDATE-CACHE-NOOP] Cacheordner bereits zurückgesetzt: Quelle fehlt, Sicherungsziel ist vorhanden: {target}",
                    target=cache_decision.target,
                )
            else:
                step_code = 1
                step_output = _t(
                    self._translator,
                    "runner.update_cache_missing",
                    "[UPDATE-CACHE-ZUSTAND] Quelle und Sicherungsziel fehlen. Keine Änderung durchgeführt: {source} | {target}",
                    source=cache_decision.source,
                    target=cache_decision.target,
                )
            self._step_output_parts.append(step_output)
            self.output.emit(step_output + "\n")
            self._last_code = aggregate_command_exit_code(self._last_code, command, step_code, step_output)
            self.output.emit(f"[Exitcode: {step_code}]\n")
            self._index += 1
            self._start_next()
            return

        try:
            program, args = self._build_program_args(command)
            if guard is not None and not guard.completed:
                guard.note_attempt(command)
        except Exception as exc:
            self.failed.emit(str(exc))
            self.output.emit("[LAUNCH-PREFLIGHT-FAILED] " + str(exc) + "\n")
            self._finish_with_recovery(-1)
            return
        process = QProcess(self)
        process.setProgram(program)
        _set_process_arguments(process, program, args)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        configure_windows_process_isolation(process, enabled=is_windows())
        process.started.connect(lambda p=process, c=command: self._process_started(p, c))
        process.readyReadStandardOutput.connect(lambda p=process: self._read_available_output(p))
        process.readyReadStandardError.connect(lambda p=process: self._read_available_output(p))
        process.errorOccurred.connect(lambda error, p=process, c=command: self._process_error(p, c, error))
        process.finished.connect(
            lambda exit_code, exit_status, p=process, c=command: self._process_finished(p, c, exit_code, exit_status)
        )
        self._process = process
        timer = QTimer(process)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda p=process, c=command: self._start_failed(p, c))
        self._start_timer = timer
        timer.start(self.START_TIMEOUT_MS)
        process.start()

    def _process_started(self, process: QProcess, command: str) -> None:
        if not owns_process(self, process):
            return
        if self._start_timer is not None:
            self._start_timer.stop()
        if self._launch_failed or self._cancel_requested:
            process.kill()
            return
        # ``net.exe`` can buffer its dependency confirmation prompt while its
        # output is redirected through QProcess. Queue the localized affirmative
        # answer immediately so the child can consume it when needed instead of
        # waiting for readyRead, which can arrive too late on real Windows runs.
        payload = update_reset_preemptive_confirmation_payload(
            self.spec.id, command, _windows_ui_locale_name(), self._encoding
        )
        if payload and process.write(payload) > 0:
            self._confirmation_sent = True

    def _start_failed(self, process: QProcess, command: str) -> None:
        if not owns_process(self, process) or self._launch_failed:
            return
        if self._start_timer is not None:
            self._start_timer.stop()
        self._launch_failed = True
        self._last_code = -1
        msg = None
        if not self._cancel_requested:
            msg = _t(self._translator, "runner.start_failed", "Konnte Befehl nicht starten: {command}", command=command)
            self.output.emit(_t(self._translator, "runner.error_prefix", "[FEHLER]") + " " + msg + "\n")
        if process.state() == QProcess.ProcessState.NotRunning:
            self._release_process(process)
            self._finish_with_recovery(-1)
        else:
            # Keep the object alive until finished/error confirms process exit.
            process.kill()
        # A UI error handler may open a nested event loop. Cleanup must already
        # be requested and no process access may follow that notification.
        if msg is not None:
            self.failed.emit(msg)

    def _decode(self, data: QByteArray, *, final: bool = False) -> str:
        return self._decoder.decode(bytes(data), final=final)

    def _clean_output_text(self, text: str) -> str:
        # Nullzeichen und sonstige Steuerzeichen aus Konsolen-/Unicode-Ausgaben
        # entfernen, aber Zeilenumbrueche und Tabs erhalten.
        if not text:
            return ""
        text = text.replace("\x00", "")
        if not text:
            return ""
        # Windows CRLF can be split across QProcess reads. Render it once,
        # while keeping standalone CR progress updates as separate lines.
        previous_cr = self._output_ended_with_cr
        self._output_ended_with_cr = text.endswith("\r")
        if previous_cr and text.startswith("\n"):
            text = text[1:]
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        cleaned = []
        for ch in text:
            code = ord(ch)
            if ch in ("\n", "\t") or code >= 32:
                cleaned.append(ch)
        return "".join(cleaned)

    def _release_process(self, process: QProcess) -> None:
        if owns_process(self, process) and self._start_timer is not None:
            self._start_timer.stop()
            self._start_timer = None
        release_process_object(
            process,
            owner=self,
            attribute="_process",
            released_ids=self._released_process_ids,
        )

    def _emit_available_output(self, process: QProcess, *, final: bool = False) -> None:
        text = self._clean_output_text(self._decode(process.readAllStandardOutput(), final=final))
        if not text:
            return
        self._step_output_parts.append(text)
        self._interaction_tail = (self._interaction_tail + text)[-4096:]
        if not self._confirmation_sent:
            command = self.spec.commands[self._index] if self._index < len(self.spec.commands) else ""
            response = update_reset_confirmation_response(self.spec.id, command, self._interaction_tail)
            if response:
                payload = (response + "\r\n").encode(self._encoding, errors="replace")
                process.write(payload)
                self._confirmation_sent = True
        self.output.emit(text)

    def _read_available_output(self, process: QProcess) -> None:
        if not owns_process(self, process):
            return
        self._emit_available_output(process)

    def _process_error(
        self,
        process: QProcess,
        command: str,
        error: QProcess.ProcessError,
    ) -> None:
        if not owns_process(self, process):
            return
        if error == QProcess.ProcessError.FailedToStart:
            # FailedToStart has no finished signal, including a cancelled start.
            if self._launch_failed:
                self._release_process(process)
                self._finish_with_recovery(-1)
            else:
                self._start_failed(process, command)
            return
        if self._cancel_requested or self._launch_failed:
            return
        detail = process.errorString()
        msg = _t(
            self._translator,
            "runner.process_error",
            "Prozessfehler bei '{command}': {detail}",
            command=command,
            detail=detail,
        )
        self.output.emit(_t(self._translator, "runner.error_prefix", "[FEHLER]") + " " + msg + "\n")
        self.failed.emit(msg)

    def _process_finished(
        self,
        process: QProcess,
        command: str,
        exit_code: int,
        exit_status: QProcess.ExitStatus,
    ) -> None:
        if not owns_process(self, process):
            self._release_process(process)
            return

        # Drain the process that emitted the signal. Never read through
        # self._process here, because a delayed signal must not touch a newer
        # command process.
        self._emit_available_output(process, final=True)
        if self._launch_failed:
            self._release_process(process)
            self._finish_with_recovery(-1)
            return
        step_code = int(exit_code)
        if exit_status == QProcess.ExitStatus.CrashExit:
            self.output.emit(
                _t(self._translator, "runner.error_prefix", "[FEHLER]")
                + " "
                + _t(
                    self._translator,
                    "runner.crashed",
                    "Prozess wurde unerwartet beendet: {command}",
                    command=command,
                )
                + "\n"
            )
            step_code = -1 if exit_code == 0 else int(exit_code)
        step_output = "".join(self._step_output_parts)
        if step_code == 0 and "/restorehealth" in command.casefold():
            from .output_analysis import analyze_command_output
            from .command_catalog import find_command
            result = analyze_command_output(find_command("dism_restorehealth"), step_output, 0, admin_state=True)
            if "DISM success" not in result.matched:
                self.output.emit("[STOP] DISM RestoreHealth: " + result.title + "\n")
                step_code = 1
        if getattr(self, "_audited", False):
            try:
                safety.record(self.spec.id, "step_end", index=self._index, code=step_code, exit_code=exit_code)
            except OSError:
                step_code = -1
        self._last_code = aggregate_command_exit_code(self._last_code, command, step_code, step_output)
        self.output.emit(f"[Exitcode: {step_code}]\n")
        self._release_process(process)
        if self._service_guard is not None and not self._service_guard.completed:
            try:
                self._service_guard.note_result(command, step_code)
            except Exception as exc:
                self.output.emit("[SERVICE-JOURNAL-ERROR] " + str(exc) + "\n")
                self._finish_with_recovery(-1)
                return

        if self._cancel_requested:
            self._finish_with_recovery(-1)
            return

        self._index += 1
        self._start_next()


def _split_shell_execute_command(command: str, translator: Any = None) -> tuple[str, str]:
    """Split the controlled external-tool command into executable and parameters.

    The command strings come from our static command catalog, not from free user
    input. We avoid ``cmd /c start`` here because it produced the broken
    Windows message ``"\" konnte nicht gefunden werden`` on the user's system.
    ``ShellExecuteW`` is the native Windows path for .msc, .exe and control tools.
    """
    normalized = (command or "").strip()
    if not normalized:
        raise RuntimeError(_t(translator, "runner.empty_command", "Leerer Befehl"))

    lower = normalized.lower()

    # Defensive cleanup: older builds/catalogs used cmd/start syntax for GUI tools.
    # ShellExecuteW must receive the real executable, not the cmd.exe "start" wrapper
    # or its optional window title. Handles: start "" calc.exe, start calc.exe.
    if lower.startswith("start "):
        rest = normalized[6:].strip()
        if rest.startswith('""'):
            rest = rest[2:].strip()
        elif rest.startswith('"'):
            end = rest.find('"', 1)
            if end >= 0:
                rest = rest[end + 1 :].strip()
        if rest:
            normalized = rest
            lower = normalized.lower()

    # MMC snap-ins: let Windows open them through file association / MMC.
    if lower.endswith(".msc"):
        return normalized, ""

    known_with_args = {
        "perfmon /rel": ("perfmon.exe", "/rel"),
        "control admintools": ("control.exe", "admintools"),
        "control appwiz.cpl": ("control.exe", "appwiz.cpl"),
        "shutdown /r /o /f /t 0": ("shutdown.exe", "/r /o /f /t 0"),
        "shutdown /r /t 0": ("shutdown.exe", "/r /t 0"),
    }
    if lower in known_with_args:
        return known_with_args[lower]

    known_no_args = {
        "wsreset": "wsreset.exe",
        "wsreset.exe": "wsreset.exe",
        "rstrui": "rstrui.exe",
        "rstrui.exe": "rstrui.exe",
        "mdsched": "mdsched.exe",
        "mdsched.exe": "mdsched.exe",
        "systemreset": "systemreset.exe",
        "systemreset.exe": "systemreset.exe",
        "calc": "calc.exe",
        "calc.exe": "calc.exe",
        "notepad": "notepad.exe",
        "notepad.exe": "notepad.exe",
        "winver": "winver.exe",
        "winver.exe": "winver.exe",
        "taskmgr": "taskmgr.exe",
        "taskmgr.exe": "taskmgr.exe",
        "regedit": "regedit.exe",
        "regedit.exe": "regedit.exe",
        "cleanmgr": "cleanmgr.exe",
        "cleanmgr.exe": "cleanmgr.exe",
        "control": "control.exe",
        "control.exe": "control.exe",
        "msinfo32": "msinfo32.exe",
        "msinfo32.exe": "msinfo32.exe",
        "systempropertiesadvanced": "SystemPropertiesAdvanced.exe",
        "systempropertiesadvanced.exe": "SystemPropertiesAdvanced.exe",
    }
    if lower in known_no_args:
        return known_no_args[lower], ""

    # Defensive fallback for future catalog entries: first token as executable,
    # rest as parameter string. No shell, no start wrapper.
    if " " in normalized:
        exe, params = normalized.split(" ", 1)
        return exe, params
    return normalized, ""


def launch_external_command(command: str, translator: Any = None) -> None:
    """Launch Windows GUI/system tools using the most reliable native path.

    The app's menu already used the native Windows path successfully. For the
    table's Ausführen button we keep the same idea, but make it more robust:
    - .msc snap-ins go through mmc.exe
    - simple GUI .exe tools can be spawned directly
    - ms-settings:/ms-screenclip: URIs go through ShellExecuteW
    - everything else falls back to ShellExecuteW
    """
    if not is_windows():
        return

    normalized = (command or "").strip()
    lower = normalized.lower()

    # URI based Windows shell tools, for example Windows settings or delayed
    # Snipping Tool capture: ms-screenclip:?delayInSeconds=10
    if lower.startswith(("ms-settings:", "ms-screenclip:")):
        result = ctypes.windll.shell32.ShellExecuteW(None, "open", normalized, None, None, 1)
        if int(result) <= 32:
            raise OSError(
                _t(
                    translator,
                    "runner.windows_tool_start_failed_code",
                    "Windows-Werkzeug konnte nicht gestartet werden: {command} (ShellExecute-Code {code})",
                    command=command,
                    code=int(result),
                )
            )
        return

    executable, params = _split_shell_execute_command(normalized, translator=translator)
    exe_low = executable.lower()

    try:
        # MMC snap-ins are most reliable when called through mmc.exe.
        if exe_low.endswith(".msc"):
            subprocess.Popen(["mmc.exe", executable], shell=False)
            return

        # Known no-argument GUI tools. This avoids brittle cmd/start quoting and
        # also avoids waiting for a console process.
        if not params and exe_low in {
            "calc.exe",
            "notepad.exe",
            "winver.exe",
            "taskmgr.exe",
            "regedit.exe",
            "msinfo32.exe",
            "perfmon.exe",
            "mdsched.exe",
            "rstrui.exe",
            "wsreset.exe",
            "cleanmgr.exe",
        }:
            subprocess.Popen([executable], shell=False)
            return

        if exe_low == "perfmon.exe" and params:
            subprocess.Popen([executable, *params.split()], shell=False)
            return
    except Exception:
        # If Popen fails, still try ShellExecuteW below.
        _note_fallback()

    result = ctypes.windll.shell32.ShellExecuteW(None, "open", executable, params or None, None, 1)
    if int(result) <= 32:
        raise OSError(
            _t(
                translator,
                "runner.windows_tool_start_failed_code",
                "Windows-Werkzeug konnte nicht gestartet werden: {command} (ShellExecute-Code {code})",
                command=command,
                code=int(result),
            )
        )


def open_terminal(command: str, shell: str = "cmd", translator: Any = None) -> None:
    if not is_windows():
        return
    if shell == "external":
        launch_external_command(command, translator=translator)
    elif shell == "powershell":
        subprocess.Popen(
            ["powershell.exe", "-NoExit", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], shell=False
        )
    else:
        # A raw Windows command line also avoids Python's CRT quote escaping.
        subprocess.Popen(f'cmd.exe /d /s /k "{command}"', shell=False)


def open_source_terminal(spec: CommandSpec, command: str, translator: Any = None) -> None:
    """Launch selected source arguments without cmd.exe interpolation."""
    if not is_windows():
        return
    try:
        args = source_arguments(spec, command)
    except SourceError as exc:
        raise ValueError(_t(translator, "repair_source." + exc.key, "Die Reparaturquelle ist nicht mehr verfügbar. Bitte erneut prüfen.")) from exc
    if args is None:
        open_terminal(command, spec.shell, translator=translator)
        return
    import base64
    script = terminal_script(system_tool("dism"), args)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.Popen([system_tool("powershell"), "-NoExit", "-NoProfile", "-EncodedCommand", encoded], shell=False)
