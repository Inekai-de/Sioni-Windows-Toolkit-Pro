"""Actual analysis/advisor/Qt flow; synthetic output, never Windows repairs."""

from dataclasses import replace

import pytest
from app import main_window as mw
from app.command_catalog import find_command
from app.output_analysis import analyze_command_output
from app.execution_feedback import restart_state, result_text
from app.assistant_advisor import advise_next_step
from app.localization import Translator, SUPPORTED_LANGUAGES
from test_200_icons_and_performance import qt_application, window  # noqa: F401
from test_203_execution_feedback import install_runner

DISM_OK = "The restore operation completed successfully."
CLEAN = "Windows Resource Protection did not find any integrity violations."
RESTART = "Windows neu starten und danach denselben oder den nächsten empfohlenen Schritt erneut prüfen."


@pytest.mark.parametrize("code,output", [(3010, DISM_OK), (1641, DISM_OK), (0, DISM_OK + "\nA restart is required.")])
def test_required_restart_precedes_further_repair_in_every_result(code, output):
    spec = find_command("dism_restorehealth")
    analysis = analyze_command_output(spec, output, code, admin_state=True)
    assert analysis.level == "success"
    assert restart_state(spec, analysis, output, code) == "required"
    assert analysis.recommendation == RESTART
    assert "DISM success" in analysis.matched
    assert advise_next_step(spec, analysis).next_command_id == "plain_restart"


@pytest.mark.parametrize(
    "code,output,next_id",
    [
        (0, DISM_OK, "sfc_verifyonly"),
        (0, DISM_OK + "\nA restart is not required.", "sfc_verifyonly"),
        (-1, DISM_OK, None),
        (5, DISM_OK, None),
    ],
)
def test_no_restart_invented_and_failures_do_not_advance(code, output, next_id):
    analysis = analyze_command_output(find_command("dism_restorehealth"), output, code, admin_state=True)
    assert advise_next_step(find_command("dism_restorehealth"), analysis, admin_state=True).next_command_id == next_id


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_restart_recommendation_uses_existing_translations(lang):
    spec = find_command("dism_restorehealth")
    translator = Translator(lang)
    analysis = analyze_command_output(spec, DISM_OK, 3010, admin_state=True)
    from app.output_analysis import localize_analysis_text

    expected = localize_analysis_text(RESTART, translator)
    assert expected in result_text(spec, analysis, DISM_OK, 3010, translator, "DISM")
    assert advise_next_step(spec, analysis, translator).next_command_id == "plain_restart"
    if lang != "de":
        assert expected != RESTART


@pytest.mark.parametrize("cid", ["flush_dns", "renew_ip"])
def test_successful_simple_network_step_does_not_select_stronger_reset(cid):
    spec = find_command(cid)
    analysis = analyze_command_output(spec, "", 0, admin_state=True)
    assert analysis.level == "success"
    assert advise_next_step(spec, analysis).next_command_id is None


@pytest.mark.parametrize(
    "output,code,marker",
    [
        ("", 0, "IP renew"),
        ("Media disconnected.\nUnable to contact your DHCP server. Request has timed out.", 0, "DHCP"),
        ("Unable to contact your DHCP server.", 1, "DHCP"),
    ],
)
def test_combined_ip_renewal_reports_the_final_operation(output, code, marker):
    analysis = analyze_command_output(find_command("renew_ip"), output, code, admin_state=True)
    assert analysis.matched == (marker,)
    if marker == "DHCP":
        assert analysis.level == "warning"


def test_disconnected_adapter_warning_is_preserved():
    analysis = analyze_command_output(find_command("renew_ip"), "Media disconnected.", 0, admin_state=True)
    assert analysis.level == "warning" and analysis.matched == ("IP release warning",)


def test_standalone_ip_release_keeps_its_result():
    spec = replace(find_command("renew_ip"), commands=("ipconfig /release",))
    assert analyze_command_output(spec, "", 0, admin_state=True).matched == ("IP release",)


