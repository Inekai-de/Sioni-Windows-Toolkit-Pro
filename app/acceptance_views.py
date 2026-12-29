"""Real Qt interactions with isolated fixture data, never live service mutations.

Called only after acceptance_request has verified ownership of a new test profile.
"""
from __future__ import annotations

import zipfile
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from .app_info import REPORT_DIR


def check_new_views(parent, app) -> list[str]:
    from .diagnostic_views import SupportPreviewDialog, MemoryResultsDialog
    from .memory_diagnostics import MemoryDiagnosticResult, PROVIDER
    from .support_privacy import SupportSnapshot
    from .main_window import HistoryDialog
    from .history_store import _connect
    results = []

    def click_column(view, col):
        header = view.header() if hasattr(view, 'header') else view.horizontalHeader()
        if not header.sectionsClickable():
            raise RuntimeError('Result view header is not clickable')
        QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(header.sectionViewportPosition(col) + header.sectionSize(col)//2,
                                max(1, header.height()//2)))
        app.processEvents()
        QTest.qWait(30)
        app.processEvents()

    snapshot = SupportSnapshot((('fixture.json', '{"username":"Acceptance User","ip_address":"192.0.2.1","path":"C:\\\\Users\\\\Acceptance User\\\\secret.txt"}'),))
    destination = REPORT_DIR / 'supportpakete'
    before = set(destination.glob('*.zip'))
    preview = SupportPreviewDialog(snapshot, parent)
    preview.show(); app.processEvents()
    if not all(x.isChecked() for x in (preview.identities, preview.paths, preview.network)):
        raise RuntimeError('Preview privacy defaults are not enabled')
    if b'192.0.2.1' in dict(preview.preview.entries)['fixture.json']:
        raise RuntimeError('Default preview did not redact the fixture address')
    preview.reject(); app.processEvents()
    if set(destination.glob('*.zip')) != before:
        raise RuntimeError('Preview cancellation created an archive')
    preview.deleteLater()
    preview = SupportPreviewDialog(snapshot, parent)
    preview.show(); app.processEvents()
    expected = dict(preview.preview.entries)
    QTest.mouseClick(preview.save, Qt.MouseButton.LeftButton)
    app.processEvents()
    if preview.saved_path is None:
        raise RuntimeError('Actual preview export click did not create the archive')
    with zipfile.ZipFile(preview.saved_path) as archive:
        if {n: archive.read(n) for n in archive.namelist()} != expected:
            raise RuntimeError('ZIP differs from approved preview bytes')
    preview.deleteLater()
    results.append('real_support_preview_cancel_and_export_exact_bytes')

    # Real QThread and result widgets, with fixed event data rather than a Windows query.
    records = tuple(MemoryDiagnosticResult(1201, n, f'2026-08-{n:02d}T12:00:00Z', PROVIDER,
                                          f'Fixture event {n}', f'<Event id="{n}"/>') for n in (2, 1))
    dialog = MemoryResultsDialog(parent, reader=lambda cancelled: records)
    dialog.show()
    for _ in range(100):
        app.processEvents(); QTest.qWait(10)
        if dialog.worker is None and dialog.table.rowCount() == 2:
            break
    if dialog.worker is not None or dialog.table.rowCount() != 2:
        raise RuntimeError('Memory-result worker did not finish/populate')
    click_column(dialog.table, 2)
    ids = lambda: [int(dialog.table.item(i, 2).text()) for i in range(2)]
    if ids() != [1, 2]:
        raise RuntimeError('Memory result IDs did not sort ascending')
    click_column(dialog.table, 2)
    if ids() != [2, 1]:
        raise RuntimeError('Memory result IDs did not sort descending')
    dialog.table.setCurrentCell(0, 0); app.processEvents()
    if 'Fixture event 2' not in dialog.text.toPlainText():
        raise RuntimeError('Sorted memory row lost its detail binding')
    dialog.reject(); dialog.deleteLater()
    results.append('real_memory_result_thread_header_click_and_detail_binding_fixture')

    # The database here belongs only to the guarded disposable acceptance Data.
    with _connect() as con:
        if con.execute('SELECT COUNT(*) FROM command_history').fetchone()[0]:
            raise RuntimeError('Acceptance history fixture refuses nonempty history')
        columns = [row[1] for row in con.execute('PRAGMA table_info(command_history)') if row[1] != 'id']
        for n in range(205, 0, -1):
            values = {key: '' for key in columns}
            values.update(title=f'Acceptance {n}', command_id=f'acceptance_{n}', exit_code=0,
                          admin_state=0, risk='low', started_at='2026-08-01T12:00:00',
                          finished_at='2026-08-01T12:00:01', created_at='2026-08-01T12:00:01')
            con.execute(f'INSERT INTO command_history ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})',
                        [values[key] for key in columns])
    history = HistoryDialog(parent, parent.theme)
    history.show(); app.processEvents()
    click_column(history.history_tree, 1)
    titles = lambda: [history.history_tree.topLevelItem(i).text(1) for i in range(history.history_tree.topLevelItemCount())]
    if titles() != [f'Acceptance {n}' for n in range(1, 101)]:
        raise RuntimeError('History sorting did not cover all rows before first-page selection')
    QTest.mouseClick(history.page_next, Qt.MouseButton.LeftButton); app.processEvents()
    if titles() != [f'Acceptance {n}' for n in range(101, 201)]:
        raise RuntimeError('History next page did not retain global sorting')
    click_column(history.history_tree, 1)
    if titles() != [f'Acceptance {n}' for n in range(205, 105, -1)]:
        raise RuntimeError('History descending click did not reset pagination/global order')
    history.reject(); history.deleteLater()
    results.append('real_history_205_rows_header_click_and_next_page')
    return results
