"""Recover updater preferences without silently enabling automatic requests."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .protocol import write_json


class PreferencesStore:
    def __init__(self, directory: Path):
        self.path = Path(directory) / "preferences.json"
        self.backup = self.path.with_name("preferences.backup.json")
        self.error = ""
        self.recovered = False

    @staticmethod
    def _parse(path):
        if path.stat().st_size > 10000:
            raise ValueError("Update preferences too large")
        def pairs(values):
            result = {}
            for key, value in values:
                if key in result:
                    raise ValueError("Duplicate update preference")
                result[key] = value
            return result
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=pairs)
        if not isinstance(data, dict):
            raise ValueError("Update preferences must be an object")
        if "automatic" in data and type(data["automatic"]) is not bool:
            raise ValueError("Invalid automatic preference")
        return data

    def read(self):
        self.error, self.recovered = "", False
        try:
            return self._parse(self.path)
        except FileNotFoundError:
            if not self.backup.exists():
                return {}
        except (OSError, ValueError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"
        self.recovered = True
        try:
            return self._parse(self.backup)
        except (OSError, ValueError):
            # An unreadable preference is never consent to automatic networking.
            return {"automatic": False}

    def save(self, changes):
        data = self.read()
        if self.recovered and self.path.exists():
            payload = self.path.read_bytes()
            digest = hashlib.sha256(payload).hexdigest()[:12]
            existing = list(self.path.parent.glob(f"preferences.corrupt-*-{digest}.json"))
            if not existing:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                # Preserve exact bytes before replacing a damaged original.
                quarantine = self.path.with_name(f"preferences.corrupt-{stamp}-{digest}.json")
                with quarantine.open("xb") as stream:
                    stream.write(payload)
        data.update(changes)
        # Keep a valid recovery copy, including an explicit automatic preference.
        data.setdefault("automatic", True)
        write_json(self.path, data)
        write_json(self.backup, data)
        return data
