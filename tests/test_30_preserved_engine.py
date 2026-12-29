"""Preserve supplied engines except for the exact recorded maintenance changes."""

import hashlib
import json
from pathlib import Path


def test_engine_matches_reviewed_files():
    root = Path(__file__).resolve().parents[1]
    expected = json.loads((root / "tests/baseline_engine.json").read_text())
    assert {"app/command_catalog.py", "app/preflight.py", "app/hardware_inventory.py"} <= expected.keys()
    for name, digest in expected.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
