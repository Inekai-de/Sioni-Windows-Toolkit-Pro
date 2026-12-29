"""Portable user preferences, excluding storage routing, reports and update trust."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .atomic_io import atomic_write_json
from .settings_store import read_json_object, update_json_object
from .comfort import clean_ids
from sioni_update.preferences import PreferencesStore

BOOL_KEYS = {'restore_points_auto', 'restore_points_prompt_when_auto_off', 'filter_only_compatible',
             'filter_include_winre', 'startup_log_lines', 'progress_visible', 'history_enabled',
             'auto_report_after_command', 'output_collapsed', 'advanced_maintenance_enabled'}
ENUMS = {'surface_mode': {'classic', 'tiles'},
         'theme': {'light', 'light_elegant', 'dark', 'dark_gray'},
         'language': {'de', 'en', 'fr', 'es', 'it', 'pt'},
         'ui_mode': {'beginner', 'expert'}, 'command_order_mode': {'recommended', 'columns'}}


def validate_settings(data):
    if not isinstance(data, dict):
        raise ValueError('Invalid settings object')
    result = {}
    for key, value in data.items():
        if key in BOOL_KEYS:
            if type(value) is not bool:
                raise ValueError('Invalid boolean preference: ' + key)
            result[key] = value
        elif key in ENUMS:
            if not isinstance(value, str) or value not in ENUMS[key]:
                raise ValueError('Invalid preference: ' + key)
            result[key] = value
        elif key in {'command_favorites', 'command_recent'}:
            if not isinstance(value, list) or len(value) > 1000 or not all(isinstance(v, str) for v in value):
                raise ValueError('Invalid command list')
            result[key] = clean_ids(value)
        elif key == 'window_layout':
            if not isinstance(value, dict):
                raise ValueError('Invalid window layout')
            layout = {}
            for name in ('horizontal', 'vertical'):
                sizes = value.get(name)
                if isinstance(sizes, list) and 2 <= len(sizes) <= 3 and all(type(v) is int and 0 <= v <= 50000 for v in sizes):
                    layout[name] = sizes
            if type(value.get('compact')) is bool:
                layout['compact'] = value['compact']
            geometry = value.get('geometry')
            if isinstance(geometry, str) and len(geometry) < 8192 and geometry.isascii():
                layout['geometry'] = geometry
                default_width = value.get('default_width')
                if type(default_width) is int and 0 < default_width <= 50000:
                    layout['default_width'] = default_width
            result[key] = layout
    return result


def export_preferences(path, *, settings_file, update_dir):
    from .app_info import APP_VERSION_NUMBER
    data = validate_settings(read_json_object(Path(settings_file)))
    automatic = PreferencesStore(Path(update_dir)).read().get('automatic', True)
    payload = {'schema': 1, 'app_id': 'sioni-windows-toolkit-pro', 'version': APP_VERSION_NUMBER,
               'created_at': datetime.now(timezone.utc).isoformat(), 'settings': data,
               'automatic_updates': automatic is True}
    atomic_write_json(Path(path), payload)
    return payload


def read_preferences(path):
    path = Path(path)
    if path.stat().st_size > 262144:
        raise ValueError('Settings backup too large')
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError('Duplicate setting')
            result[key] = value
        return result
    raw = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=pairs)
    if not isinstance(raw, dict) or raw.get('schema') != 1 or raw.get('app_id') != 'sioni-windows-toolkit-pro':
        raise ValueError('Not a Sioni Windows Toolkit Pro settings backup')
    if type(raw.get('automatic_updates')) is not bool:
        raise ValueError('Invalid automatic update preference')
    return {'settings': validate_settings(raw.get('settings')), 'automatic_updates': raw['automatic_updates']}


def restore_preferences(payload, *, settings_file, update_dir):
    settings = validate_settings(payload['settings'])
    if type(payload.get('automatic_updates')) is not bool:
        raise ValueError('Invalid automatic update preference')
    settings_file = Path(settings_file)
    current = read_json_object(settings_file)
    updater = PreferencesStore(Path(update_dir))
    old_updates = updater.read()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = settings_file.parent / 'settings_backups' / f'before_import_{stamp}.json'
    atomic_write_json(backup, {'settings': current, 'automatic_updates': old_updates.get('automatic', True) is True,
                            'schema': 1, 'app_id': 'sioni-windows-toolkit-pro'})
    # Cache and trust metadata are never imported from a settings backup.
    updater.save({'automatic': payload['automatic_updates']})
    try:
        update_json_object(settings_file, settings)
    except (OSError, ValueError):
        updater.save({'automatic': old_updates.get('automatic', True) is True})
        raise
    return backup
