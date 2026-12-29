"""Preserve supplied engines except for the exact recorded maintenance changes."""

import hashlib
import json
from pathlib import Path


def test_engine_matches_reviewed_files():
    def reviewed(name, previous, group="files"):
        delta=json.loads(Path(__file__).with_name("CHANGE_MANIFEST_31.json").read_text())[group].get(name)
        if delta is None:
            return previous
        assert delta["before"]==previous, name
        return delta["after"]
    root = Path(__file__).resolve().parents[1]
    expected = json.loads((root / "tests/baseline_engine.json").read_text())
    assert {"app/command_catalog.py", "app/preflight.py", "app/hardware_inventory.py"} <= expected.keys()
    for name, digest in expected.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == reviewed(name,digest), name
