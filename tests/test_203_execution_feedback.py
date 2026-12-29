"""Regression scenarios: real UI, synthetic Windows output, no system commands."""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox
from app.command_catalog import find_command
from app.output_analysis import analyze_command_output
from app.assistant_advisor import advise_next_step
from app.execution_feedback import restart_state, result_text, GUIDANCE
from app.localization import Translator, SUPPORTED_LANGUAGES
from app import main_window as mw
from test_200_icons_and_performance import qt_application, window  # noqa: F401

CLEAN = 'Windows Resource Protection did not find any integrity violations.'

@pytest.mark.parametrize('cid,text,code,level,next_id', [
    ('dism_scanhealth', 'No component store corruption detected.', 0, 'success', 'sfc_verifyonly'),
    ('dism_checkhealth', 'The component store is repairable.', 0, 'warning', 'dism_restorehealth'),
    ('dism_scanhealth', 'The component store cannot be repaired.', 0, 'error', None),
    ('dism_scanhealth', 'Unexpected text in an unknown language', 0, 'info', None),
    ('sfc_scannow', CLEAN, 0, 'success', None),
    ('sfc_scannow', CLEAN, -1, 'error', None),
    ('sfc_scannow', CLEAN, 5, 'error', None),
    ('sfc_scannow', 'Windows Resource Protection found corrupt files but was unable to fix some of them.', 0, 'warning', 'dism_restorehealth'),
    ('chkdsk_scan', 'Errors found.\n0 KB in bad sectors', 0, 'warning', 'chkdsk_f_terminal'),
    ('chkdsk_scan', '0 KB in bad sectors', 0, 'success', None),
    ('chkdsk_scan', 'Windows has made corrections.\nNo further action is required.', 0, 'warning', None),
    ('chkdsk_scan', 'Windows has scanned the file system and found no problems.\n0 KB in bad sectors', 0, 'success', None),
])
def test_result_and_advice_do_not_turn_negations_or_incomplete_runs_into_repairs(cid,text,code,level,next_id):
    spec=find_command(cid)
    result=analyze_command_output(spec,text,code,admin_state=True)
    assert result.level == level
    advice=advise_next_step(spec,result,Translator('de'),admin_state=True)
    assert advice.next_command_id == next_id
    if text == '0 KB in bad sectors':
        assert 'CHKDSK clean' not in result.matched

@pytest.mark.parametrize('code,output,state', [
    (0,CLEAN,'not_reported'),(-1,CLEAN,'unknown'),
    (3010,'The restore operation completed successfully.','required'),
    (0,'A restart is required.','required'),
    (0,'A restart is not required.','not_reported'),
    (0,'Restart required: No','not_reported'),
])
def test_restart_is_based_on_the_run_not_negative_or_missing_evidence(code,output,state):
    spec=find_command('dism_restorehealth' if code==3010 else 'sfc_scannow')
    analysis=analyze_command_output(spec,output,code)
    assert restart_state(spec,analysis,output,code)==state

@pytest.mark.parametrize('lang',SUPPORTED_LANGUAGES)
def test_new_text_is_translated_without_losing_placeholders(lang):
    root=Path(mw.__file__).parent/'locales'
    de=json.loads((root/'de.json').read_text())
    locale=json.loads((root/f'{lang}.json').read_text())
    import string
    placeholders=lambda value:{field for _,field,_,_ in string.Formatter().parse(value) if field}
    keys=[key for key in de if key.startswith(('feedback.','output.analysis.203.'))]
    assert len(keys)>=30
    for key in keys:
        assert key in locale
        assert placeholders(locale[key])==placeholders(de[key]),key
        if lang!='de':assert locale[key]!=de[key],key
    result=analyze_command_output(find_command('sfc_scannow'),CLEAN,-1)
    text=result_text(find_command('sfc_scannow'),result,CLEAN,-1,Translator(lang),'SFC')
    assert '{' not in text
    if lang!='de':assert 'Vorgang nicht abgeschlossen' not in text

class FakeRunner(QObject):
    output=Signal(str)
    started=Signal(str)
    finished=Signal(int)
    failed=Signal(str)
    def __init__(self,spec,translator=None,parent=None):
        super().__init__(parent);self.spec=spec;self.cancelled=False;self.started_once=0
    def start(self):
        self.started_once+=1;self.started.emit(self.spec.commands[0])
    def cancel(self):self.cancelled=True
    def isRunning(self):return True


def install_runner(monkeypatch):
    monkeypatch.setattr(mw,'RunnerHandle',FakeRunner)
    monkeypatch.setattr(mw,'history_report_settings',lambda:(False,False))


