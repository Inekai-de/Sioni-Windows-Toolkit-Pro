"""Generate signed TUF metadata offline. Private keys never go to GitHub."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
from tuf.api.metadata import Metadata, Targets, Snapshot, Timestamp, TargetFile, MetaFile


def produce(records, signers, revision, version, label, notes, lifetime=180):
    expiry = datetime.now(timezone.utc) + timedelta(days=lifetime)
    files = {}
    targets = Metadata(Targets(version=revision, expires=expiry))
    entries = []
    for kind, suffix in (("installer", "Setup"), ("portable", "Portable")):
        name = f"Sioni_Windows_Toolkit_Pro_{label}_{suffix}_Windows_x64.exe"
        size, digest = records[name]
        path = f"packages/{digest}.exe"
        targets.signed.targets[path] = TargetFile(size, {"sha256":digest}, path)
        entries.append(dict(app_id="sioni-windows-toolkit-pro", app_name="Sioni Windows Toolkit Pro",
                            channel="stable", arch="x64", version=version, kind=kind, min_windows="10.0",
                            length=size, sha256=digest, target=path, notes=notes))
    files["catalog.json"] = json.dumps(dict(schema=1, releases=entries), ensure_ascii=False).encode()
    targets.signed.targets["catalog.json"] = TargetFile.from_data("catalog.json", files["catalog.json"], ["sha256"])

    def seal(role, metadata):
        metadata.sign(signers[role])
        raw = files[role+".json"] = metadata.to_bytes()
        return MetaFile.from_data(revision, raw, ["sha256"])

    snapshot = Metadata(Snapshot(version=revision, expires=expiry, meta={"targets.json":seal("targets", targets)}))
    seal("timestamp", Metadata(Timestamp(version=revision, expires=expiry, snapshot_meta=seal("snapshot", snapshot))))
    return files
