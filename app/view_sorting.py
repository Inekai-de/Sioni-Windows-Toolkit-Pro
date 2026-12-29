"""Typed, persistent view sorting. No Qt dependency and no history format change."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from pathlib import Path
from collections.abc import Callable, Iterable
from typing import Any

from .settings_store import read_json_object, update_json_object

KINDS = frozenset({'text', 'number', 'timestamp', 'size', 'duration'})


def natural_key(value: object) -> tuple:
    if isinstance(value, (int, float)) and math.isfinite(value):
        return ((0, value),)
    return tuple((0, int(p)) if p.isdecimal() else (1, p)
                 for p in re.split(r'(\d+)', str(value or '').strip().casefold()) if p)


def typed_value(value: object, kind: str = 'text') -> object:
    """Convert only declared columns. Invalid/absent data never becomes a zero."""
    if kind not in KINDS:
        raise ValueError(f'Unknown sort type: {kind}')
    if kind == 'text':
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value if math.isfinite(value) else '—'
    text = str(value or '').strip()
    if not text or text in ('—', '–', '-', 'N/A'):
        return '—'
    if kind == 'timestamp':
        try:
            stamp = datetime.fromisoformat(text.replace('Z', '+00:00'))
        except ValueError:
            stamp = None
            for fmt in ('%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M', '%d.%m.%Y', '%Y-%m-%d'):
                try:
                    stamp = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    pass
        if stamp is not None:
            return stamp.replace(tzinfo=timezone.utc).timestamp() if stamp.tzinfo is None else stamp.timestamp()
        return text
    if kind == 'duration' and re.fullmatch(r'\d+:\d{2}(?::\d{2})?', text):
        parts = [int(x) for x in text.split(':')]
        if all(x < 60 for x in parts[1:]):
            return sum(x * 60 ** i for i, x in enumerate(reversed(parts)))
    if kind == 'duration':
        units = {'ms': .001, 's': 1, 'sec': 1, 'min': 60, 'm': 60, 'h': 3600, 'd': 86400}
        matches = list(re.finditer(r'([+-]?\d+(?:[.,]\d+)?)\s*(ms|sec|min|s|m|h|d)\b', text, re.I))
        remainder = re.sub(r'([+-]?\d+(?:[.,]\d+)?)\s*(ms|sec|min|s|m|h|d)\b', '', text, flags=re.I).strip()
        if matches and not remainder:
            return sum(float(m[1].replace(',', '.')) * units[m[2].casefold()] for m in matches)
    match = re.fullmatch(r'([+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+))\s*(%|[KMGTPE]?i?B|ms|s|min|h)?', text, re.I)
    if match:
        number = float(match[1].replace(',', '.'))
        unit = (match[2] or '').casefold()
        if kind == 'number' and unit in ('', '%'):
            return number
        if kind == 'size':
            if unit in ('', 'b'):
                return number
            if unit[-1:] == 'b' and unit[0] in 'kmgtpe':
                base = 1024 if 'i' in unit else 1000
                return number * base ** ('kmgtpe'.index(unit[0]) + 1)
        if kind == 'duration' and unit in ('', 'ms', 's', 'min', 'h'):
            return number * {'': 1, 'ms': .001, 's': 1, 'min': 60, 'h': 3600}[unit]
    return text


def typed_key(value: object, kind: str = 'text') -> tuple:
    return natural_key(typed_value(value, kind))


def _settings_key(view_id: str) -> str:
    if not re.fullmatch(r'[a-z][a-z0-9_.-]{0,95}', view_id):
        raise ValueError('Invalid stable view ID')
    return 'view_sort.' + view_id


def load_sort_state(path: Path, view_id: str, columns: int) -> tuple[int, bool] | None:
    data = read_json_object(path).get(_settings_key(view_id))
    if not isinstance(data, dict) or data.get('schema') != 1:
        return None
    column, descending = data.get('column'), data.get('descending')
    if type(column) is not int or not 0 <= column < columns or type(descending) is not bool:
        return None
    return column, descending


def save_sort_state(path: Path, view_id: str, column: int, descending: bool) -> None:
    if type(column) is not int or column < 0 or type(descending) is not bool:
        raise ValueError('Invalid sort state')
    update_json_object(path, {_settings_key(view_id): {'schema': 1, 'column': column, 'descending': descending}})


def sorted_page(records: Iterable[Any], *, key: Callable[[Any], object], kind: str = 'text',
                descending: bool = False, page: int = 0, page_size: int = 50) -> list[Any]:
    """Sort the entire filtered dataset before pagination; preserve equal-key order."""
    if page < 0 or page_size < 1:
        raise ValueError('Invalid pagination')
    ordered = sorted(records, key=lambda row: typed_key(key(row), kind), reverse=descending)
    start = page * page_size
    return ordered[start:start + page_size]
