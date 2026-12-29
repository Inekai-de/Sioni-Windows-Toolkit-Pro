from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from .app_info import APP_VERSION_NUMBER
from .runtime_paths import asset_dir


@lru_cache(maxsize=1)
def load_runtime_audit_manifest() -> dict[str, Any]:
    """Load the build-time audit contract bundled with onefile resources."""
    path = asset_dir() / "runtime_audit_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError("runtime audit manifest must be a JSON object")
    if int(data.get("schema_version", 0)) != 1:
        raise ValueError("unsupported runtime audit manifest schema")
    if str(data.get("app_version", "")) != APP_VERSION_NUMBER:
        raise ValueError("runtime audit manifest version does not match the app")
    return data


def manifest_string_list(key: str) -> list[str]:
    data = load_runtime_audit_manifest().get(key, [])
    if not isinstance(data, list) or not all(isinstance(value, str) for value in data):
        raise TypeError(f"runtime audit manifest field {key!r} must be a string list")
    return list(data)


def synthetic_main_window_source() -> str:
    """Return valid Python source carrying the build-validated runtime markers."""
    ids = manifest_string_list("beginner_command_ids")
    tokens = manifest_string_list("main_window_tokens")
    quoted_ids = ",\n    ".join(repr(value) for value in ids)
    marker_lines = "\n".join(f"# {token}" for token in tokens)
    return f"BEGINNER_COMMAND_IDS = {{\n    {quoted_ids}\n}}\n{marker_lines}\n"


def synthetic_help_source() -> str:
    """Return text carrying build-validated manual coverage markers."""
    return "\n".join(manifest_string_list("help_tokens"))
