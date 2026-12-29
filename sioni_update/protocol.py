from __future__ import annotations

import hashlib
import json
import re
import os
import tempfile
from pathlib import Path

from packaging.version import InvalidVersion, Version

APP_ID = re.compile(r"[a-z][a-z0-9-]{2,63}\Z")
PACKAGE = re.compile(r"packages/[a-f0-9]{64}\.exe\Z")
MAX_PACKAGE_SIZE = 2 * 1024**3


class UpdateError(Exception):
    """An update cannot safely proceed."""


def version(value: object) -> Version:
    if not isinstance(value, str) or len(value) > 40:
        raise UpdateError("Invalid version")
    try:
        result = Version(value)
    except InvalidVersion as exc:
        raise UpdateError("Invalid version") from exc
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}(?:(?:a|b|rc)\d+)?", value):
        raise UpdateError("Use numeric versions, optionally a1, b1 or rc1")
    return result


def validate_catalog(data: dict) -> dict:
    if data.get("schema") != 1 or not isinstance(data.get("releases"), list):
        raise UpdateError("Invalid catalog")
    if len(data["releases"]) > 1000:
        raise UpdateError("Catalog too large")
    identities = set()
    for item in data["releases"]:
        if not isinstance(item, dict) or not APP_ID.fullmatch(item.get("app_id", "")):
            raise UpdateError("Invalid app ID")
        v = version(item.get("version"))
        if item.get("channel") not in ("stable", "test"):
            raise UpdateError("Invalid channel")
        if item["channel"] == "stable" and v.is_prerelease:
            raise UpdateError("Prerelease in stable channel")
        if item.get("kind") not in ("installer", "portable") or item.get(
            "arch"
        ) not in ("x64", "arm64", "x86"):
            raise UpdateError("Invalid package type")
        if not PACKAGE.fullmatch(item.get("target", "")):
            raise UpdateError("Invalid target path")
        if item.get("sha256") != item["target"].split("/")[1][:-4]:
            raise UpdateError("Target hash mismatch")
        if (
            type(item.get("length")) is not int
            or not 2 <= item["length"] <= MAX_PACKAGE_SIZE
        ):
            raise UpdateError("Invalid package size")
        for key, limit in (("notes", 20000), ("app_name", 200), ("min_windows", 30)):
            if not isinstance(item.get(key), str) or len(item[key]) > limit:
                raise UpdateError(f"Invalid {key}")
        if not re.fullmatch(r"\d+(?:\.\d+){1,2}", item["min_windows"]):
            raise UpdateError("Invalid Windows requirement")
        identity = (item["app_id"], item["channel"], item["kind"], item["arch"], v)
        if identity in identities:
            raise UpdateError("Duplicate release")
        identities.add(identity)
    return data


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
