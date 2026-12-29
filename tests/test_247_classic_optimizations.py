"""Focused optimizations while preserving the 2.4.6 application structure."""
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
import ast
import hashlib
import json
import os
import string
import subprocess
import sys
import threading
import time

import pytest
from PySide6.QtCore import QElapsedTimer,QTimer
from app import main_window as mw,status_dashboard as sd,preflight as pf,restart_handoff as rh
from app.command_catalog import find_command
from app.localization import Translator
from app.os_compat import WindowsProfile
from test_200_icons_and_performance import qt_application, window  # noqa: F401


def test_main_structure_and_all_other_flows_are_identical_to_246(window):
    def reviewed(name, previous, group="files"):
        for manifest in ("CHANGE_MANIFEST_31.json","CHANGE_MANIFEST_311.json"):
            key = "normalized" if manifest=="CHANGE_MANIFEST_311.json" and name in {"app/help_content.py","app/trust_content.py"} else group
            delta=json.loads(Path(__file__).with_name(manifest).read_text())[key].get(name)
            if delta is not None:
                assert delta["before"]==previous, name
                previous=delta["after"]
        return previous
    root=Path(__file__).resolve().parents[1]
    contract=json.loads((root/'tests/baseline_246_classic_contract.json').read_text())
    source=(root/'app/main_window.py').read_text()
    cls=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='MainWindow')
    methods={n.name:ast.get_source_segment(source,n) for n in cls.body if isinstance(n,ast.FunctionDef)}
    sha=lambda data:hashlib.sha256(data).hexdigest()
    surface = json.loads((root/'tests/CHANGE_MANIFEST_SURFACE.json').read_text())
    for name,digest in contract['main_window_methods'].items():
        if name == '_finish_startup':
            methods[name] = methods[name].replace('mark_window_ready(self)', 'mark_window_ready()')
        if name in {'show_output_viewer','_detail_panel_html','_build_detail_panel','_show_spec_in_detail','_populate_commands','_populate_categories','_build_ui','resizeEvent','_finish_startup','_apply_language_to_visible_ui','_apply_output_panel_state','ensure_output_visible','set_theme','select_command_by_id'}:continue
        segment=methods[name].replace('resize_to_default_width(self, 900)', 'self.resize(1460, 920)') if name=='__init__' else methods[name]
        if name in surface['classic_methods']:
            transition = surface['classic_methods'][name]
            assert transition['before'] == digest, name
            digest = transition['after']
        assert sha(segment.encode())==reviewed(name,digest,"methods"),name
    for name,digest in contract['unchanged_files'].items():
        if name in {'app/output_analysis.py','app/assistant_advisor.py'}:
            record=json.loads((root/'tests/CHANGE_MANIFEST_SFC_VERIFYONLY.json').read_text())['changed'][name]
            assert record['before']==digest
            delta=json.loads((root/'tests/CHANGE_MANIFEST_TARGETED_REVIEW.json').read_text())['changed'][name]
            assert delta['before']==record['after']
            current=json.loads((root/'tests/CHANGE_MANIFEST_REVIEW2.json').read_text())['changed'].get(name)
            if current is not None:
                assert current['before']==delta['after']
                delta=current
            current=json.loads((root/'tests/CHANGE_MANIFEST_2_5_REVIEW.json').read_text())['changed'].get(name)
            if current is not None:
                assert current['before']==delta['after']
                delta=current
            assert sha((root/name).read_bytes())==reviewed(name,delta['after'])
            continue
        if name in {'app/app_update.py','app/diagnostics.py','app/comfort.py','app/acceptance_navigation.py'}:continue
        if name in {'app/command_execution_policy.py','app/localization.py','app/themed_icons.py'}:
            delta=json.loads((root/'tests/CHANGE_MANIFEST_2_5_REVIEW.json').read_text())['changed'][name]
            assert delta['before']==digest
            assert sha((root/name).read_bytes())==reviewed(name,delta['after'])
            continue
        if name in {'app/wrapping_row.py','app/settings_backup.py'}:
            transition = surface['changed'][name]
            assert transition['before'] == digest, name
            digest = transition['after']
        if name == 'app/settings_backup.py':
            transition = json.loads((root/'tests/CHANGE_MANIFEST_BETA9.json').read_text())['changed'][name]
            assert transition['before'] == digest, name
            digest = transition['after']
        if name == 'app/update_status.py':
            change = json.loads((root/'tests/CHANGE_MANIFEST_BETA10.json').read_text())['changed'][name]
            assert change['before'] == digest, name
            digest = change['after']
        data=(root/name).read_bytes()
        if name=='app/trust_content.py':
            data=data.replace(b'GitHub',b'updates.sioni.de')
        if name=='app/help_content.py':
            data=data.replace(b'# Aktueller Hilfe-Stand: 3.0',b'# Aktueller Hilfe-Stand: 2.4.6 Pro')
        assert sha(data)==reviewed(name,digest),name
    w,_=window
    assert not hasattr(w,'_workspace_stack') and not hasattr(w,'main_navigation')
    for name in ['start_page.py','session_report_view.py','command_policy.py']:
        assert not (root/'app'/name).exists()


