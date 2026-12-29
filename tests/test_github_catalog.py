import hashlib
from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.error import HTTPError
import pytest
from securesystemslib.signer import CryptoSigner
from tuf.api.metadata import Metadata, Root
from tuf.api.exceptions import RepositoryError, DownloadLengthMismatchError
from sioni_update.client import Config, UpdateClient, GITHUB, GitHubRedirect
from sioni_update.protocol import UpdateError
from tools.catalog import produce


class Reply(BytesIO):
    headers = {}


@pytest.mark.parametrize("kind", ["installer","portable"])
def test_github_update(kind, tmp_path):
    keys = {k:CryptoSigner.generate_ed25519() for k in ("targets","snapshot","timestamp","root")}
    root = Metadata(Root(consistent_snapshot=False, expires=datetime.now(timezone.utc)+timedelta(days=365)))
    for role, key in keys.items():
        root.signed.add_key(key.public_key,role)
    root.sign(keys["root"])
    assets = {f"Sioni_Windows_Toolkit_Pro_3_{suffix}_Windows_x64.exe":b"MZ"+suffix.encode()
              for suffix in ("Setup","Portable")}
    records = {k:(len(v),hashlib.sha256(v).hexdigest()) for k,v in assets.items()}
    assets.update(produce(records,keys,1,"3.0","3","Probe"))

    def open_asset(req, timeout):
        assert req.full_url.startswith(GITHUB)
        name = req.full_url[len(GITHUB):]
        if name=="2.root.json":
            raise HTTPError(req.full_url,404,"absent",{},None)
        return Reply(assets[name])

    def make(v):
        cli=UpdateClient(Config("sioni-windows-toolkit-pro",v,GITHUB,root.to_bytes(),tmp_path,kind))
        cli.fetcher.opener.open=open_asset
        return cli
    client=make("3.0b10")
    release=client.check("10.0")
    assert release["kind"]==kind and release["version"]=="3.0"
    package=client.download(release)
    client.verify_for_install(release,package)
    assert package.read_bytes()==(b"MZSetup" if kind=="installer" else b"MZPortable")
    package.write_bytes(b"MZmodified")
    with pytest.raises(UpdateError):
        client.verify_for_install(release,package)
    assert make("3.0").check() is None
    assert make("3.1").check() is None
    original = assets["catalog.json"]
    assets["catalog.json"] = original+b" "
    with pytest.raises(DownloadLengthMismatchError):
        client.check()
    assets["catalog.json"] = original.replace(b"Probe",b"Fake!")
    with pytest.raises(RepositoryError):
        client.check()


@pytest.mark.parametrize("url",["http://github.com/x","https://example.org/", "https://github.com/other/releases/download/v1/test"])
def test_disallowed_redirect(url):
    with pytest.raises(UpdateError):
        GitHubRedirect().redirect_request(None,None,302,"",{},url)
