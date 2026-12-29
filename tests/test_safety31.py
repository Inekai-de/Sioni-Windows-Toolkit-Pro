"""No test issues a repair against the host."""
from dataclasses import replace
import os
import subprocess
from types import SimpleNamespace
import pytest
from app import repair_safety as s
from app.command_catalog import COMMANDS, find_command
from app.process_runner import RunnerHandle
from app.repair_source import ImageEntry, ImageDetails, compatibility_issues


@pytest.mark.parametrize('spec',COMMANDS, ids=lambda c:c.id)
def test_action_boundary(spec,monkeypatch,tmp_path):
    from app.main_window import MainWindow
    monkeypatch.setattr(s,'journal',lambda:tmp_path/'events')
    questions=[]
    host=SimpleNamespace(_tr=lambda key,default:default, _command_title=lambda c:c.title,
        ask_yes_no=lambda *a,**kw:questions.append((a,kw)) or False)
    allowed=MainWindow._authorise_action(host,spec)
    assert allowed == (spec.id in s.DIAGNOSTICS)
    if not allowed and spec.id != s.DISABLED:
        assert len(questions)==1 and questions[0][1]['default_yes'] is False
        if spec.risk=='hoch' or spec.id in s.CRITICAL:
            assert 'Systemabbild' in questions[0][0][1]
    if allowed:
        assert not any(token in ' '.join(spec.commands).lower() for token in (
            '/restorehealth','/scannow','/resetbase','net stop','shutdown ','reset-appxpackage',
            'wevtutil cl','/startcomponentcleanup','/scan-devices','restart-service','/flushdns'))


@pytest.mark.parametrize('src,dst,blocked',[(19041,19045,False),(22621,22631,False),
    (26100,26200,False),(26100,26300,False),(22621,26100,True),(22000,22621,True),
    (26000,26100,True),(19045,22000,True),(26200,26200,False)])
def test_media(src,dst,blocked):
    d=ImageDetails(ImageEntry('test.wim',1,'Pro'),'x64',f'10.0.{src}',500,'Professional',('de-DE',),12,100)
    t=dict(architecture='amd64',edition='Professional',languages=['de-DE'],build=dst,revision=500)
    assert compatibility_issues(d,t)[0] is blocked
    for changes in (dict(revision=499),dict(architecture='ARM64'),dict(languages=('fr-FR',)),
                    dict(edition='Home'),dict(version=''),dict(revision=0)):
        assert compatibility_issues(replace(d,**changes),t)[0]
    for key in t:
        assert compatibility_issues(d,{k:v for k,v in t.items() if k!=key})[0]


@pytest.mark.parametrize('state',['reboot','busy','', 'unknown'])
def test_closed(state,tmp_path,monkeypatch):
    monkeypatch.setattr(s,'journal',lambda:tmp_path/'events')
    monkeypatch.setattr(s,'powershell',lambda _:(0,state))
    for spec in COMMANDS:
        if s.needs_check(spec.id):
            assert s.block_reason(spec.id)
    assert not s.block_reason('sfc_verifyonly',True)
    assert s.block_reason('sfc_scannow',True)


def test_cleanup_rechecks_state(tmp_path,monkeypatch):
    monkeypatch.setattr(s,'journal',lambda:tmp_path/'events')
    states=iter(['idle','idle','busy','idle','idle'])
    monkeypatch.setattr(s,'powershell',lambda _:(0,next(states)))
    monkeypatch.setattr(s,'store_clean',lambda:False)
    assert s.block_reason('component_cleanup')
    monkeypatch.setattr(s,'store_clean',lambda:True)
    assert s.block_reason('component_cleanup')
    assert not s.block_reason('component_cleanup')


def test_journal(tmp_path,monkeypatch):
    monkeypatch.setattr(s,'journal',lambda:tmp_path/'events')
    s.record('update_reset','started')
    assert s.retry_blocked('update_repair_sequence')
    s.record('update_reset','verified')
    assert not s.retry_blocked('update_reset')
    s.record('standard_repair_sequence','failed')
    assert s.retry_blocked('sfc_scannow') and s.retry_blocked('dism_restorehealth')
    assert not s.retry_blocked('sfc_verifyonly')
    old=s.time.time()
    monkeypatch.setattr(s.time,'time',lambda:old+86401)
    assert not s.retry_blocked('sfc_scannow')
    s.journal().write_text('{')
    assert s.retry_blocked('update_reset')


