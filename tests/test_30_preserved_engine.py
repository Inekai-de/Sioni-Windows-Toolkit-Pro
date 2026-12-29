"""Preserve supplied engines except for the exact recorded maintenance changes."""

import hashlib
import json
from pathlib import Path


def test_engine_matches_reviewed_files():
    def reviewed(name, previous, group="files"):
        for manifest in ("CHANGE_MANIFEST_31.json","CHANGE_MANIFEST_311.json"):
            delta=json.loads(Path(__file__).with_name(manifest).read_text())[group].get(name)
            if delta is not None:
                assert delta["before"]==previous, name
                previous=delta["after"]
        return previous
    root = Path(__file__).resolve().parents[1]
    expected = json.loads((root / "tests/baseline_engine.json").read_text())
    assert {"app/command_catalog.py", "app/preflight.py", "app/hardware_inventory.py"} <= expected.keys()
    for name, digest in expected.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == reviewed(name,digest), name
