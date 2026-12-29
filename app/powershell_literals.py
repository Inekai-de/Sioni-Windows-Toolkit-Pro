"""PowerShell data literals, including the smart quotes its parser recognizes."""
from __future__ import annotations


def single_quoted(value: object) -> str:
    """Preserve data verbatim; never let ASCII or typographic quotes end it."""
    return "'" + ''.join(char * 2 if char in "'\u2018\u2019" else char for char in str(value)) + "'"
