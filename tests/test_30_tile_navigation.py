"""User paths across both 3.0 layouts; no Windows command is executed."""

import contextlib
import json
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_200_icons_and_performance import qt_application as application_fixture
from test_200_icons_and_performance import window

from app import main_window as mw
from app import tile_shell
from app.command_catalog import COMMANDS

qt_application = application_fixture


@pytest.fixture(params=["A", "B"])
def layout_window(qt_application, tmp_path, monkeypatch, request):
    monkeypatch.setattr(tile_shell, "LAYOUT_VARIANT", request.param)
    generator = window.__wrapped__(qt_application, tmp_path, monkeypatch)
    w, app = next(generator)
    w.tile_shell.navigate("home")
    yield w, app
    with contextlib.suppress(StopIteration):
        next(generator)


@pytest.mark.parametrize("area", tile_shell.AREAS, ids=lambda area: area.key)
def test_each_home_card_opens_its_category_and_start_returns(layout_window, area, monkeypatch):
    w, app = layout_window
    calls = []
    monkeypatch.setattr(w, "handle_run", lambda command_id: calls.append(command_id))
    card = w.tile_shell.home_cards[tile_shell.AREAS.index(area)]
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert w.tile_shell.page == "commands"
    assert w._current_category() == area.category
    assert w.tile_shell.start_button.isVisible()
    assert not w.category_list.isVisible()
    assert not calls
    QTest.mouseClick(w.tile_shell.start_button, Qt.MouseButton.LeftButton)
    assert w.tile_shell.page == "home"
    assert w.tile_shell.stack.currentWidget() is w.tile_shell.home_scroll


def test_every_existing_command_remains_reachable_without_automatic_execution(layout_window, monkeypatch):
    w, _app = layout_window
    calls = []
    monkeypatch.setattr(w, "handle_run", calls.append)
    w.tile_shell.navigate("__all__")
    found = set()
    for card in w.tile_shell.command_cards:
        QTest.mouseClick(card, Qt.MouseButton.LeftButton)
        assert w.selected_command_id == card.command_id
        assert w.detail_title.text() == w._command_title(mw.find_command(card.command_id))
        found.add(card.command_id)
    assert found == {command.id for command in COMMANDS} - {"component_cleanup_resetbase"}
    assert not calls
    assert len(w.tile_shell.command_cards) == len(COMMANDS) - 1


def test_card_selection_uses_existing_execute_and_terminal_controls(layout_window, monkeypatch):
    w, _app = layout_window
    calls = []
    monkeypatch.setattr(w, "handle_run", calls.append)
    w.select_command_by_id("sfc_scannow")
    assert w.tile_shell.page == "commands"
    assert any(card.isChecked() and card.command_id == "sfc_scannow" for card in w.tile_shell.command_cards)
    w.btn_execute.click()
    assert calls == ["sfc_scannow"]
    assert w.btn_copy_selected.isEnabled() and w.btn_details_selected.isEnabled()


def test_missing_winget_stays_selectable_with_existing_dependency_explanation(layout_window, monkeypatch):
    w, _app = layout_window
    monkeypatch.setattr(mw, "winget_executable", lambda: None)
    monkeypatch.setattr(tile_shell, "winget_executable", lambda: None)
    w.select_command_by_id("winget_list")
    card = next(card for card in w.tile_shell.command_cards if card.command_id == "winget_list")
    assert card.unavailable and card.isEnabled()
    card.click()
    assert not w.btn_execute.isEnabled() and not w.btn_terminal.isEnabled()
    assert "sioni:winget-recheck" in w.detail_text.toHtml()
    assert "learn.microsoft.com" in w.detail_text.toHtml()


def test_search_from_home_uses_all_commands_and_empty_results_do_not_leave_stale_actions(layout_window):
    w, _app = layout_window
    w.search.setText("sfc")
    assert w.tile_shell.page == "commands"
    assert w._current_category() is None
    assert w.command_tree.topLevelItemCount() >= 1
    assert all(
        "sfc" in w.command_tree.topLevelItem(i).text(0).lower() for i in range(w.command_tree.topLevelItemCount())
    )
    w.search.setText("no-such-command-7349847")
    assert not w.tile_shell.command_cards
    assert not w.btn_execute.isEnabled()
    assert not w.btn_terminal.isEnabled()


def test_list_view_and_favorites_keep_the_existing_model(layout_window):
    w, _app = layout_window
    w.select_command_by_id("sfc_scannow")
    w.comfort.toggle_favorite()
    w.tile_shell.navigate("__favorites__")
    assert any(card.command_id == "sfc_scannow" for card in w.tile_shell.command_cards)
    w.tile_shell.list_toggle.setChecked(True)
    assert w.command_tree.isVisible()
    assert not w.tile_shell.card_container.isVisible()
    w.tile_shell.list_toggle.setChecked(False)
    assert w.tile_shell.card_container.isVisible()
    assert not w.command_tree.isVisible()


