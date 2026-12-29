from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

from .admin_tools import is_windows


@dataclass(frozen=True)
class QuickHelperResult:
    success: bool
    message: str
    error_code: int = 0


# Win32 INPUT constants. SendInput is the documented API for synthesizing a
# complete keystroke sequence. The graphics recovery shortcut itself is a
# Windows system shortcut, not a vendor command, so no AMD/NVIDIA/Intel branch
# is required here.
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_VK_LWIN = 0x5B
_VK_CONTROL = 0x11
_VK_SHIFT = 0x10
_VK_B = 0x42

_ULONG_PTR = wintypes.WPARAM


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    )


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", _ULONG_PTR),
    )


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class _INPUTUNION(ctypes.Union):
    _fields_ = (
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    )


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = (("type", wintypes.DWORD), ("u", _INPUTUNION))


def _keyboard_input(vk: int, *, key_up: bool = False) -> _INPUT:
    item = _INPUT()
    item.type = _INPUT_KEYBOARD
    item.ki = _KEYBDINPUT(
        wVk=vk,
        wScan=0,
        dwFlags=_KEYEVENTF_KEYUP if key_up else 0,
        time=0,
        dwExtraInfo=0,
    )
    return item


def graphics_reset_input_sequence() -> tuple[_INPUT, ...]:
    """Return Win+Ctrl+Shift+B as one uninterrupted SendInput sequence."""
    return (
        _keyboard_input(_VK_LWIN),
        _keyboard_input(_VK_CONTROL),
        _keyboard_input(_VK_SHIFT),
        _keyboard_input(_VK_B),
        _keyboard_input(_VK_B, key_up=True),
        _keyboard_input(_VK_SHIFT, key_up=True),
        _keyboard_input(_VK_CONTROL, key_up=True),
        _keyboard_input(_VK_LWIN, key_up=True),
    )


def trigger_graphics_recovery_shortcut() -> QuickHelperResult:
    """Trigger the Windows Win+Ctrl+Shift+B graphics/display recovery shortcut.

    This intentionally does not restart a vendor service or manipulate a GPU
    device. It sends the same documented Windows shortcut the user could press
    on the keyboard. That keeps the helper vendor-neutral and narrowly scoped.
    """
    if not is_windows():
        return QuickHelperResult(False, "Diese Soforthilfe ist nur unter Windows verfügbar.")

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        send_input = user32.SendInput
        send_input.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
        send_input.restype = wintypes.UINT

        sequence = graphics_reset_input_sequence()
        array_type = _INPUT * len(sequence)
        array = array_type(*sequence)
        ctypes.set_last_error(0)
        sent = int(send_input(len(sequence), array, ctypes.sizeof(_INPUT)))
        if sent == len(sequence):
            return QuickHelperResult(
                True,
                "Windows-Grafik-/Displaywiederherstellung wurde über Win+Ctrl+Shift+B ausgelöst.",
            )
        error_code = int(ctypes.get_last_error())
        return QuickHelperResult(
            False,
            f"Windows hat nur {sent} von {len(sequence)} Tastaturereignissen angenommen.",
            error_code,
        )
    except Exception as exc:
        return QuickHelperResult(False, f"Grafik-/Displaywiederherstellung konnte nicht ausgelöst werden: {exc}")
