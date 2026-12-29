from __future__ import annotations

import json
import sqlite3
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


def _create_history(path: Path, old_root: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE command_history (
                id INTEGER PRIMARY KEY,
                log_path TEXT NOT NULL DEFAULT '',
                report_txt_path TEXT NOT NULL DEFAULT '',
                report_html_path TEXT NOT NULL DEFAULT ''
            )
            """
        )
        con.execute(
            "INSERT INTO command_history VALUES (1, ?, ?, ?)",
            (
                str(old_root / "logs" / "a.log"),
                str(old_root / "reparaturberichte" / "a.txt"),
                str(old_root / "reparaturberichte" / "a.html"),
            ),
        )
        con.commit()


def test_custom_route_is_resolved_on_next_start(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _distribution, local = _environment(monkeypatch, tmp_path)
    custom = tmp_path / "custom-data"
    custom.mkdir()
    route = local / "Sioni" / "Windows Toolkit Pro" / storage_profiles.ROUTING_CONFIG_NAME
    route.parent.mkdir(parents=True)
    route.write_text(
        json.dumps({"schema": 1, "mode": "custom", "custom_path": str(custom)}),
        encoding="utf-8",
    )

    selection = storage_profiles.resolve_storage_selection()
    assert selection.mode == storage_profiles.STORAGE_MODE_CUSTOM
    assert selection.data_dir == custom
    assert selection.custom_path == custom


def test_migration_copies_verifies_and_rewrites_history_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _distribution, _local = _environment(monkeypatch, tmp_path)
    source = tmp_path / "source"
    target = tmp_path / "target"
    (source / "logs").mkdir(parents=True)
    (source / "reparaturberichte").mkdir()
    (source / "logs" / "a.log").write_text("log", encoding="utf-8")
    (source / "reparaturberichte" / "a.txt").write_text("report", encoding="utf-8")
    (source / "app_settings.json").write_text('{"language":"de"}\n', encoding="utf-8")
    _create_history(source / "history.sqlite", source)

    result = storage_profiles.switch_storage(
        current_data_dir=source,
        mode=storage_profiles.STORAGE_MODE_CUSTOM,
        custom_path=target,
        migrate_existing=True,
    )

    assert result.changed is True
    assert source.exists()  # safety copy: source is never deleted by migration
    assert (target / "logs" / "a.log").read_text(encoding="utf-8") == "log"
    assert json.loads((target / "app_settings.json").read_text(encoding="utf-8"))["language"] == "de"
    with sqlite3.connect(target / "history.sqlite") as con:
        row = con.execute(
            "SELECT log_path, report_txt_path, report_html_path FROM command_history WHERE id=1"
        ).fetchone()
    assert row is not None
    assert all(str(value).startswith(str(target)) for value in row)
    assert storage_profiles.configured_custom_data_dir() == target.resolve()


def test_fresh_target_creates_clean_required_structure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    distribution, _local = _environment(monkeypatch, tmp_path)
    source = tmp_path / "source"
    (source / "logs").mkdir(parents=True)
    (source / "logs" / "old.log").write_text("old", encoding="utf-8")
    (source / "app_settings.json").write_text('{"theme":"dark"}\n', encoding="utf-8")

    result = storage_profiles.switch_storage(
        current_data_dir=source,
        mode=storage_profiles.STORAGE_MODE_PORTABLE,
        migrate_existing=False,
    )

    target = distribution / "Data"
    assert result.target == target
    assert (distribution / "portable.flag").is_file()
    assert (target / "logs").is_dir()
    assert (target / "reparaturberichte").is_dir()
    assert json.loads((target / "app_settings.json").read_text(encoding="utf-8")) == {}
    assert not (target / "logs" / "old.log").exists()
    assert (source / "logs" / "old.log").exists()


def test_nonempty_foreign_target_is_rejected_without_touching_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _environment(monkeypatch, tmp_path)
    source = tmp_path / "source"
    source.mkdir()
    target = tmp_path / "target"
    target.mkdir()
    foreign = target / "private.txt"
    foreign.write_text("keep", encoding="utf-8")

    with pytest.raises(ValueError, match="fremde Dateien"):
        storage_profiles.switch_storage(
            current_data_dir=source,
            mode=storage_profiles.STORAGE_MODE_CUSTOM,
            custom_path=target,
            migrate_existing=False,
        )

    assert foreign.read_text(encoding="utf-8") == "keep"


def test_existing_sioni_target_is_backed_up_before_replacement(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _environment(monkeypatch, tmp_path)
    source = tmp_path / "source"
    source.mkdir()
    (source / "app_settings.json").write_text('{"new":true}', encoding="utf-8")
    target = tmp_path / "target"
    target.mkdir()
    (target / "app_settings.json").write_text('{"old":true}', encoding="utf-8")

    result = storage_profiles.switch_storage(
        current_data_dir=source,
        mode=storage_profiles.STORAGE_MODE_CUSTOM,
        custom_path=target,
        migrate_existing=True,
    )

    assert result.backup_path is not None
    assert json.loads((result.backup_path / "app_settings.json").read_text(encoding="utf-8")) == {"old": True}
    assert json.loads((target / "app_settings.json").read_text(encoding="utf-8")) == {"new": True}