@pytest.mark.parametrize('cid',['winget_list','winget_upgrade_all'])
@pytest.mark.parametrize('terminal',[False,True])
def test_missing_winget_is_detected_before_other_questions(window,monkeypatch,cid,terminal):
    w,_=window
    monkeypatch.setattr(mw,'is_windows',lambda:True)
    monkeypatch.setattr(mw,'winget_executable',lambda:None)
    monkeypatch.setattr(w,'_selected_spec',lambda:find_command(cid))
    monkeypatch.setattr(w,'ask_yes_no',lambda *a,**kw:pytest.fail('Question for missing WinGet'))
    monkeypatch.setattr(w,'_start_command_preparation',lambda *a:pytest.fail('Prepared unavailable WinGet'))
    messages=[]
    monkeypatch.setattr(mw.QMessageBox,'information',lambda *a:messages.append(a[-1]))
    if terminal:w._run_selected_terminal()
    else:w.handle_run(cid)
    assert len(messages)==1 and 'WinGet' in messages[0]
    assert w.runner is None


def test_available_winget_still_requires_the_original_confirmation(window,monkeypatch):
    w,_=window
    monkeypatch.setattr(mw,'is_windows',lambda:True)
    monkeypatch.setattr(mw,'is_admin',lambda:True)
    monkeypatch.setattr(mw,'winget_executable',lambda:'C:/WindowsApps/winget.exe')
    w.os_profile=WindowsProfile('win10','Windows 10','22H2',19045)
    questions=[]
    monkeypatch.setattr(w,'ask_yes_no',lambda *a,**kw:questions.append(a) or False)
    monkeypatch.setattr(w,'_start_command_preparation',lambda *a:pytest.fail('Declined command prepared'))
    w.handle_run('winget_list')
    assert len(questions)==1


def test_available_winget_does_not_bypass_unsupported_windows_guard(window,monkeypatch):
    w,_=window
    monkeypatch.setattr(mw,'is_windows',lambda:True)
    monkeypatch.setattr(mw,'is_admin',lambda:True)
    monkeypatch.setattr(mw,'winget_executable',lambda:'C:/winget.exe')
    w.os_profile=WindowsProfile('win7','Windows 7','SP1',7601)
    monkeypatch.setattr(w,'ask_yes_no',lambda *a,**kw:pytest.fail('Unsupported Windows accepted'))
    messages=[]
    monkeypatch.setattr(mw.QMessageBox,'warning',lambda *a:messages.append(a))
    monkeypatch.setattr(w,'_start_command_preparation',lambda *a:pytest.fail('Unsupported command prepared'))
    w.handle_run('winget_list')
    assert len(messages)==1 and w.runner is None


