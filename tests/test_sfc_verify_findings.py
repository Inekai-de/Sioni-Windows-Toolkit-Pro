"""Regression for Gerd's SFC verify-only finding, without any Windows repair."""

import pytest
from test_200_icons_and_performance import qt_application as app_fixture
from test_200_icons_and_performance import window as window_fixture
from test_203_execution_feedback import install_runner
from test_216_result_recommendations import dialog_for, finish

from app.assistant_advisor import advise_next_step
from app.command_catalog import find_command
from app.localization import Translator
from app.output_analysis import analysis_to_text, analyze_command_output

qt_application = app_fixture
window = window_fixture

FOUND = [
    "Der Windows-Ressourcenschutz hat Integritätsverletzungen gefunden.",
    "Windows Resource Protection found integrity violations.",
    "La protection des ressources Windows a trouvé des violations d’intégrité.",
    "Protección de recursos de Windows encontró infracciones de integridad.",
    "Protezione risorse di Windows: sono state trovate violazioni di integrità.",
    "A Proteção de Recursos do Windows encontrou violações de integridade.",
]
CLEAN = [
    "Der Windows-Ressourcenschutz hat keine Integritätsverletzungen gefunden.",
    "Windows Resource Protection did not find any integrity violations.",
    "La protection des ressources Windows n’a trouvé aucune violation d’intégrité.",
    "Protección de recursos de Windows no encontró ninguna infracción de integridad.",
    "Protezione risorse di Windows: non ha trovato violazioni di integrità.",
    "A Proteção de Recursos do Windows não encontrou violações de integridade.",
]


@pytest.mark.parametrize("output", FOUND)
@pytest.mark.parametrize("language", ["de", "en", "fr", "es", "it", "pt"])
def test_verify_findings_are_warning_and_recommend_repair(output, language):
    spec = find_command("sfc_verifyonly")
    tr = Translator(language)
    result = analyze_command_output(spec, output, 0, admin_state=True)
    advice = advise_next_step(spec, result, tr, admin_state=True)
    assert result.level == "warning" and result.matched == ("SFC violations",)
    assert advice.next_command_id == "sfc_scannow" and not advice.follow_flow_order
    assert tr.text("sfc248.found_summary") in analysis_to_text(result, tr)
    assert advice.message == tr.text("sfc248.advice_message")


@pytest.mark.parametrize("output", CLEAN)
def test_negations_do_not_recommend_repair(output):
    spec = find_command("sfc_verifyonly")
    result = analyze_command_output(spec, output, 0)
    assert "SFC violations" not in result.matched
    assert advise_next_step(spec, result).next_command_id is None


@pytest.mark.parametrize("code", [-1, 5, 87])
@pytest.mark.parametrize("output", FOUND)
def test_failed_or_cancelled_check_never_offers_repair(output, code):
    spec = find_command("sfc_verifyonly")
    result = analyze_command_output(spec, output, code)
    assert result.level == "error"
    assert advise_next_step(spec, result).next_command_id is None


@pytest.mark.parametrize(
    "output",
    [
        FOUND[0] + "\nDetails finden Sie in der Datei CBS.log.",
        FOUND[1] + "\nDetails are included in the CBS.log.",
        FOUND[0].replace(" ", "\r\n"),
        "\x00".join(FOUND[0]),
    ],
)
def test_cbs_reference_line_wrapping_and_nulls_do_not_hide_the_finding(output):
    spec = find_command("sfc_verifyonly")
    result = analyze_command_output(spec, output, 0)
    assert result.matched == ("SFC violations",)
    assert advise_next_step(spec, result).next_command_id == "sfc_scannow"


@pytest.mark.parametrize("code", [3010, 1641])
def test_explicit_restart_takes_precedence(code):
    spec = find_command("sfc_verifyonly")
    result = analyze_command_output(spec, FOUND[0], code)
    assert advise_next_step(spec, result).next_command_id == "plain_restart"


@pytest.mark.parametrize("flow", ["first_diagnosis", "windows_unstable"])
def test_real_ui_uses_finding_and_only_starts_repair_after_user_action(window, monkeypatch, flow):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, flow)
    requested = []
    monkeypatch.setattr(w, "handle_run", requested.append)
    finish(w, app, "sfc_verifyonly", FOUND[0] + "\nDetails finden Sie in der Datei CBS.log.", 0)
    assert w.last_output_analysis.matched == ("SFC violations",)
    assert w.assistant_advice.next_command_id == "sfc_scannow"
    assert dialog._first_recommended_command_id() == "sfc_scannow"
    assert dialog.btn_next.isEnabled()
    assert "keine Reparatur durchgeführt" in w.run_feedback.text()
    assert not requested and w.runner is None
    dialog._run_next_recommended()
    assert requested == ["sfc_scannow"]


def test_successful_repair_replaces_verify_recommendation_in_initial_diagnosis(window, monkeypatch):
    w, app = window
    install_runner(monkeypatch)
    dialog = dialog_for(w, "first_diagnosis")
    finish(w, app, "sfc_verifyonly", FOUND[0], 0)
    assert dialog._first_recommended_command_id() == "sfc_scannow"
    finish(w, app, "sfc_scannow", CLEAN[1], 0)
    assert dialog._first_recommended_command_id() is None


def test_result_is_available_when_assistant_is_opened_after_the_check(window, monkeypatch):
    import sys

    w, app = window
    install_runner(monkeypatch)
    finish(w, app, "sfc_verifyonly", FOUND[0], 0)
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: errors.append(args))
    dialog = dialog_for(w, "first_diagnosis")
    assert not errors
    assert dialog._first_recommended_command_id() == "sfc_scannow"


def test_update_identity_uses_the_correct_release_channel(tmp_path):
    from app.app_info import APP_RELEASE_STAGE, APP_UPDATE_VERSION
    from app.app_update import configured_client

    config = configured_client(kind="installer", cache_dir=tmp_path)
    assert config.current_version == APP_UPDATE_VERSION
    assert config.channel == ("test" if APP_RELEASE_STAGE else "stable")
