from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from app import storage_profiles


def _environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    distribution = tmp_path / "program"
    distribution.mkdir()
    local = tmp_path / "local"
    monkeypatch.setattr(storage_profiles, "distribution_root", lambda: distribution)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR", raising=False)
    return distribution, local


def test_first_run_choice_is_required_only_without_existing_profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _distribution, local = _environment(monkeypatch, tmp_path)
    assert storage_profiles.first_run_storage_choice_needed() is True

    data_dir = local / "Sioni" / "Windows Toolkit Pro"
    data_dir.mkdir(parents=True)
    (data_dir / "app_settings.json").write_text("{}\n", encoding="utf-8")
    assert storage_profiles.first_run_storage_choice_needed() is False


def test_portable_marker_counts_as_existing_storage_choice(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    distribution, _local = _environment(monkeypatch, tmp_path)
    (distribution / "portable.flag").write_text("", encoding="utf-8")
    assert storage_profiles.first_run_storage_choice_needed() is False


def test_first_run_installed_initializes_clean_profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _distribution, local = _environment(monkeypatch, tmp_path)
    selection = storage_profiles.initialize_storage_for_first_run(mode=storage_profiles.STORAGE_MODE_INSTALLED)

    target = local / "Sioni" / "Windows Toolkit Pro"
    assert selection.mode == storage_profiles.STORAGE_MODE_INSTALLED
    assert selection.data_dir == target
    assert (target / "logs").is_dir()
    assert (target / "reparaturberichte").is_dir()
    assert json.loads((target / "app_settings.json").read_text(encoding="utf-8")) == {}
    assert storage_profiles.first_run_storage_choice_needed() is False


def test_first_run_portable_initializes_data_beside_exe(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    distribution, _local = _environment(monkeypatch, tmp_path)
    selection = storage_profiles.initialize_storage_for_first_run(mode=storage_profiles.STORAGE_MODE_PORTABLE)

    assert selection.data_dir == distribution / "Data"
    assert (distribution / "portable.flag").is_file()
    assert (distribution / "Data" / "app_settings.json").is_file()
    assert storage_profiles.first_run_storage_choice_needed() is False


def test_first_run_custom_initializes_route_and_target(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _distribution, _local = _environment(monkeypatch, tmp_path)
    custom = tmp_path / "custom"
    selection = storage_profiles.initialize_storage_for_first_run(
        mode=storage_profiles.STORAGE_MODE_CUSTOM,
        custom_path=custom,
    )

    assert selection.data_dir == custom
    assert (custom / "app_settings.json").is_file()
    assert storage_profiles.configured_custom_data_dir() == custom.resolve()
    assert storage_profiles.first_run_storage_choice_needed() is False


def test_first_run_dialog_contract_preselects_installed_and_runs_before_main_window() -> None:
    source = Path("app/main_window.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    assert "FirstRunStorageDialog" in classes
    dialog_source = ast.get_source_segment(source, classes["FirstRunStorageDialog"]) or ""
    assert "self.installed_radio.setChecked(True)" in dialog_source
    assert "initialize_storage_for_first_run" in dialog_source
    assert "first_run.storage.installed_info" in dialog_source
    assert "first_run.storage.portable_info" in dialog_source
    assert "first_run.storage.custom_info" in dialog_source

    main_fn = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    main_source = ast.get_source_segment(source, main_fn) or ""
    assert "first_run_storage_choice_needed" in main_source
    assert "FirstRunStorageDialog" in main_source
    assert main_source.index("FirstRunStorageDialog") < main_source.index("MainWindow()")
    assert "_restart_current_application" in main_source


def test_first_run_storage_translations_are_complete_across_supported_locales() -> None:
    locale_dir = Path("app/locales")
    languages = ("de", "en", "fr", "es", "it", "pt")
    required = {
        "first_run.storage.heading",
        "first_run.storage.intro",
        "first_run.storage.installed",
        "first_run.storage.installed_info",
        "first_run.storage.portable",
        "first_run.storage.portable_info",
        "first_run.storage.custom",
        "first_run.storage.custom_info",
        "first_run.storage.recommendation",
        "first_run.storage.target",
        "settings.storage_installed",
        "settings.storage_portable",
        "settings.storage_custom",
        "settings.storage_migration_hint",
        "settings.storage_migrate",
        "settings.storage_fresh",
    }
    for language in languages:
        catalog = json.loads((locale_dir / f"{language}.json").read_text(encoding="utf-8"))
        assert required <= set(catalog), language
        assert all(str(catalog[key]).strip() for key in required), language


def test_help_manual_explains_first_run_storage_in_all_supported_locales() -> None:
    headings = {
        "de": ("Speicherort beim ersten Start", "Windows-Update-Spezialseite"),
        "en": ("Storage location on first start", "Windows Update special page"),
        "fr": ("Emplacement des données au premier démarrage", "Page spéciale Windows Update"),
        "es": ("Ubicación de datos en el primer inicio", "Página especial de Windows Update"),
        "it": ("Percorso dati al primo avvio", "Pagina speciale Windows Update"),
        "pt": ("Local dos dados no primeiro arranque", "Página especial do Windows Update"),
    }
    for language, (storage_heading, update_heading) in headings.items():
        catalog = json.loads((Path("app/locales") / f"{language}.json").read_text(encoding="utf-8"))
        manual = str(catalog["help.manual_intro_html"])
        assert storage_heading in manual
        assert update_heading in manual
        assert "&lt;EXE&gt;\\Data" in manual
