"""Local report inventory; no broad profile scan or interpretation of report contents."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .settings_store import read_json_object, update_json_object

SUFFIXES = {'.html', '.htm', '.txt', '.json', '.csv', '.xml', '.zip', '.pdf', '.evtx'}
REPORT_FOLDERS = ('reparaturberichte', 'verlauf_berichte', 'powercfg', 'dxdiag_reports',
                  'diagnose_history', 'diagnosepakete', 'windows_fehleranalyse',
                  'geraete_treiberberichte', 'stability_reports', 'eventlog_backup',
                  'eventlog_backup_clear')


@dataclass(frozen=True)
class ReportEntry:
    path: Path
    size: int
    modified: float

    @property
    def kind(self):
        return self.path.suffix.removeprefix('.').upper()


def _data_root(root):
    if root is not None:
        return Path(root)
    from .app_info import DATA_DIR
    return DATA_DIR


def register_reports(paths, *, root=None):
    """Remember known exports; relative paths survive moving a portable folder."""
    root = _data_root(root).resolve()
    index = root / 'report_index.json'
    saved = read_json_object(index).get('paths', [])
    saved = [v for v in saved if isinstance(v, dict)] if isinstance(saved, list) else []
    for value in paths:
        path = Path(value)
        if not path.is_absolute() or path.suffix.lower() not in SUFFIXES or not path.is_file():
            continue
        path = path.resolve()
        try:
            item = {'relative': path.relative_to(root).as_posix()}
        except ValueError:
            item = {'absolute': str(path)}
        if item in saved:
            saved.remove(item)
        saved.append(item)
    update_json_object(index, {'schema': 1, 'paths': saved[-10000:]})


def inventory_reports(root=None, *, cancelled=lambda: False):
    root = _data_root(root).resolve()
    found = {}

    def add(path):
        try:
            if path.is_symlink() or path.suffix.lower() not in SUFFIXES:
                return
            stat = path.stat()
            if path.is_file():
                resolved = path.resolve()
                found[os.path.normcase(str(resolved))] = ReportEntry(resolved, stat.st_size, stat.st_mtime)
        except (OSError, ValueError):
            return

    index = read_json_object(root / 'report_index.json').get('paths', [])
    if isinstance(index, list):
        for item in index[-10000:]:
            if cancelled():
                return ()
            if not isinstance(item, dict):
                continue
            relative = item.get('relative')
            absolute = item.get('absolute')
            if isinstance(relative, str):
                path = root / relative
                try:
                    if not path.resolve().is_relative_to(root):
                        continue
                except (OSError, ValueError):
                    continue
                add(path)
            elif isinstance(absolute, str) and Path(absolute).is_absolute():
                add(Path(absolute))

    # Only the application's known report folders, never configuration or updater caches.
    for name in REPORT_FOLDERS:
        directory = root / name
        if directory.is_symlink():
            continue
        for current, dirs, files in os.walk(directory, followlinks=False):
            if cancelled():
                return ()
            dirs[:] = [d for d in dirs if not (Path(current) / d).is_symlink()]
            for filename in files:
                if cancelled():
                    return ()
                add(Path(current) / filename)
    return tuple(sorted(found.values(), key=lambda item: (item.modified, str(item.path)), reverse=True))
