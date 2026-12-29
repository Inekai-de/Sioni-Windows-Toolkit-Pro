from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QCoreApplication,QEvent
from test_200_icons_and_performance import qt_application,window
from app.command_view import TOOLS
from app.command_catalog import find_command
from app import repair_safety


def test_search_reuse_and_selection(window,monkeypatch):
    w,app=window
    w.resize(1280,720)
    w._set_surface('tiles',remember=False)
    shell=w.tile_shell
    shell.navigate('__all__')
    QTest.qWait(170)
    assert '102 von 102' in w.command_count_label.text()
    cards={c.command_id:c for c in shell.command_cards}
    assert len(cards)==102
    renders=[]
    show=w._show_spec_in_detail
    def render(spec):
        renders.append(spec.id)
        show(spec)
    monkeypatch.setattr(w,'_show_spec_in_detail',render)
    calls=[]
    monkeypatch.setattr(w,'handle_run',calls.append)
    QTest.mouseClick(cards['sfc_verifyonly'],Qt.MouseButton.LeftButton)
    QTest.qWait(200)
    assert not calls and renders==['sfc_verifyonly']
    assert not w.btn_execute.visibleRegion().isEmpty()
    for mode in ('tiles','classic'):
        w._set_surface(mode,remember=False)
        for word in ('sfc /verifyonly','scannow','ipconfig','netsh','restorehealth'):
            w.search.setText(word)
            app.processEvents()
            assert w.command_tree.topLevelItemCount()>0,word
        w.search.clear()
        app.processEvents()
        if mode=='tiles':
            assert all(cards[c.command_id] is c for c in shell.command_cards)
    w.resize(800,600)
    QTest.qWait(150)
    assert w.command_tree.isColumnHidden(1) and w.command_tree.isColumnHidden(3)
    assert w.command_tree.columnWidth(0)>200


def test_menu_ownership(window,monkeypatch):
    w,app=window
    def counts():
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        app.processEvents()
        return (len(w.findChildren(QAction)),len(w.findChildren(QMenu)))
    initial=counts()
    for lang in ['en','de']*5:
        w._set_status_language(lang)
        assert counts()==initial
    assert all(find_command(cid) for cid in TOOLS.values())
    calls=[]
    monkeypatch.setattr(w,'handle_run',calls.append)
    next(a for a in w.findChildren(QAction) if a.text()=='Datenträgerverwaltung').trigger()
    assert calls==['disk_management']


def test_fallback_log(tmp_path,monkeypatch):
    from app import app_info,recovery_log
    monkeypatch.setattr(app_info,'LOG_DIR',tmp_path)
    monkeypatch.setattr(recovery_log,'_seen',set())
    for i in range(3):
        try:
            raise OSError('private content')
        except OSError:
            recovery_log.note()
    log=(tmp_path/'fallback.log').read_text()
    assert log.count('OSError')==1 and 'private content' not in log