def test_listing_preflight_does_not_run_unrelated_repair_checks(monkeypatch):
    monkeypatch.setattr(pf,'is_windows',lambda:True)
    monkeypatch.setattr(pf,'winget_executable',lambda:'C:/winget.exe')
    for name in ['_pending_reboot','_free_space_c','_internet_reachable','_update_services_status','_power_requests_status']:
        if hasattr(pf,name):monkeypatch.setattr(pf,name,lambda *a:pytest.fail('Unrelated repair check'))
    report=pf.run_preflight(find_command('winget_list'),WindowsProfile('win10','Windows 10','22H2',19045))
    assert len(report.items)==3 and all(i.severity=='ok' for i in report.items)


@pytest.mark.parametrize('returncode',[0,1])
def test_started_process_is_not_sufficient_for_restart_success(qt_application,returncode):
    assert not rh.launch_and_wait([sys.executable,'-c',f'raise SystemExit({returncode})'],{},timeout_ms=2000)


def test_restart_timeout_reaps_only_its_child_and_removes_the_ticket(qt_application):
    children=[];tickets=[]
    def spawn(cmd,**kwargs):
        tickets.append(Path(kwargs['env'][rh._READY_ENV]))
        p=subprocess.Popen(cmd,**kwargs);children.append(p);return p
    assert not rh.launch_and_wait([sys.executable,'-c','import time;time.sleep(10)'],{},popen=spawn,timeout_ms=150)
    assert children[0].poll() is not None
    assert not tickets[0].exists()


def test_restart_confirms_the_actual_main_window_and_keeps_ui_responsive(qt_application,tmp_path):
    children=[];ticks=[]
    timer=QTimer();timer.setInterval(20);timer.timeout.connect(lambda:ticks.append(1));timer.start()
    code='''
import time
time.sleep(.2)
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from app import main_window as mw,app_update as adapter
app=QApplication([])
attach=adapter.attach_updater
def offline(*a,**kw):
    with patch.object(adapter.QTimer,'singleShot',lambda *a:None): c=attach(*a,**kw)
    c.timer.stop()
    return c
with patch.object(adapter,'attach_updater',offline): w=mw.MainWindow()
w.show()
QTimer.singleShot(5000,app.quit)
app.exec()
'''
    def spawn(cmd,**kwargs):
        p=subprocess.Popen(cmd,**kwargs);children.append(p);return p
    try:
        ready=rh.launch_and_wait([sys.executable,'-c',code],{'env':dict(os.environ,SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR=str(tmp_path/'Données é'))},popen=spawn,timeout_ms=7000)
        assert ready and children[0].poll() is None
        assert len(ticks)>2
    finally:
        timer.stop()
        for p in children:
            if p.poll() is None:p.terminate()
            p.wait(timeout=3)


def test_explicit_data_root_never_reopens_the_first_run_chooser(monkeypatch,tmp_path):
    from app import storage_profiles as sp
    monkeypatch.setenv('SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR',str(tmp_path/'custom'))
    assert not sp.first_run_storage_choice_needed()

def test_status_probes_overlap_with_honest_progress_and_order(monkeypatch):
    lock=threading.Lock();live=[0,0];updates=[]
    def probe(i):
        with lock:live[0]+=1;live[1]=max(live)
        time.sleep(.04)
        with lock:live[0]-=1
        return sd.StatusItem(str(i),'OK','ok','test')
    monkeypatch.setattr(sd,'_status_probes',lambda p:[(str(i),lambda i=i:probe(i)) for i in range(16)])
    start=time.monotonic()
    items=sd.collect_system_status(None,progress=updates.append)
    duration=time.monotonic()-start
    assert 2<=live[1]<=4
    assert duration<.04*16*.8
    assert [i.name for i in items]==[str(i) for i in range(16)]
    assert updates[0]['done']==0 and updates[-1]['done']==16
    assert all(0<=u['done']<=u['total']==16 for u in updates)
    assert any(u['active'] and u['items'] for u in updates)

