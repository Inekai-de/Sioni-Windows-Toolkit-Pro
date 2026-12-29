"""Build and smoke-test both Windows x64 distributions from a clean checkout."""
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "Sioni Windows Toolkit Pro"
EXE = NAME + ".exe"
PREFIX = "Sioni_Windows_Toolkit_Pro_3.1.1_"
OUT = ROOT / "delivery"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def probe(folder):
    with tempfile.TemporaryDirectory(prefix="Sioni Prüfung ") as tmp:
        target = Path(tmp).resolve()
        shutil.copytree(folder, target, dirs_exist_ok=True)
        (target / "portable.flag").touch()
        session, lang = secrets.token_hex(32), "de"
        report = target / ".sioni-acceptance-result.json"
        for phase in ("write", "verify"):
            report.unlink(missing_ok=True)
            nonce = secrets.token_hex(32)
            request = dict(schema=1, isolated_test=True, session=session, nonce=nonce,
                           root=str(target), phase=phase, expected_language=lang)
            (target / ".sioni-acceptance-request.json").write_text(json.dumps(request), encoding="utf-8")
            proc = subprocess.run([target / EXE, "--sioni-acceptance-probe"], cwd=target,
                                  env=dict(os.environ, SIONI_ACCEPTANCE_NONCE=nonce,
                                           QT_QPA_PLATFORM="offscreen"), timeout=120)
            data = json.loads(report.read_text(encoding="utf-8"))
            print(phase, data.get("checks"), data.get("traceback",""), flush=True)
            if proc.returncode or not data["success"] or not data["frozen"] or data["nonce"] != nonce:
                raise RuntimeError("Distribution check failed")
            lang = data.get("expected_language", lang)


def notices(folder):
    base = folder/"licenses"
    base.mkdir(exist_ok=True)
    for name in ("PySide6-Essentials", "shiboken6", "tuf", "securesystemslib", "cryptography",
                 "packaging", "urllib3", "cffi", "pycparser", "pyinstaller"):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        dest = base / (name+"-"+dist.version)
        dest.mkdir(exist_ok=True)
        for part in dist.files or []:
            if ".dist-info/" in str(part) and part.name.lower().startswith(("license","copying","notice")):
                shutil.copyfile(dist.locate_file(part), dest/part.name)
    psf = Path(sys.base_prefix) / "LICENSE.txt"
    if psf.exists():
        shutil.copyfile(psf,base/"Python.txt")


def main():
    os.chdir(ROOT)
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise RuntimeError("Windows x64 required")
    OUT.mkdir(exist_ok=False)
    for mode in ("onedir", "onefile"):
        base = Path("dist_" + mode)
        run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
            "--" + mode, "--name", NAME, "--distpath", base, "--workpath", "build/"+mode,
            "--icon", "app/assets/app_icon.ico", "--version-file", "installer/windows_version_info.txt",
            "--add-data", "app/assets;app/assets", "--add-data", "app/locales;app/locales",
            "--hidden-import", "PySide6.QtSvg", "--collect-submodules", "tuf",
            "--collect-submodules", "securesystemslib", "--copy-metadata", "tuf",
            "--copy-metadata", "securesystemslib", "main.py")
        folder = base / NAME if mode == "onedir" else base
        for file in ("LICENSE", "RELEASE_NOTES.txt", "UPDATE_THIRD_PARTY_NOTICES.txt"):
            shutil.copy(file, folder)
        if mode == "onefile":
            (folder/"portable.flag").touch()
            shutil.copy(folder / EXE, OUT / (PREFIX+"Portable_Windows_x64.exe"))
        notices(folder)
        probe(folder)
        kind = "Onedir" if mode == "onedir" else "Portable"
        archive = shutil.make_archive(str(OUT/(PREFIX+kind+"_Windows_x64")), "zip", folder)
        with zipfile.ZipFile(archive) as z:
            if z.testzip() or EXE not in z.namelist() or ("portable.flag" in z.namelist()) != (mode=="onefile"):
                raise RuntimeError("Invalid archive")
        if mode == "onedir":
            run(os.environ["ISCC"], "installer/Sioni_Windows_Toolkit_Pro_3_1_1.iss")
            shutil.copy(Path("dist_installer")/(PREFIX+"Setup_Windows_x64.exe"), OUT)
    for file in sorted(OUT.iterdir()):
        with file.open("rb") as stream:
            print("PACKAGE", file.name, file.stat().st_size, hashlib.file_digest(stream, "sha256").hexdigest())


if __name__ == "__main__":
    main()
