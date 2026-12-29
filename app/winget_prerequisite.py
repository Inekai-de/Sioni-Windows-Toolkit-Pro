"""Resolve WinGet before asking the user about commands that cannot run."""
import shutil

WINGET_COMMAND_IDS = frozenset({'winget_list', 'winget_upgrade_all'})


def winget_executable():
    # PATH and the current Windows App Execution Alias are authoritative.
    # Do not start PowerShell or WinGet just to find the executable.
    return shutil.which('winget.exe') or shutil.which('winget')
