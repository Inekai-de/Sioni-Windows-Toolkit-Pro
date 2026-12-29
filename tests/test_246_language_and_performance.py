"""Cross-language command boundaries and bounded background work; no Windows repairs."""
from __future__ import annotations
import json
import string
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from app import main_window as mw, status_dashboard as sd, diagnostics, windows_update_center as wu, preflight as pf
from app.localization import Translator
from app.powershell_literals import single_quoted
from app.process_capture import ProcessCaptureCancelled
from test_200_icons_and_performance import qt_application, window  # noqa: F401

LANGUAGES = ('de', 'en', 'fr', 'es', 'it', 'pt')
ROOT = Path(__file__).resolve().parents[1]
SCORES = dict(CPUScore=8.1, MemoryScore=8.2, GraphicsScore=7.3, D3DScore=8.4,
              DiskScore=8.5, WinSPRLevel=7.3, WinSATAssessmentState=1)


def worker(language):
    w = mw.PerformanceCheckWorker()
    w._translator = Translator(language)
    return w


def test_catalogs_have_same_keys_nonempty_values_and_matching_placeholders():
    catalogs = {l: json.loads((ROOT / f'app/locales/{l}.json').read_text()) for l in LANGUAGES}
    def fields(text):
        return sorted((f, spec, conv) for _, f, spec, conv in string.Formatter().parse(text) if f is not None)
    for language, catalog in catalogs.items():
        assert catalog.keys() == catalogs['de'].keys(), language
        for key, value in catalog.items():
            assert isinstance(value, str) and value.strip(), (language, key)
            assert '\ufffd' not in value, (language, key)
            assert fields(value) == fields(catalogs['de'][key]), (language, key)


def test_winsat_program_is_identical_ascii_for_all_languages(monkeypatch, qt_application):
    monkeypatch.setattr(mw, 'os', SimpleNamespace(name='nt'))
    programs = []
    for language in LANGUAGES:
        w = worker(language)
        def capture(argv, **kw):
            programs.append(argv)
            assert kw['timeout_seconds'] == 60
            return 0, '\ufeff' + json.dumps(SCORES), ''
        monkeypatch.setattr(w, '_run_command', capture)
        data = w._read_winsat()
        assert data['base_score'] == 7.3
        assert [i['score'] for i in data['scores']] == [8.1, 8.2, 7.3, 8.4, 8.5]
    assert all(p == programs[0] for p in programs)
    assert programs[0][-1].isascii()
    assert 'ConvertTo-Json' in programs[0][-1]
    assert "throw" not in programs[0][-1]


@pytest.mark.parametrize('language', LANGUAGES)
@pytest.mark.parametrize('payload,key', [('null','performance.winsat_no_data'), ('[]','performance.winsat_no_data'),
                                       ('{}','performance.winsat_no_data'), ('42','performance.winsat_no_data'),
                                       ('{"x":1}','performance.winsat_no_data'), ('not json','performance.invalid_data')])
def test_empty_or_malformed_winsat_is_localized_after_execution(monkeypatch, qt_application, language, payload, key):
    monkeypatch.setattr(mw, 'os', SimpleNamespace(name='nt'))
    w = worker(language)
    monkeypatch.setattr(w, '_run_command', lambda *a, **k: (0, payload, ''))
    with pytest.raises(RuntimeError) as exc:
        w._read_winsat()
    assert str(exc.value) == Translator(language).text(key)


@pytest.mark.parametrize('value', [None, True, False, -1, float('nan'), float('inf'), -float('inf'), 'bad'])
def test_invalid_score_is_never_shown_as_success(qt_application, value):
    w = worker('fr')
    assert w._score_value({'x': value}, 'x') is None
    display = SimpleNamespace(_number=lambda n: str(n), _tr=Translator('fr').text)
    assert mw.PerformanceCheckDialog._format_score(display, value) == '—'
    assert mw.PerformanceCheckDialog._score_band(display, value) == 'neutral'
    assert mw.PerformanceCheckDialog._rating_color(display, value).name() == '#8b95a7'