def dialog_for(w, flow):
    dialog = mw.RepairAssistantDialog(w)
    w.repair_assistant_dialog = dialog
    dialog.selected_flow = next(f for f in mw.ASSISTANT_FLOWS if f["id"] == flow)
    dialog._refresh_steps()
    return dialog


def finish(w, app, cid, output, code=0):
    w._start_capture_command(find_command(cid))
    w.runner.output.emit(output)
    w.runner.finished.emit(code)
    app.processEvents()


@pytest.mark.parametrize(
    "flow,cid,output,code,next_id",
    [
        ("windows_unstable", "dism_restorehealth", DISM_OK, 3010, "plain_restart"),
        ("windows_unstable", "dism_restorehealth", DISM_OK, 0, "sfc_verifyonly"),
        ("windows_unstable", "dism_scanhealth", "The component store cannot be repaired.", 0, None),
        ("windows_unstable", "sfc_scannow", CLEAN, 0, None),
        ("windows_unstable", "sfc_scannow", CLEAN, -1, None),
        ("network", "flush_dns", "", 0, None),
        ("network", "renew_ip", "", 0, None),
        ("disk", "chkdsk_scan", "Windows has scanned the file system and found no problems.", 0, None),
        ("first_diagnosis", "dism_checkhealth", "The component store is repairable.", 0, None),
    ],
)
def test_button_respects_finding_and_only_starts_the_named_suggestion(
    window, monkeypatch, flow, cid, output, code, next_id
):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, flow)
    finish(w, app, cid, output, code)
    assert dialog._first_recommended_command_id() == next_id
    assert dialog.btn_next.isEnabled() == (next_id is not None)
    requested = []
    monkeypatch.setattr(w, "handle_run", requested.append)
    dialog._run_next_recommended()
    assert requested == ([next_id] if next_id else [])
    if next_id is None:
        # Explicit selection is still available, including after a stopped suggestion.
        dialog._select_step_by_command_id(cid)
        assert dialog.btn_run.isEnabled()
        dialog._run_selected()
        assert requested == [cid]


def test_other_flow_result_does_not_erase_or_replace_the_network_advice(window, monkeypatch):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, "network")
    finish(w, app, "flush_dns", "")
    network_text = dialog.dynamic_advice.text()
    finish(w, app, "sfc_scannow", CLEAN)
    assert dialog.dynamic_advice.text() == network_text
    assert dialog._first_recommended_command_id() is None
    dialog.selected_flow = next(f for f in mw.ASSISTANT_FLOWS if f["id"] == "windows_unstable")
    dialog._refresh_steps()
    assert w.assistant_advice.title in dialog.dynamic_advice.text()
    assert dialog._first_recommended_command_id() is None


def test_new_flow_and_generic_information_keep_the_existing_order(window, monkeypatch):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, "network")
    assert dialog._first_recommended_command_id() == "ipconfig_all"
    finish(w, app, "ipconfig_all", "Adapter information")
    assert dialog._first_recommended_command_id() is None
    assert not dialog.btn_next.isEnabled()


def test_latest_result_in_flow_replaces_earlier_advice(window, monkeypatch):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, "windows_unstable")
    finish(w, app, "dism_restorehealth", DISM_OK)
    finish(w, app, "sfc_scannow", CLEAN)
    assert dialog._first_recommended_command_id() is None
    finish(w, app, "dism_restorehealth", DISM_OK, 3010)
    assert dialog._first_recommended_command_id() == "plain_restart"
    assert w.assistant_advice.title in dialog.dynamic_advice.text()


@pytest.mark.parametrize("code", [5, 87])
def test_unclassified_failure_keeps_its_warning_and_does_not_advance(window, monkeypatch, code):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, "network")
    finish(w, app, "ipconfig_all", "Unknown diagnostic output", code)
    assert w.assistant_advice.level == w.last_output_analysis.level
    assert w.assistant_advice.message == w.last_output_analysis.recommendation
    assert dialog._first_recommended_command_id() is None
    assert not dialog.btn_next.isEnabled()

