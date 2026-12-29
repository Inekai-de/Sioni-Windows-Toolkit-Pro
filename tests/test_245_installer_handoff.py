"""Download → confirmation → fresh verification → Windows launch; no real setup."""
from pathlib import Path
from types import SimpleNamespace
import time

import pytest
from PySide6.QtTest import QTest

import sioni_update.qt as q
import sioni_update.windows as windows
from sioni_update.protocol import UpdateError
from app.localization import Translator
from test_200_icons_and_performance import qt_application, window  # noqa: F401


def prepared(window, monkeypatch, tmp_path, *, kind='installer', elevated=False):
    main, app = window
    d = main._sioni_updater.dialog
    d.config = SimpleNamespace(kind=kind)
    d.release = {'version':'2.5','length':2,'notes':'test'}
    d.package = tmp_path/'Downloads with spaces'/'ä setup.exe'
    d.package.parent.mkdir();d.package.write_bytes(b'MZ')
    d.can_install=lambda:True
    monkeypatch.setattr(q,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(q.sys,'frozen',True,raising=False)
    monkeypatch.setattr(q,'is_elevated',lambda:elevated)
    d.show();app.processEvents()
    return main,app,d


@pytest.mark.parametrize('accept', [True,False])
def test_download_offers_one_confirmation_after_worker_finishes(window,monkeypatch,tmp_path,accept):
    main,app,d=prepared(window,monkeypatch,tmp_path)
    package=d.package;d.package=None
    calls=[];questions=[]
    monkeypatch.setattr(d,'_start',lambda *args:calls.append(args))
    d.ask_confirmation=lambda *args:questions.append(args) or accept
    d.download_or_install()
    assert calls==[(d.release,)]
    d.completed(package)
    assert questions==[]  # Never in the download worker's result handler.
    d.finished_worker();app.processEvents()
    assert len(questions)==1
    assert len(calls)==(2 if accept else 1)
    assert d.install_after_verify is accept
    assert not d.folder_button.isHidden()
    d.finished_worker();app.processEvents()
    assert len(questions)==1


def test_closed_download_dialog_does_not_prompt_later(window,monkeypatch,tmp_path):
    main,app,d=prepared(window,monkeypatch,tmp_path)
    d._offer_install_after_download=True
    d.finished_worker()
    d.reject()
    d.ask_confirmation=lambda *args:pytest.fail('closed dialog must not prompt')
    app.processEvents()


@pytest.mark.parametrize('kind,elevated,expected',[('installer',False,True),('installer',True,True),('portable',True,False)])
def test_installer_elevation_is_allowed_portable_still_blocked(window,monkeypatch,tmp_path,kind,elevated,expected):
    main,app,d=prepared(window,monkeypatch,tmp_path,kind=kind,elevated=elevated)
    calls=[]
    d.ask_confirmation=lambda *a:True
    monkeypatch.setattr(d,'_start',lambda *a:calls.append(a))
    d.download_or_install()
    assert bool(calls) is expected
    if expected:assert calls==[(d.release,d.package)]
    else:assert d.status.text()==d._text('elevated')


@pytest.mark.parametrize('cancelled',[False,True])
@pytest.mark.parametrize('language',['de','en','fr','es','it','pt'])
def test_launch_failure_keeps_app_and_verified_download_with_retry(window,monkeypatch,tmp_path,cancelled,language):
    main,app,d=prepared(window,monkeypatch,tmp_path,elevated=True)
    main._translator=Translator(language);d.refresh_language()
    closed=[];logs=[]
    monkeypatch.setattr(main,'close',lambda:closed.append(True))
    d.logger=logs.append
    def fail(*a):raise windows.InstallerStartError(5,1223 if cancelled else 5)
    monkeypatch.setattr(q,'handoff',fail)
    d.install_after_verify=True
    d.completed(d.package);d.finished_worker();app.processEvents()
    assert not closed and d.package.is_file() and d.isVisible()
    assert d.status.text()==d._text('install_cancelled' if cancelled else 'start_failed')
    assert d.handoff_error and d.details_button.isVisible() and d.folder_button.isVisible()
    assert any('handoff-failed' in line and 'WinError' in line for line in logs)
    d.details_button.click();assert 'WinError' in d.notes.toPlainText()
    starts=[];d.ask_confirmation=lambda *a:True
    monkeypatch.setattr(d,'_start',lambda *a:starts.append(a))
    d.download_or_install()
    assert starts==[(d.release,d.package)] and not d.handoff_error


def test_verification_failure_never_launches_or_offers_manual_file(window,monkeypatch,tmp_path):
    main,app,d=prepared(window,monkeypatch,tmp_path)
    closed=[]
    monkeypatch.setattr(main,'close',lambda:closed.append(True))
    monkeypatch.setattr(q,'handoff',lambda *a:pytest.fail('unverified package'))
    d.install_after_verify=True
    d.failed('UpdateError: Downloaded update was modified')
    d.finished_worker();app.processEvents()
    assert not closed and not d.install_after_verify and d.folder_button.isHidden()


def test_success_closes_host_only_after_worker_cleanup(window,monkeypatch,tmp_path):
    main,app,d=prepared(window,monkeypatch,tmp_path)
    calls=[];closed=[]
    monkeypatch.setattr(q,'handoff',lambda *a:calls.append(a))
    monkeypatch.setattr(main,'close',lambda:closed.append(d.worker))
    d.install_after_verify=True
    d.completed(d.package)
    assert calls==[] and not closed
    d.finished_worker();assert len(calls)==1 and closed==[None]


def test_download_folder_is_clickable_without_executing_package(window,monkeypatch,tmp_path):
    main,app,d=prepared(window,monkeypatch,tmp_path)
    d.completed(d.package);d.finished_worker()
    opened=[]
    monkeypatch.setattr(q.QDesktopServices,'openUrl',lambda url:opened.append(url.toLocalFile()) or True)
    d.folder_button.click()
    assert opened==[str(d.package.parent.resolve())]


@pytest.mark.parametrize('elevated',[False,True])
@pytest.mark.parametrize('shell_code,winerror',[(33,0),(2,2),(5,5),(5,1223)])
def test_windows_launch_delegates_uac_and_preserves_error_code(monkeypatch,tmp_path,elevated,shell_code,winerror):
    package=tmp_path/'Dateien mit Leerzeichen'/'Sioni ä Setup.exe'
    package.parent.mkdir();package.write_bytes(b'MZ')
    calls=[]
    class Shell:
        def __call__(self,*args):calls.append(args);return shell_code
    shell=Shell()
    monkeypatch.setattr(windows,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(windows.sys,'frozen',True,raising=False)
    monkeypatch.setattr(windows,'is_elevated',lambda:elevated)
    monkeypatch.setattr(windows.ctypes,'WinDLL',lambda *a,**kw:SimpleNamespace(ShellExecuteW=shell),raising=False)
    monkeypatch.setattr(windows.ctypes,'set_last_error',lambda n:None,raising=False)
    monkeypatch.setattr(windows.ctypes,'get_last_error',lambda:winerror,raising=False)
    config=SimpleNamespace(kind='installer')
    if shell_code>32:windows.handoff(config,{},package,Path('app.exe'))
    else:
        with pytest.raises(windows.InstallerStartError) as caught:
            windows.handoff(config,{},package,Path('app.exe'))
        assert caught.value.windows_error==winerror
        assert caught.value.cancelled is (winerror==1223)
    options=windows.subprocess.list2cmdline(['/SILENT','/NORESTART','/SWTUPDATE=1',f'/DIR={Path("app.exe").resolve().parent}'])
    assert calls==[(None,'open',str(package.resolve()),options,str(package.parent.resolve()),1)]


def test_portable_backend_refuses_elevated_helper(monkeypatch,tmp_path):
    monkeypatch.setattr(windows,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(windows.sys,'frozen',True,raising=False)
    monkeypatch.setattr(windows,'is_elevated',lambda:True)
    with pytest.raises(UpdateError,match='without administrator'):
        windows.handoff(SimpleNamespace(kind='portable'),{},tmp_path/'package.exe',tmp_path/'app.exe')


@pytest.mark.parametrize('tampered',[False,True])
def test_real_download_and_verify_workers_before_handoff(window,monkeypatch,tmp_path,tampered):
    main,app,d=prepared(window,monkeypatch,tmp_path,elevated=True)
    package=d.package;d.package=None;events=[]
    class Client:
        def __init__(self,*a,**kw):pass
        def download(self,release):events.append('download');return package
        def verify_for_install(self,release,path):
            events.append('verify')
            if tampered:raise UpdateError('Downloaded update was modified')
            assert path==package and path.read_bytes()==b'MZ'
    monkeypatch.setattr(q,'UpdateClient',Client)
    monkeypatch.setattr(q,'handoff',lambda *a:events.append('handoff'))
    monkeypatch.setattr(main,'close',lambda:events.append('host-close'))
    d.ask_confirmation=lambda *a:True
    d.download_or_install()
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        app.processEvents();QTest.qWait(10)
        if ('host-close' in events) or d.error_details:break
    while d.running() and time.monotonic()<deadline:
        app.processEvents();QTest.qWait(10)
    assert not d.running()
    assert events==(['download','verify'] if tampered else ['download','verify','handoff','host-close'])
    if tampered:assert d.error_details and d.isVisible() and not d.install_after_verify