@pytest.mark.parametrize('language', LANGUAGES)
def test_real_dialog_numbers_labels_reports_and_error_survive_finished(window, language):
    main, app = window
    main._translator = Translator(language)
    d = mw.PerformanceCheckDialog(main)
    d._initial_read_timer.stop()
    try:
        data = worker(language)._normalize_scores(SCORES)
        d.current_scores = data
        d._render_scores(data)
        expected = '7.3' if language == 'en' else '7,3'
        assert d.score_badge.text() == expected
        label = main._translator.text('performance.area.memory')
        assert d.table.item(1, 1).text() == label
        assert label in d.detail.toPlainText()
        assert label in d._report_text()
        for cls, method in [(mw.LiveTelemetryPanel, '_fmt_gb'), (mw.LiveSystemMonitorDialog, '_fmt_gb'),
                            (mw.DiagnoseHistoryDialog, '_fmt_score')]:
            dummy = SimpleNamespace(main=main)
            dummy._number = lambda value, digits=1: mw.LocalizedDialogMixin._number(dummy, value, digits)
            assert expected in getattr(cls, method)(dummy, 7.3)
        d._on_error('<localized error>')
        failed = d.status_label.text()
        d._on_finished()
        assert failed == main._translator.text('performance.failed') == d.status_label.text()
        assert '<localized error>' in d.detail.toPlainText()
    finally:
        d.reject()
        d.deleteLater()
        app.processEvents()


def test_performance_child_is_cancelled_and_reaped(qt_application):
    w = worker('de')
    cancelled = []
    def execute():
        try:
            w._run_command([sys.executable, '-c', 'import time; time.sleep(30)'])
        except ProcessCaptureCancelled:
            cancelled.append(True)
    w.run = execute
    start = time.monotonic()
    w.start()
    time.sleep(.2)
    w.requestInterruption()
    assert w.wait(4000)
    assert cancelled == [True]
    assert time.monotonic() - start < 4.3


@pytest.mark.parametrize('literal', ["C:/L'été/rapport.htm", 'C:/L’été/rapport.htm', '‘x’', 'áéîöçã', "x';$(bad);`q & y"])
def test_powershell_literals_preserve_smart_quotes_as_data(literal):
    quoted = single_quoted(literal)
    assert quoted[0] == quoted[-1] == "'"
    inner = quoted[1:-1]
    i = 0
    decoded = ''
    while i < len(inner):
        c = inner[i]
        if c in "'‘’":
            assert inner[i:i+2] == c*2
            i += 1
        decoded += c
        i += 1
    assert decoded == literal


def test_dashboard_retries_only_missing_gpu(monkeypatch):
    cpu = sd.StatusItem('Prozessor', 'CPU', 'ok', 'CPU erkannt')
    gpu = sd.StatusItem('Grafikkarte', '', 'warning', '')
    good_gpu = sd.StatusItem('Grafikkarte', 'GPU', 'ok', 'Grafikspeicher: 8 GB')
    other = sd.StatusItem('Windows', 'Windows 11', 'ok', 'unchanged')
    calls = []
    monkeypatch.setattr(sd, 'is_windows', lambda: True)
    monkeypatch.setattr(sd, 'collect_system_status', lambda p: calls.append('full') or (other, cpu, gpu))
    monkeypatch.setattr(sd, '_hardware_item_incomplete', lambda i: i.name == 'Grafikkarte' and not i.status)
    monkeypatch.setattr(sd, '_hardware_gpu_status', lambda: calls.append('gpu') or good_gpu)
    monkeypatch.setattr(sd, '_hardware_processor_status', lambda: pytest.fail('CPU was already complete'))
    result = sd.collect_system_status_with_retry(None, delay_seconds=0)
    assert calls == ['full', 'gpu']
    assert result['items'] == (other, cpu, good_gpu)
    assert result['attempts'] == 2 and result['retried'] and not result['partial']


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-16', 'cp1252', 'cp850'])
@pytest.mark.parametrize('module', [sd, wu, pf])
def test_windows_diagnostic_wrappers_keep_accents(monkeypatch, encoding, module):
    text = 'Prüfung: große Geräte; échec de la réparation; configuração.'
    result = SimpleNamespace(returncode=0, stdout=text.encode(encoding), stderr=b'')
    if module is sd:
        import sys
        script='import sys;sys.stdout.buffer.write('+repr(text.encode(encoding))+')'
        assert text in module._run_quiet([sys.executable,'-c',script])
    else:
        monkeypatch.setattr(module.subprocess, 'run', lambda *a, **k: result)
        assert text in module._run_quiet(['fake'])


