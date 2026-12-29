from __future__ import annotations

import sys
import traceback
from datetime import datetime
from pathlib import Path


def _write_fatal_startup_log(exc: BaseException) -> Path | None:
    """Write a startup crash log before the GUI exists.

    This is intentionally independent from the normal app logger. If imports or
    Qt initialization fail, the user still gets a concrete diagnostic file.
    """
    candidates: list[Path] = []
    try:
        from app.storage_profiles import resolve_storage_selection

        candidates.append(resolve_storage_selection().data_dir / "logs")
    except Exception:
        # The storage module itself may be the failed import; retain recovery paths.
        pass
    try:
        import os
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            candidates.append(Path(local_appdata) / "Sioni" / "Windows Toolkit Pro" / "logs")
    except Exception:
        pass
    candidates.append(Path.cwd())

    content = (
        "Sioni Windows Toolkit Pro - Startfehler\n"
        f"Zeit: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    )

    for folder in candidates:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"startup_crash_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
            path.write_text(content, encoding="utf-8")
            return path
        except Exception:
            continue
    return None


def _show_startup_error(path: Path | None, exc: BaseException) -> None:
    try:
        import ctypes

        detail = f"Die App konnte nicht starten.\n\nFehler: {exc}"
        if path:
            detail += f"\n\nDiagnose wurde gespeichert unter:\n{path}"
        ctypes.windll.user32.MessageBoxW(None, detail, "Sioni Windows Toolkit Pro - Startfehler", 0x10)
    except Exception:
        pass


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--sioni-apply-portable":
        from app.app_update import run_portable_helper
        raise SystemExit(run_portable_helper(Path(sys.argv[2])))
    if sys.argv[1:] == ["--sioni-acceptance-probe"]:
        from app.acceptance_probe import run_probe
        raise SystemExit(run_probe())
    try:
        from app.main_window import main

        main()
    except SystemExit as exc:
        # Normal app shutdown raises SystemExit(0) because app.main_window.main()
        # intentionally calls sys.exit(app.exec()). v0.1.7 caught that via
        # BaseException and displayed a false "Startfehler" dialog on close.
        # Only non-zero SystemExit is treated as a fatal startup/runtime exit.
        code = exc.code
        if code in (0, None):
            raise
        log_path = _write_fatal_startup_log(exc)
        _show_startup_error(log_path, exc)
        raise
    except BaseException as exc:
        log_path = _write_fatal_startup_log(exc)
        _show_startup_error(log_path, exc)
        sys.exit(1)
