"""Read-only release verification. Download both verified packages, never start them."""
from dataclasses import replace
from pathlib import Path
import tempfile
from sioni_update.client import Config, UpdateClient, GITHUB
from sioni_update.protocol import sha256_file

with tempfile.TemporaryDirectory() as tmp:
    for mode in ("installer", "portable"):
        config=Config("sioni-windows-toolkit-pro", "3.1", GITHUB,
                      Path("app/assets/updates/root.json").read_bytes(), Path(tmp)/mode, mode)
        client=UpdateClient(config)
        item=client.check("10.0")
        if not item or item["kind"]!=mode or item["version"]!="3.1.1":
            raise ValueError(f"Unexpected release: {item}")
        path=client.download(item)
        client.verify_for_install(item,path)
        print(mode, path.stat().st_size, sha256_file(path))
        if UpdateClient(replace(config,current_version="3.1.1")).check("10.0") is not None:
            raise ValueError("Current version offered itself")