def test_diagnostic_tail_reads_only_bounded_bytes(tmp_path, monkeypatch):
    p = tmp_path / 'large.log'
    p.write_bytes(b'x' * 2_000_000 + 'Réparation terminée.'.encode())
    real_open = Path.open
    reads = []
    class Stream:
        def __init__(self, file): self.file = file
        def __enter__(self): return self
        def __exit__(self, *args): self.file.close()
        def seek(self, *args): return self.file.seek(*args)
        def tell(self): return self.file.tell()
        def read(self, n): reads.append(n); return self.file.read(n)
    monkeypatch.setattr(Path, 'open', lambda self, *a, **k: Stream(real_open(self, *a, **k)))
    assert diagnostics._tail_text(p, max_chars=64).endswith('Réparation terminée.')
    assert reads == [64]


@pytest.mark.parametrize('language', LANGUAGES)
def test_localizing_all_commands_does_not_change_execution(language):
    from app.command_catalog import COMMANDS
    from app.command_localization import localized_command_title, localized_command_description
    before = tuple((c.id, c.commands, c.shell, c.admin_required) for c in COMMANDS)
    assert len(COMMANDS) == 103
    translator = Translator(language)
    for c in COMMANDS:
        assert localized_command_title(c, translator).strip()
        assert localized_command_description(c, translator).strip()
    assert before == tuple((c.id, c.commands, c.shell, c.admin_required) for c in COMMANDS)


SFC_FRAGMENTS = {
 'fr': ('aucune violation d’intégrité', 'fichiers endommagés et a pu les réparer', 'pas réussi à tous les réparer', 'pas réussi à effectuer l’opération'),
 'es': ('ninguna infracción de integridad', 'archivos dañados y los reparó', 'no pudo corregir algunos', 'no pudo realizar la operación'),
 'it': ('non ha trovato violazioni', 'file danneggiati e li ha ripristinati', 'non è stato possibile correggerne alcuni', 'non è riuscito a eseguire l’operazione'),
 'pt': ('não encontrou quaisquer violações de integridade', 'ficheiros danificados e reparou-os', 'não conseguiu corrigir alguns', 'não conseguiu efetuar a operação'),
}

@pytest.mark.parametrize('language', tuple(SFC_FRAGMENTS))
@pytest.mark.parametrize('position,matched', [(0,'SFC clean'), (1,'SFC repaired'), (2,'SFC unable'), (3,'SFC operation failed')])
def test_native_language_sfc_outcomes_independent_of_ui(language, position, matched):
    from app.output_analysis import analyze_command_output
    from app.command_catalog import find_command
    result = analyze_command_output(find_command('sfc_scannow'), SFC_FRAGMENTS[language][position], 0)
    assert matched in result.matched
    assert result.level == ('success' if position < 2 else 'warning' if position == 2 else 'error')

@pytest.mark.parametrize('label', ['Insgesamt','Total','Totale','Overall'])
def test_chkdsk_language_does_not_promote_phase_percent_to_overall(label):
    from app.command_progress import CommandProgressStream
    parser = CommandProgressStream()
    assert parser.feed_chkdsk_overall_percent('Fase 1: 87%') is None
    assert parser.feed_chkdsk_overall_percent(label + ': 12,5%') == 12


@pytest.mark.parametrize('language', LANGUAGES)
def test_history_bottleneck_uses_current_ui_language(language):
    t = Translator(language)
    dummy = SimpleNamespace(_tr=t.text)
    for raw, key in [('Prozessor','cpu'),('Arbeitsspeicher','memory'),('Grafik','graphics'),('3D-Grafik','d3d'),('Datenträger','disk')]:
        assert mw.LocalizedDialogMixin._performance_area(dummy, raw) == t.text('performance.area.' + key)
    assert mw.LocalizedDialogMixin._performance_area(dummy, 'Custom adapter') == 'Custom adapter'
