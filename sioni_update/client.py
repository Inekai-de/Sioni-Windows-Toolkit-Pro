from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from tuf.api.exceptions import DownloadHTTPError
from tuf.ngclient import Updater, UpdaterConfig
from tuf.ngclient.fetcher import FetcherInterface

from .protocol import APP_ID, UpdateError, sha256_file, validate_catalog, version


@dataclass(frozen=True)
class Config:
    app_id: str
    current_version: str
    base_url: str
    root: bytes
    cache_dir: Path
    kind: str = "installer"
    arch: str = "x64"
    channel: str = "stable"

    def __post_init__(self):
        parsed = urllib.parse.urlsplit(self.base_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise UpdateError("A dedicated HTTPS base URL is required")
        if not APP_ID.fullmatch(self.app_id) or self.kind not in (
            "installer",
            "portable",
        ):
            raise UpdateError("Invalid app configuration")
        if self.channel not in ("stable", "test") or self.arch not in (
            "x64",
            "x86",
            "arm64",
        ):
            raise UpdateError("Invalid update channel or architecture")
        version(self.current_version)
        if not self.root or len(self.root) > 512000:
            raise UpdateError("A bundled trust root is required")


GITHUB = "https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/latest/download/"


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urllib.parse.urlsplit(newurl)
        if dest.scheme != "https" or not (
            dest.netloc == "release-assets.githubusercontent.com"
            or (dest.netloc == "github.com" and dest.path.startswith("/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/"))
        ):
            raise UpdateError("Unexpected GitHub redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class SecureFetcher(FetcherInterface):
    def __init__(
        self, base_url: str, cancel: threading.Event, progress: Callable[[int], None]
    ):
        self.base_url = base_url.rstrip("/") + "/"
        self.cancel = cancel
        self.progress = progress
        self.opener = urllib.request.build_opener(GitHubRedirect())

    def _fetch(self, url: str) -> Iterator[bytes]:
        if self.base_url != GITHUB or not url.startswith(GITHUB):
            raise UpdateError("Unexpected download URL")
        name = url[len(GITHUB):]
        if not re.fullmatch(r"(?:[0-9]+\.root|timestamp|targets|snapshot|catalog)\.json|packages/[a-f0-9]{64}\.exe", name):
            raise UpdateError("Unexpected GitHub asset")
        if name.startswith("packages/"):
            url = GITHUB + self.packages[name]
        started = time.monotonic()
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "SioniUpdate/0.1", "Accept-Encoding": "identity"},
        )
        if self.cancel.is_set():
            raise UpdateError("Cancelled")
        try:
            with self.opener.open(request, timeout=10) as response:
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise UpdateError("Unexpected content encoding")
                received = 0
                while True:
                    if self.cancel.is_set():
                        raise UpdateError("Cancelled")
                    if time.monotonic() - started > 600:
                        raise UpdateError("Download deadline exceeded")
                    chunk = response.read1(128 * 1024)
                    if not chunk:
                        break
                    received += len(chunk)
                    if name.startswith("packages/"):
                        self.progress(received)
                    yield chunk
        except urllib.error.HTTPError as exc:
            raise DownloadHTTPError(
                "Update server returned an error", exc.code
            ) from exc


