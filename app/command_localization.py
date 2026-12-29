from __future__ import annotations

from .recovery_log import note as _note_fallback
from typing import Any

from .command_catalog import CommandSpec


def _translator_text(translator: Any | None, key: str, default: str, **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return translator.text(key, default, **values)
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def localized_command_title(spec: CommandSpec, translator: Any | None = None) -> str:
    return _translator_text(translator, f"command.{spec.id}.title", spec.title)


def localized_command_short(spec: CommandSpec, translator: Any | None = None) -> str:
    return _translator_text(translator, f"command.{spec.id}.short", spec.short)


def localized_command_runtime(spec: CommandSpec, translator: Any | None = None) -> str:
    return _translator_text(translator, f"command.runtime.{spec.estimated_time}", spec.estimated_time)



def localized_command_description(spec: CommandSpec, translator: Any | None = None) -> str:
    return _translator_text(translator, f"command.{spec.id}.description", spec.description)


def localized_command_when_to_use(spec: CommandSpec, translator: Any | None = None) -> str:
    return _translator_text(translator, f"command.{spec.id}.when_to_use", spec.when_to_use)
