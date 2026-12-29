"""Verify the exact Windows artifacts before installation and publication."""
from pathlib import Path
import hashlib
import json
import zipfile

root = Path("delivery")
records = json.loads(Path("release/assets.json").read_text())
if len(records)!=4 or {p.name for p in root.iterdir()}!=set(records):
    raise ValueError("Unexpected release file set")
for name, (size, sha) in records.items():
    p = root/name
    with p.open("rb") as f:
        if p.stat().st_size != size or hashlib.file_digest(f,"sha256").hexdigest()!=sha:
            raise ValueError(name)
    if p.suffix==".zip":
        with zipfile.ZipFile(p) as z:
            if z.testzip():
                raise ValueError(name)
            if "Portable" in name:
                with z.open("Sioni Windows Toolkit Pro.exe") as exe:
                    if hashlib.file_digest(exe,"sha256").hexdigest()!=records[p.with_suffix(".exe").name][1]:
                        raise ValueError("Portable update mismatch")
    print("OK",name)