@contextmanager
def cache_lock(directory: Path):
    """Serialize TUF cache changes across app instances, including on Windows."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "update.lock").open("a+b") as handle:
        try:
            if sys.platform == "win32":
                import msvcrt

                if handle.tell() == 0:
                    handle.write(b"0")
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise UpdateError("Another update operation is running") from exc
        try:
            yield
        finally:
            if sys.platform == "win32":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


class CachedRootUpdater(Updater):
    """Keep TUF's verified root as a regular file, including on Windows.

    TUF 7.0.0 calls this hook after persisting a verified root. Its default
    symlink needs a Windows privilege that normal application users lack.
    Reuse TUF's atomic writer and its exact verified root-history bytes.
    Signature verification, root rotation and rollback checks stay in TUF.
    """

    def _update_root_symlink(self) -> None:
        directory = Path(self._dir)
        trusted = directory / "root_history" / f"{self._trusted_set.root.version}.root.json"
        self._persist_file(str(directory / "root.json"), trusted.read_bytes())


class UpdateClient:
    def __init__(
        self,
        config: Config,
        *,
        fetcher: FetcherInterface | None = None,
        cancel: threading.Event | None = None,
        progress: Callable[[int], None] | None = None,
    ):
        self.config = config
        self.cancel = cancel if cancel is not None else threading.Event()
        self.fetcher = fetcher or SecureFetcher(
            config.base_url, self.cancel, progress or (lambda count: None)
        )

    def _repository(self) -> Updater:
        config = self.config
        metadata = config.cache_dir / "metadata"
        targets = config.cache_dir / "downloads"
        metadata.mkdir(parents=True, exist_ok=True)
        targets.mkdir(parents=True, exist_ok=True)
        base = config.base_url.rstrip("/") + "/"
        return CachedRootUpdater(
            str(metadata),
            base,
            str(targets),
            base,
            fetcher=self.fetcher,
            bootstrap=config.root,
            config=UpdaterConfig(
                max_root_rotations=16,
                max_delegations=8,
                targets_max_length=2_000_000,
                snapshot_max_length=128_000,
            ),
        )

    def _refresh(self):
        updater = self._repository()
        updater.refresh()
        info = updater.get_targetinfo("catalog.json")
        if info is None or info.length > 2_000_000:
            raise UpdateError("Missing or oversized catalog")
        path = updater.download_target(
            info, str(self.config.cache_dir / "catalog.json")
        )
        catalog = validate_catalog(json.loads(Path(path).read_text(encoding="utf-8")))
        if isinstance(self.fetcher, SecureFetcher):
            self.fetcher.packages = {
                item["target"]: f"Sioni_Windows_Toolkit_Pro_{'3' if item['version']=='3.0' else item['version']}_{'Setup' if item['kind'] == 'installer' else 'Portable'}_Windows_x64.exe"
                for item in catalog["releases"]
            }
        return updater, catalog

    def check(self, windows_version: str | None = None) -> dict | None:
        with cache_lock(self.config.cache_dir):
            _, catalog = self._refresh()
            eligible = []
            for release in catalog["releases"]:
                if all(
                    release[field] == getattr(self.config, field)
                    for field in ("app_id", "kind", "arch", "channel")
                ):
                    if version(release["version"]) <= version(
                        self.config.current_version
                    ):
                        continue
                    if windows_version is not None and version(
                        release["min_windows"]
                    ) > version(windows_version):
                        continue
                    eligible.append(release)
            return (
                max(eligible, key=lambda r: version(r["version"])) if eligible else None
            )

    def _target(self, updater, catalog, release):
        if release not in catalog["releases"]:
            raise UpdateError("This release is no longer available")
        if not all(
            release[field] == getattr(self.config, field)
            for field in ("app_id", "kind", "arch", "channel")
        ):
            raise UpdateError("This update belongs to another app or edition")
        if version(release["version"]) <= version(self.config.current_version):
            raise UpdateError("Downgrades are not allowed")
        info = updater.get_targetinfo(release["target"])
        if (
            info is None
            or info.length != release["length"]
            or info.hashes.get("sha256") != release["sha256"]
        ):
            raise UpdateError("Package does not match signed catalog")
        return info

    def download(self, release: dict) -> Path:
        with cache_lock(self.config.cache_dir):
            updater, catalog = self._refresh()
            info = self._target(updater, catalog, release)
            output = self.config.cache_dir / "downloads" / (release["sha256"] + ".exe")
            try:
                updater.download_target(info, str(output))
                with output.open("rb") as handle:
                    magic = handle.read(2)
                if magic != b"MZ":
                    raise UpdateError("Not a Windows executable")
                return output
            except BaseException:
                output.unlink(missing_ok=True)
                raise

    def verify_for_install(self, release: dict, path: Path) -> None:
        with cache_lock(self.config.cache_dir):
            updater, catalog = self._refresh()
            self._target(updater, catalog, release)
            if (
                path.stat().st_size != release["length"]
                or sha256_file(path) != release["sha256"]
            ):
                raise UpdateError("Downloaded update was modified")
            with path.open("rb") as handle:
                if handle.read(2) != b"MZ":
                    raise UpdateError("Not a Windows executable")
