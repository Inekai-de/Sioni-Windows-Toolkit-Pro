"""Trusted paths for the new read-only and service-recovery operations."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path


def system_tool(name: str) -> str:
    allowed = {'powershell': ('WindowsPowerShell', 'v1.0', 'powershell.exe'),
               'net': ('net.exe',), 'cmd': ('cmd.exe',), 'dism': ('Dism.exe',), 'sfc': ('sfc.exe',),
               'shutdown': ('shutdown.exe',)}
    if name not in allowed:
        raise ValueError('Unsupported system executable')
    if os.name != 'nt':
        raise OSError('Windows is required')
    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise OSError('GetSystemDirectoryW failed')
    path = Path(buffer.value).joinpath(*allowed[name])
    if not path.is_absolute() or not path.is_file():
        raise FileNotFoundError(f'Windows executable not found: {path}')
    return str(path)
