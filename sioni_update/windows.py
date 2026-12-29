"""Windows hand-off. Never terminate the host app or elevate a portable helper."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from .client import Config, UpdateClient
from .protocol import UpdateError, write_json


def is_elevated() -> bool:
    return os.name == "nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())


class InstallerStartError(UpdateError):
    def __init__(self, shell_code: int, windows_error: int):
        self.shell_code = shell_code
        self.windows_error = windows_error
        self.cancelled = windows_error == 1223
        super().__init__(f"Installer could not be started (ShellExecute={shell_code}, WinError={windows_error})")


def handoff(config: Config, release: dict, package: Path, executable: Path) -> bool:
    if os.name != "nt" or not getattr(sys, "frozen", False):
        raise UpdateError("Installation is available in the built Windows app")
    if config.kind == "installer":
        # Let Inno request elevation itself so it can relaunch as the original user.
        # The old app stays open until Setup is elevated and ready to replace it.
        shell_execute = ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteW
        shell_execute.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_int,
        ]
        shell_execute.restype = ctypes.c_void_p
        package = package.resolve(strict=True)
        ctypes.set_last_error(0)
        options = subprocess.list2cmdline([
            "/SILENT", "/NORESTART", "/SWTUPDATE=1", f"/DIR={executable.resolve().parent}",
        ])
        result = shell_execute(None, "open", str(package), options, str(package.parent), 1) or 0
        windows_error = ctypes.get_last_error()
        if result <= 32:
            raise InstallerStartError(int(result), windows_error)
        return True
    if is_elevated():
        raise UpdateError(
            "Please restart the app without administrator rights before updating"
        )
    # A onefile copy contains the bundled trust root and helper entry point.
    folder = config.cache_dir / "helpers" / uuid.uuid4().hex
    folder.mkdir(parents=True)
    helper = folder / "SioniUpdateHelper.exe"
    shutil.copyfile(executable, helper)
    job = folder / "job.json"
    write_json(
        job,
        {
            "schema": 1,
            "pid": os.getpid(),
            "executable": str(executable.resolve()),
            "package": str(package.resolve()),
            "release": release,
        },
    )
    subprocess.Popen(
        [str(helper), "--sioni-apply-portable", str(job)],
        cwd=folder,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )
    return False


def replace_portable(
    executable: Path, package: Path, expected_hash: str, *, replace=os.replace
) -> Path:
    """Backup a single EXE and restore it if the replacement fails. Never touch Data/."""
    from .protocol import sha256_file

    if (
        executable.is_symlink()
        or package.is_symlink()
        or not executable.is_file()
        or not package.is_file()
    ):
        raise UpdateError("Invalid portable paths")
    if executable.suffix.lower() != ".exe" or executable.resolve() == package.resolve():
        raise UpdateError("Invalid executable")
    if sha256_file(package) != expected_hash:
        raise UpdateError("Portable update hash mismatch")
    temporary = executable.with_name(executable.name + ".update-" + uuid.uuid4().hex)
    backup = executable.with_name(
        executable.name + ".previous-" + uuid.uuid4().hex + ".bak"
    )
    try:
        shutil.copyfile(package, temporary)
        if sha256_file(temporary) != expected_hash:
            raise UpdateError("Portable update copy failed")
        shutil.copyfile(executable, backup)
        if sha256_file(backup) != sha256_file(executable):
            raise UpdateError("Portable backup failed")
        try:
            replace(temporary, executable)
        except OSError:
            # replace is atomic; if it failed, the old EXE normally still exists.
            if not executable.exists():
                shutil.copyfile(backup, executable)
            raise
        return backup
    finally:
        temporary.unlink(missing_ok=True)


def helper_main(job_path: Path, config_loader) -> int:
    try:
        if os.name != "nt" or is_elevated() or job_path.stat().st_size > 128000:
            raise UpdateError("Portable helper must run without administrator rights")
        job = json.loads(job_path.read_text(encoding="utf-8"))
        if job.get("schema") != 1 or type(job.get("pid")) is not int or job["pid"] <= 0:
            raise UpdateError("Invalid helper job")
        executable = Path(job["executable"])
        package = Path(job["package"])
        if (
            not executable.is_absolute()
            or not package.is_absolute()
            or executable.resolve() == Path(sys.executable).resolve()
        ):
            raise UpdateError("Invalid helper path")
        config = config_loader()
        if config.kind != "portable":
            raise UpdateError("Wrong update mode")
        # Keep a handle to the original process, avoiding PID reuse during the wait.
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x00100000, False, job["pid"])
        if handle:
            try:
                if kernel.WaitForSingleObject(handle, 120000) != 0:
                    raise UpdateError(
                        "App did not close in time; original EXE was preserved"
                    )
            finally:
                kernel.CloseHandle(handle)
        elif ctypes.get_last_error() != 87:
            raise UpdateError("Cannot verify whether the app has closed")
        UpdateClient(config).verify_for_install(job["release"], package)
        replace_portable(executable, package, job["release"]["sha256"])
        subprocess.Popen([str(executable)], cwd=executable.parent, close_fds=True)
        return 0
    except Exception as exc:
        # The helper has no console. Keep the old app usable and report visibly.
        ctypes.windll.user32.MessageBoxW(
            None,
            "Das portable Update konnte nicht abgeschlossen werden.\n"
            "Bitte die App erneut öffnen. Die bisherige EXE oder ihre Sicherung ist erhalten.\n\n"
            + str(exc),
            "Sioni Update",
            0x10,
        )
        return 1
