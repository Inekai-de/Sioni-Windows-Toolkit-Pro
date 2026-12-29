from __future__ import annotations

import contextlib
import json
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from types import MappingProxyType
from typing import Mapping

from .app_info import (
    APP_COPYRIGHT,
    APP_NAME,
    APP_SHORT_NAME,
    APP_VERSION,
    APP_VERSION_NUMBER,
    APP_RELEASE_STAGE,
    APP_WINDOW_TITLE,
)
from .runtime_paths import locales_dir
from .settings_store import read_json_object, update_json_object

LOCALES_DIR = locales_dir()
DEFAULT_LANGUAGE = "de"

SUPPORTED_LANGUAGES: dict[str, str] = {
    "de": "Deutsch",
    "en": "English",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
}


_CATALOG_CACHE_MAX_ENTRIES = 16
_CATALOG_CACHE_LOCK = RLock()
_CATALOG_CACHE: OrderedDict[Path, tuple[tuple[int, int], Mapping[str, str]]] = OrderedDict()


def _catalog_signature(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _load_catalog_cached(language: str) -> Mapping[str, str]:
    path = (LOCALES_DIR / f"{normalize_language(language)}.json").resolve()
    signature = _catalog_signature(path)
    if signature is None:
        return MappingProxyType({})

    with _CATALOG_CACHE_LOCK:
        cached = _CATALOG_CACHE.get(path)
        if cached is not None and cached[0] == signature:
            _CATALOG_CACHE.move_to_end(path)
            return cached[1]

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            _CATALOG_CACHE.pop(path, None)
            return MappingProxyType({})
        if not isinstance(data, dict):
            _CATALOG_CACHE.pop(path, None)
            return MappingProxyType({})

        catalog = MappingProxyType({str(key): str(value) for key, value in data.items()})
        _CATALOG_CACHE[path] = (signature, catalog)
        _CATALOG_CACHE.move_to_end(path)
        while len(_CATALOG_CACHE) > _CATALOG_CACHE_MAX_ENTRIES:
            _CATALOG_CACHE.popitem(last=False)
        return catalog


def clear_catalog_cache() -> None:
    """Clear process-local translation catalogs, primarily for tests and live development."""

    with _CATALOG_CACHE_LOCK:
        _CATALOG_CACHE.clear()


def normalize_language(code: object) -> str:
    value = str(code or "").strip().lower().replace("_", "-")
    if not value:
        return DEFAULT_LANGUAGE
    short = value.split("-", 1)[0]
    return short if short in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def load_language_setting(settings_file: Path) -> str:
    data = read_json_object(settings_file)
    return normalize_language(data.get("language", DEFAULT_LANGUAGE))


def save_language_setting(settings_file: Path, language: str) -> None:
    with contextlib.suppress(OSError):
        update_json_object(
            settings_file,
            {
                "language": normalize_language(language),
                "language_catalog_generation": "1.6.1_final",
            },
        )


@dataclass(frozen=True)
class LocaleCatalogReport:
    language: str
    display_name: str
    exists: bool
    keys: int
    missing_from_german: int
    extra_keys: int
    empty_values: int
    placeholder_values: int
    identical_to_german: int
    detail: str


class Translator:
    def __init__(self, language: str = DEFAULT_LANGUAGE):
        self.language = normalize_language(language)
        self._fallback = self._load_catalog(DEFAULT_LANGUAGE)
        self._catalog = self._load_catalog(self.language)

    def _load_catalog(self, language: str) -> Mapping[str, str]:
        return _load_catalog_cached(language)

    def text(self, key: str, default: str = "", **values: object) -> str:
        raw = self._catalog.get(key) or self._fallback.get(key) or default or key
        if "{" not in raw and "}" not in raw:
            return raw
        metadata: dict[str, object] = {
            "app": APP_NAME,
            "version": APP_VERSION,
            "version_number": APP_VERSION_NUMBER,
            "release_stage": APP_RELEASE_STAGE,
            "short_name": APP_SHORT_NAME,
            "window_title": APP_WINDOW_TITLE,
            "copyright": APP_COPYRIGHT.replace("Chris Dimperl", "Inekai"),
        }
        metadata.update(values)
        try:
            return raw.format(**metadata)
        except (KeyError, IndexError, ValueError):
            return raw


def translation_reports() -> list[LocaleCatalogReport]:
    german = _safe_catalog(DEFAULT_LANGUAGE)
    german_keys = set(german.keys())
    reports: list[LocaleCatalogReport] = []
    placeholder_tokens = ("TODO", "TBD", "TRANSLATE", "ÜBERSETZEN", "???", "***")
    safe_identical_values = {
        "",
        "OK",
        "CPU",
        "RAM",
        "GPU",
        "VRAM",
        "JSON",
        "CSV",
        "CMD",
        "SFC",
        "DISM",
        "PowerShell",
        "Windows",
        "Sioni",
        "HTTP",
        "HTTPS",
        "DNS",
        "DHCP",
        "USB",
        "WMI",
        "CIM",
        "DirectX",
        "ZIP",
        "EVTX",
        "NTFS",
        "TEMP",
        "App",
        "Pro",
        "Start",
        "Exit",
    }
    for code, display_name in SUPPORTED_LANGUAGES.items():
        path = LOCALES_DIR / f"{code}.json"
        catalog = _safe_catalog(code)
        keys = set(catalog.keys())
        missing = german_keys - keys
        extra = keys - german_keys
        empty_values = sum(1 for value in catalog.values() if not str(value).strip())
        placeholder_values = 0
        for key, value in catalog.items():
            text = str(value).strip()
            upper = text.upper()
            if (
                text == key
                or upper in placeholder_tokens
                or upper.startswith(("TODO:", "TBD:", "TRANSLATE:", "ÜBERSETZEN:"))
                or "???" in upper
            ):
                placeholder_values += 1
        identical_to_german = 0
        if code != DEFAULT_LANGUAGE:
            for key, value in catalog.items():
                text = str(value).strip()
                german_text = str(german.get(key, "")).strip()
                if text and text == german_text and text not in safe_identical_values:
                    identical_to_german += 1
        if not path.exists():
            detail = f"Katalogdatei fehlt: {path.name}"
        elif missing:
            detail = f"{len(missing)} Schlüssel fehlen gegenüber de.json."
        elif empty_values or placeholder_values:
            detail = f"Katalog schlüsselgleich, aber {empty_values} leere Werte und {placeholder_values} Platzhalter geprüft."
        else:
            detail = "Katalog vorhanden, schlüsselgleich und ohne leere Pflichtwerte."
        reports.append(
            LocaleCatalogReport(
                code,
                display_name,
                path.exists(),
                len(keys),
                len(missing),
                len(extra),
                empty_values,
                placeholder_values,
                identical_to_german,
                detail,
            )
        )
    return reports


def _safe_catalog(language: str) -> dict[str, str]:
    return dict(_load_catalog_cached(language))