@pytest.mark.parametrize('code',[1,5,3010,-1])
def test_abort_precedes_next_step(code):
    calls=[]
    runner=SimpleNamespace(_cancel_requested=False,_last_code=code,_finish_with_recovery=calls.append)
    RunnerHandle._start_next(runner)
    assert calls==[code]


def test_numerical_success_is_not_proof(monkeypatch):
    monkeypatch.setattr(s,'native',lambda *args:(0,'Windows Resource Protection found integrity violations.'))
    assert not s.verify('sfc_scannow')[0]
    assert not s.verify('dism_restorehealth')[0]
    monkeypatch.setattr(s,'native',lambda name,*args:(0, 'Windows Resource Protection did not find any integrity violations.' if name=='sfc' else 'No component store corruption detected.'))
    assert s.verify('standard_repair_sequence')[0]


def test_event_export_guard():
    cmd=find_command('eventlogs_clear_after_backup').commands[0]
    assert cmd.index('wevtutil epl') < cmd.index('$LASTEXITCODE') < cmd.index('wevtutil gli') < cmd.index('$exported +=') < cmd.index('wevtutil cl')
    assert '/ow:false' in cmd and 'throw' in cmd


@pytest.mark.skipif(os.name!='nt',reason='Windows PowerShell')
def test_windows_parser_and_export_failure(tmp_path):
    from app.windows_system_tools import system_tool
    # Parse all scripts without executing them. Failure injection uses only stubs.
    scripts=[s.UPDATE_STATE,*['if ('+c+') { "OK" }' for c in s.CHECKS.values()]]
    scripts.extend(c for spec in COMMANDS if spec.shell=='powershell' for c in spec.commands)
    for i,script in enumerate(scripts):
        (tmp_path/f'{i}.txt').write_text(script,encoding='utf-8-sig')
    body=find_command('eventlogs_clear_after_backup').commands[0]
    body='$dir=$pwd; '+body[body.index('$exported=@()'):]
    mock="""$ErrorActionPreference='Stop'
Get-ChildItem *.txt | ForEach-Object { [void][scriptblock]::Create([IO.File]::ReadAllText($_.FullName)) }
function wevtutil { if ($args[0] -eq 'el') { 'sample'; return }; if ($args[0] -eq 'epl') { $global:LASTEXITCODE=5; return }; throw 'Unexpected call' }
function Start-Process { throw 'Unexpected launch' }
try { """+body+""" } catch { if ($_ -like '*EVTX backup failed*') { exit 0 }; throw }
exit 1"""
    subprocess.run([system_tool('powershell'),'-NoProfile','-NonInteractive','-Command',mock],
                   cwd=tmp_path,check=True,timeout=45)


@pytest.mark.parametrize('scenario,steps,ok',[
    ('busy',0,False), ('failed',1,False), ('ambiguous',1,False),
    ('mid_update',1,False), ('post_failure',2,False), ('healthy',2,True)])
def test_managed_sequence(scenario,steps,ok,tmp_path,monkeypatch):
    """Real Qt signals, workers and child lifecycle. Only python print/exit children."""
    import sys
    from PySide6.QtCore import QEventLoop,QTimer
    from PySide6.QtWidgets import QApplication
    from app import process_runner,preflight
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(s,'journal',lambda:tmp_path/'events')
    monkeypatch.setattr(process_runner,'is_windows',lambda:True)
    monkeypatch.setattr(preflight,'_pending_reboot',lambda:(False,''))
    monkeypatch.setattr(s,'verify',lambda cid:(scenario!='post_failure','probe'))
    events=[]
    monkeypatch.setattr(s,'powershell',lambda script:(0,'busy' if scenario=='busy' or (scenario=='mid_update' and events) else 'idle'))
    runner=RunnerHandle(find_command('standard_repair_sequence'))
    def command(cmd):
        events.append(cmd)
        line='unknown' if scenario=='ambiguous' else 'The restore operation completed successfully.'
        return sys.executable,['-c',f'print({line!r});raise SystemExit({5 if scenario=="failed" else 0})']
    monkeypatch.setattr(runner,'_build_program_args',command)
    loop=QEventLoop()
    results=[]
    runner.finished.connect(results.append)
    runner.finished.connect(loop.quit)
    timer=QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(20000)
    runner.start()
    if not results:
        loop.exec()
    timer.stop()
    assert len(results)==1 and (results[0]==0)==ok
    assert len(events)==steps
    if steps:
        assert s.retry_blocked('sfc_scannow') is (not ok)
    app.processEvents()