@pytest.mark.parametrize("language", ["de", "en", "fr", "es", "it", "pt"])
@pytest.mark.parametrize("theme", ["dark_gray", "dark", "light", "light_elegant"])
def test_language_and_theme_changes_keep_working_navigation(layout_window, language, theme):
    w, app = layout_window
    w.set_theme(theme)
    w._set_status_language(language)
    w.tile_shell.navigate("Systemdateien")
    app.processEvents()
    assert w.tile_shell.start_button.text() == w._tr("tiles.start")
    assert w.tile_shell.page_banner.heading.text() == w._tr("tiles.repair.title")
    assert w.tile_shell.colors["text"] == ("#f0f4fa" if theme in {"dark", "dark_gray"} else "#1a2c42")
    assert len(w.tile_shell.command_cards) == 8
    assert not w.tile_shell.start_button.icon().isNull()


@pytest.mark.parametrize("size", [(800, 600), (1280, 720), (1600, 900), (1920, 1080), (2560, 1440)])
def test_small_and_large_windows_reflow_without_a_horizontal_scrollbar(layout_window, size):
    w, app = layout_window
    w.resize(*size)
    app.processEvents()
    for category in ["home", "Systemdateien", "Netzwerk", "Store & Apps"]:
        w.tile_shell.navigate(category)
        app.processEvents()
        assert w.size().width() == size[0]
        assert w.tile_shell.start_button.isVisible()
        scroll = w.tile_shell.home_scroll if category == "home" else w.tile_shell.command_scroll
        assert scroll.horizontalScrollBar().maximum() == 0
        assert scroll.widget().width() <= scroll.viewport().width()


def test_start_button_works_with_keyboard_and_output_is_still_accessible(layout_window):
    w, app = layout_window
    w.tile_shell.navigate("Datenträger")
    w.tile_shell.start_button.setFocus()
    QTest.keyClick(w.tile_shell.start_button, Qt.Key.Key_Space)
    assert w.tile_shell.page == "home"
    w.append_output("Synthetic output sample")
    QTest.qWait(80)
    w.show_output_viewer()
    app.processEvents()
    assert w.tile_shell.page == "home"
    assert w._live_output_dialog.isVisible()
    assert w.output.isVisible()
    assert "Synthetic output sample" in w.output.toPlainText()


def test_new_text_is_present_in_all_six_catalogs():
    root = Path(mw.__file__).parent / "locales"
    catalogs = [json.loads((root / f"{lang}.json").read_text()) for lang in ("de", "en", "fr", "es", "it", "pt")]
    keys = {key for key in catalogs[0] if key.startswith("tiles.")}
    assert len(keys) >= 34
    for catalog in catalogs:
        assert keys <= catalog.keys()
        assert all(catalog[key].strip() for key in keys)


def test_both_packaged_layouts_have_all_photos_and_native_icons():
    assets = Path(mw.__file__).parent / "assets"
    for area in tile_shell.AREAS:
        assert (assets / "tiles" / f"{area.image}.jpg").stat().st_size > 1000
        assert (assets / "tiles" / f"b_{area.image}.jpg").stat().st_size > 1000
        assert (assets / area.icon).is_file()
        assert (assets / "white" / area.icon).is_file()
    assert (assets / "white/ico_home.svg").is_file()


@pytest.mark.parametrize("language", ["de", "en", "fr", "es", "it", "pt"])
def test_translated_controls_fit_an_800_pixel_window(layout_window, language):
    w, app = layout_window
    w._set_status_language(language)
    w.resize(800, 600)
    w.tile_shell.navigate("Systemdateien")
    app.processEvents()
    app.processEvents()
    scroll = w.tile_shell.command_scroll
    assert w.width() == 800
    assert scroll.widget().width() <= scroll.viewport().width()
    assert scroll.horizontalScrollBar().maximum() == 0
    for button, *_ in w.tile_shell.nav_buttons:
        assert w.tile_shell.header.rect().contains(button.geometry())
    scroll.ensureWidgetVisible(w.btn_execute)
    app.processEvents()
    assert scroll.viewport().rect().contains(w.btn_execute.mapTo(scroll.viewport(), w.btn_execute.rect().center()))


def test_column_sorting_is_reflected_in_tiles_without_losing_selection(layout_window):
    w, app = layout_window
    w.tile_shell.navigate("Netzwerk")
    w.tile_shell.select_command("renew_ip")
    w.command_order_combo.setCurrentIndex(1)
    app.processEvents()
    ids = [w.command_tree.topLevelItem(index).data(0, mw.ID_ROLE) for index in range(w.command_tree.topLevelItemCount())]
    assert [card.command_id for card in w.tile_shell.command_cards] == ids
    assert w.selected_command_id == "renew_ip"
    assert any(card.isChecked() and card.command_id == "renew_ip" for card in w.tile_shell.command_cards)


def test_production_acceptance_uses_the_visible_top_navigation(layout_window):
    from app.acceptance_navigation import prepare_main_command_view

    w, app = layout_window
    report = {"checks": []}
    rows = prepare_main_command_view(w, app, id_role=mw.ID_ROLE, exceptions=[], report=report)
    assert len(rows) == 102
    assert w.tile_shell.page == "commands"
    assert w.tile_shell.list_toggle.isChecked()
    assert w.command_tree.isVisible()
    assert w.command_order_mode == "columns"
    assert "real_top_all_commands_click_and_complete_id_set" in report["checks"]
    assert rows == sorted(rows, key=lambda row: mw._natural_sort_key(row[0]))