def test_fragmented_output_summary_and_execution_guards(window,monkeypatch):
    w,app=window;install_runner(monkeypatch)
    spec=find_command('sfc_scannow')
    w._start_capture_command(spec);runner=w.runner
    w._start_capture_command(find_command('dism_scanhealth'))
    assert w.runner is runner and runner.started_once==1
    w._show_spec_in_detail(spec)
    assert not w.btn_execute.isEnabled() and not w.btn_terminal.isEnabled()
    monkeypatch.setattr(mw,'open_terminal',lambda *a,**k:pytest.fail('A second command was launched'))
    w._run_selected_terminal()
    for chunk in ['Windows Resource Protection did not find any integ','rity violations.','\n']:
        runner.output.emit(chunk)
    runner.finished.emit(0);app.processEvents()
    assert w.runner is None
    assert w.last_output_analysis.matched==('SFC clean',)
    assert 'Neustart:' in w.run_feedback.text()
    assert 'Nächster Schritt:' in w.run_feedback.text()
    assert 'keinen erforderlichen Neustart' in w.run_feedback.text()
    assert not w._run_feedback_timer.isActive()
    assert not w._output_pending
    assert w.btn_execute.isEnabled()
    assert 'AUSWERTUNG' in w.output.toPlainText()
    w._start_capture_command(spec)
    assert 'Laufzeit' in w.run_feedback.text() and 'Ergebnis –' not in w.run_feedback.text()
    w.runner.finished.emit(-1)


def test_cancel_is_confirmed_and_progress_waits_for_actual_finish(window,monkeypatch):
    w,app=window;install_runner(monkeypatch)
    w._start_capture_command(find_command('sfc_scannow'));r=w.runner
    monkeypatch.setattr(w,'ask_yes_no',lambda *a,**k:False)
    w.cancel_running();assert not r.cancelled
    monkeypatch.setattr(w,'ask_yes_no',lambda *a,**k:True)
    w.cancel_running();assert r.cancelled and w.runner is r
    assert not w.btn_cancel.isEnabled()
    assert w.command_progress.maximum()!=100 or w.command_progress.value()!=100
    assert 'Abbruch angefordert' in w.run_feedback.text()
    r.output.emit(CLEAN);r.finished.emit(-1);app.processEvents()
    assert w.last_output_analysis.level=='error'
    assert 'unvollständigen' in w.run_feedback.text()


def test_bulk_log_rendering_preserves_text_and_clear_export_boundaries(window):
    w,app=window;w._clear_output()
    for i in range(500):w.append_output(f'entry {i}\n')
    assert w._output_pending
    w._flush_output()
    content=w.output.toPlainText()
    assert all(f'entry {i}\n' in content+'\n' for i in range(500))
    scroll=w.output.verticalScrollBar();scroll.setValue(0)
    w.append_output('new while reading');w._flush_output()
    assert scroll.value()==0
    w.append_output('pending before clear');w._clear_output();app.processEvents()
    assert not w.output.toPlainText() and not w._output_pending


def test_guidance_is_in_existing_description_for_both_modes(window):
    w,app=window
    for mode in [mw.UI_MODE_EXPERT,mw.UI_MODE_BEGINNER]:
        w.ui_mode=mode
        for cid in GUIDANCE:
            spec=find_command(cid);w._show_spec_in_detail(spec)
            assert 'Einordnung in die Reihenfolge' in w.detail_text.toPlainText(),cid
    assert w.runner is None

@pytest.mark.parametrize('pending',['command_preflight_pending_spec','restore_point_pending_spec'])
def test_preparation_cannot_be_bypassed_via_terminal_or_second_command(window,monkeypatch,pending):
    w,app=window
    setattr(w,pending,find_command('sfc_scannow'))
    monkeypatch.setattr(mw,'open_terminal',lambda *a,**k:pytest.fail('Terminal bypassed preparation'))
    monkeypatch.setattr(w,'_start_command_preparation',lambda *a:pytest.fail('Second preparation started'))
    monkeypatch.setattr(QMessageBox,'information',lambda *a:None)
    w._run_selected_terminal()
    w.handle_run('dism_scanhealth')
    assert w.runner is None
    setattr(w,pending,None)


def test_restart_exit_code_is_not_displayed_as_failure(window,monkeypatch):
    w,app=window;install_runner(monkeypatch)
    w._start_capture_command(find_command('dism_restorehealth'))
    w.runner.output.emit('The restore operation completed successfully.\n')
    w.runner.finished.emit(3010);app.processEvents()
    assert w.command_progress.format()=='Neustart erforderlich'
    assert 'Für diesen Vorgang erforderlich' in w.run_feedback.text()