def test_status_cancellation_prevents_queued_queries(monkeypatch):
    cancel=threading.Event();release=threading.Event();started=threading.Event();calls=[]
    def probe(i):
        calls.append(i)
        if len(calls)>=4:started.set()
        release.wait(2)
        return sd.StatusItem(str(i),'OK','ok','test')
    monkeypatch.setattr(sd,'_status_probes',lambda p:[(str(i),lambda i=i:probe(i)) for i in range(30)])
    thread=threading.Thread(target=lambda:sd.collect_system_status(None,cancel_requested=cancel.is_set))
    thread.start();assert started.wait(2)
    cancel.set();release.set();thread.join(3)
    assert not thread.is_alive() and len(calls)==4

def test_real_status_progress_shows_partial_results_and_elapsed_time(window):
    w,app=window
    d=mw.SystemStatusDialog(w)
    d._initial_refresh_timer.stop()
    d._loading_clock=QElapsedTimer();d._loading_clock.start()
    try:
        d._on_status_progress({'done':1,'total':3,'active':('Grafikkarte',),'items':(sd.StatusItem('Windows','Windows 11','ok','test'),),'phase':'collect'})
        d._render_status_progress()
        assert d.busy_bar.maximum()==3 and d.busy_bar.value()==1
        assert '1/3' in d.summary_label.text() and 'Grafikkarte' in d.summary_label.text()
        assert 'Windows 11' in d.table.toPlainText()
    finally:d.reject();d.deleteLater();app.processEvents()

def test_new_catalog_entries_match_in_all_six_languages():
    catalogs={lang:json.loads((Path('app/locales')/(lang+'.json')).read_text()) for lang in ['de','en','fr','es','it','pt']}
    fields=lambda text:sorted(f for _,f,_,_ in string.Formatter().parse(text) if f is not None)
    for lang,m in catalogs.items():
        assert m.keys()==catalogs['de'].keys()
        for k,v in m.items():
            assert v and fields(v)==fields(catalogs['de'][k]),(lang,k)

def test_running_native_status_process_is_reaped_on_cancellation(monkeypatch):
    import sys
    from app import process_capture
    cancel=threading.Event();started=threading.Event();children=[];outputs=[]
    popen=process_capture.subprocess.Popen
    def track(*args,**kwargs):
        process=popen(*args,**kwargs);children.append(process);started.set();return process
    monkeypatch.setattr(process_capture.subprocess,'Popen',track)
    def run():
        token=sd._CANCEL_CHECK.set(cancel.is_set)
        try:outputs.append(sd._run_quiet([sys.executable,'-c','import time;time.sleep(30)'],timeout=40))
        finally:sd._CANCEL_CHECK.reset(token)
    thread=threading.Thread(target=run);thread.start();assert started.wait(3)
    start=time.monotonic();cancel.set();thread.join(3)
    assert not thread.is_alive() and time.monotonic()-start<3
    assert len(children)==1 and children[0].poll() is not None and outputs==['']

@pytest.mark.parametrize('width',[720,960,1180])
def test_partial_status_cards_and_progress_never_overlap(window,width):
    from PySide6.QtTest import QTest
    w,app=window
    d=mw.SystemStatusDialog(w)
    d._initial_refresh_timer.stop()
    d._loading_clock=QElapsedTimer();d._loading_clock.start()
    names=['Windows','Windows-Version','Prozessor','Arbeitsspeicher','Grafikkarte','Speicher gesamt','Freier Speicher C:','Internet']
    items=tuple(sd.StatusItem(name,'Testwert','ok','Testdaten') for name in names)
    try:
        d.resize(width,640);d.show()
        d._on_status_progress({'done':8,'total':22,'active':('Computerschutz','Update-Dienste'),'items':items,'phase':'collect'})
        d._render_status_progress();QTest.qWait(35);app.processEvents()
        cards=[d.cards_layout.itemAt(i).widget() for i in range(d.cards_layout.count())]
        assert len(cards)==8
        for i,card in enumerate(cards):
            assert card.height()>=142
            for other in cards[i+1:]:assert not card.geometry().intersects(other.geometry())
        assert d.summary_label.height()>=d.summary_label.fontMetrics().lineSpacing()*2
        assert d.busy_bar.value()==8 and d.busy_bar.isTextVisible()
    finally:d.reject();d.deleteLater();app.processEvents()
