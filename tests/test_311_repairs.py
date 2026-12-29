"""Regression cases for the 3.1 review. No system-changing Windows commands."""
import json
import sys
import time
from pathlib import Path
import pytest
from app import repair_safety as safety, update_paths
from app.command_catalog import find_command
from app.command_execution_policy import update_cache_rename_decision
from app import command_execution_policy as policy


@pytest.mark.parametrize('drive', ['C', 'D'])
@pytest.mark.parametrize('cid', sorted(safety.RESET))
def test_consistent_cache_targets(monkeypatch, drive, cid):
    root = drive + r':\Windows System'
    commands = update_paths.cache_commands(root)
    monkeypatch.setattr(policy, '_UPDATE_CACHE_RENAME_PATHS',
                        {c.lower():v for c,v in commands.items()})
    for cmd,(source,dest) in commands.items():
        result = update_cache_rename_decision(cid,cmd,path_exists=lambda _:True)
        assert result.action=='rotate'
        assert (result.source,result.target)==(source,dest)
        assert source.startswith(root+'\\') and dest==source+'.old'
    assert list(update_paths.CACHE) == [c for c in find_command(cid).commands if c.startswith('ren ')]


def test_directory_mismatch(monkeypatch):
    monkeypatch.setattr(update_paths,'windows_directory',lambda:r'D:\Windows')
    monkeypatch.setenv('SystemRoot',r'C:\Windows')
    with pytest.raises(ValueError):
        update_paths.validate_cache()


def test_broken_row_is_preserved_and_expires(monkeypatch,tmp_path):
    p=tmp_path/'events'
    p.write_bytes(b'{"broken":')
    monkeypatch.setattr(safety,'journal',lambda:p)
    now=time.time()
    assert 'Journal' in safety.retry_reason('update_reset')
    assert not safety.retry_reason('sfc_verifyonly')
    safety.record('quick_time_resync','authorised')
    assert p.read_bytes().startswith(b'{"broken":\n')
    monkeypatch.setattr(safety.time,'time',lambda:now+86460)
    assert not safety.retry_reason('update_reset')
    safety.record('sfc_scannow','failed')
    assert safety.retry_blocked('sfc_scannow')
    assert not safety.retry_blocked('update_reset')


@pytest.mark.parametrize('cid',['update_reset','quick_time_resync','quick_hardware_rescan','flush_dns','windows_update_interactive_scan'])
def test_partial_is_not_verified(monkeypatch,cid):
    monkeypatch.setattr(safety,'powershell',lambda _:(0,'OK'))
    assert safety.verify(cid)[0] is None
    monkeypatch.setattr(safety,'powershell',lambda _:(1,''))
    assert safety.verify(cid)[0] is False


def test_cancel_real_check_child(monkeypatch,tmp_path):
    from PySide6.QtCore import QThread
    from app.process_runner import RunnerHandle
    from app import process_runner as pr,preflight
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(safety,'journal',lambda:tmp_path/'log')
    monkeypatch.setattr(safety,'system_tool',lambda name:sys.executable)
    monkeypatch.setattr(safety,'powershell',lambda _:(0,'idle'))
    monkeypatch.setattr(preflight,'_pending_reboot',lambda:(False,''))
    monkeypatch.setattr(pr,'is_windows',lambda:True)
    flag=tmp_path/'child'
    def verify(_):
        safety.native('test',['-c',f'from pathlib import Path;import time;Path({str(flag)!r}).touch();time.sleep(8)'],10)
        return True,'done'
    monkeypatch.setattr(safety,'verify',verify)
    runner=RunnerHandle(find_command('sfc_scannow'))
    monkeypatch.setattr(runner,'_build_program_args',lambda c:(sys.executable,['-c','print(0)']))
    results=[]
    runner.finished.connect(results.append)
    runner.start()
    def spin(pred):
        end=time.monotonic()+15
        while not pred() and time.monotonic()<end:
            app.processEvents()
            time.sleep(.01)
    spin(flag.exists)
    start=time.monotonic()
    runner.cancel()
    spin(lambda:results)
    assert flag.exists() and results==[-1]
    assert time.monotonic()-start<4
    assert json.loads((tmp_path/'log').read_text().splitlines()[-1])['event']=='check_cancelled'


def test_descriptions():
    for path in Path('app/locales').glob('*.json'):
        text=json.loads(path.read_text(encoding='utf-8'))['command.chkdsk_scan.description']
        assert 'CHKDSK C:' in text and '/scan' not in text
    assert find_command('chkdsk_scan').commands==('chkdsk C:',)


def test_recheck_does_not_execute_repair(tmp_path,monkeypatch):
    from app.process_runner import RunnerHandle
    from PySide6.QtWidgets import QApplication
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    app=QApplication.instance() or QApplication([])
    cid='sfc_scannow'
    monkeypatch.setattr(safety,'journal',lambda:tmp_path/'journal')
    safety.record(cid,'check_cancelled')
    assert safety.retry_blocked(cid)
    monkeypatch.setattr(safety,'verify',lambda c:(True,'SFC /verifyonly'))
    runner=RunnerHandle(find_command(cid))
    monkeypatch.setattr(runner,'_begin_run',lambda:pytest.fail('repair attempted'))
    results=[]
    runner.finished.connect(results.append)
    runner.verification_only=True
    runner.start()
    end=time.monotonic()+8
    while not results and time.monotonic()<end:
        app.processEvents()
        time.sleep(.01)
    assert results==[0]
    assert not safety.retry_blocked(cid)
    safety.record(cid,'failed')
    safety.record(cid,'rechecked')
    assert safety.retry_blocked(cid)
