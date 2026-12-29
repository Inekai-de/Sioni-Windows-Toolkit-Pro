from __future__ import annotations

from .recovery_log import note as _note_fallback
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .app_info import APP_VERSION, DATA_DIR
from .atomic_io import atomic_write_json, atomic_write_text
from .report_paths import allocate_report_path, sanitize_filename_component
from .localization import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, normalize_language
from .windows_process_isolation import hidden_subprocess_kwargs

PLUGIN_SCHEMA_VERSION = "swt.plugin.v1"
PLUGIN_DIR = DATA_DIR / "plugins"
PLUGIN_STATE_FILE = DATA_DIR / "plugins_state.json"
PLUGIN_RUN_DIR = DATA_DIR / "plugin_runs"
PLUGIN_IMPORT_STAGING_DIR = DATA_DIR / "plugin_import_staging"
PLUGIN_TEMPLATE_DIR_NAME = "plugin_templates"
PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,63}$")
PLUGIN_ACTION_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,63}$")
MAX_MANIFEST_BYTES = 256 * 1024
MAX_LOCALE_BYTES = 256 * 1024
MAX_PLUGIN_FILES_SOFT = 200
MAX_TEXT_LEN = 5000
MAX_PLUGIN_ZIP_BYTES = 20 * 1024 * 1024
MAX_PLUGIN_SCRIPT_BYTES = 512 * 1024
MAX_PLUGIN_OUTPUT_CHARS = 120_000
DEFAULT_PLUGIN_TIMEOUT_SECONDS = 30

# Minimal, defensive permission vocabulary. Unknown permissions make the plugin invalid.
ALLOWED_PERMISSIONS: dict[str, str] = {
    "read_system_info": "plugin.permission.read_system_info",
    "read_logs": "plugin.permission.read_logs",
    "write_reports": "plugin.permission.write_reports",
    "open_windows_tool": "plugin.permission.open_windows_tool",
    "run_readonly_commands": "plugin.permission.run_readonly_commands",
    "run_admin_commands": "plugin.permission.run_admin_commands",
    "modify_system": "plugin.permission.modify_system",
    "network_access": "plugin.permission.network_access",
    "execute_plugin_code": "plugin.permission.execute_plugin_code",
}

HIGH_RISK_PERMISSIONS = {"run_admin_commands", "modify_system", "network_access", "execute_plugin_code"}
PLUGIN_TYPES = {"diagnostic", "report", "shortcut", "command_catalog", "metadata", "preview"}
RISK_LEVELS = {"low", "medium", "high", "critical"}
ACTION_TYPES = {"python_script"}
BLOCKED_IMPORT_EXTENSIONS = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr", ".dll", ".com", ".jar"}
ALLOWED_IMPORT_EXTENSIONS = {".json", ".py", ".txt", ".md", ".svg", ".png", ".ico"}
SUSPICIOUS_NETWORK_TOKENS = ("socket", "urllib", "requests", "http://", "https://", "ftplib", "smtplib")
SUSPICIOUS_SYSTEM_TOKENS = ("subprocess", "os.system", "powershell", "cmd.exe", "reg add", "winreg", "ctypes", "shutil.rmtree")


def _safe_json(path: Path, max_bytes: int) -> tuple[dict[str, Any] | None, str | None]:
    try:
        if not path.exists():
            return None, "missing"
        if path.stat().st_size > max_bytes:
            return None, "too_large"
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None, "not_object"
        return data, None
    except Exception as exc:
        return None, f"json_error:{exc}"


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _as_localized(value: Any, language: str, default: str = "") -> str:
    language = normalize_language(language)
    if isinstance(value, dict):
        for key in (language, DEFAULT_LANGUAGE, "en"):
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                return text.strip()[:MAX_TEXT_LEN]
        for text in value.values():
            if isinstance(text, str) and text.strip():
                return text.strip()[:MAX_TEXT_LEN]
    if isinstance(value, str) and value.strip():
        return value.strip()[:MAX_TEXT_LEN]
    return default


def _load_plugin_state() -> dict[str, Any]:
    """Load plugin state with backward compatibility.

    Ältere interne Vorschauen speicherten ``{plugin_id: true/false}``.  Seit der internen Testlinie
    the state is structured so execution approvals can be stored per
    plugin/action without mixing that with the activation status.
    """
    data, _err = _safe_json(PLUGIN_STATE_FILE, 256 * 1024)
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    for key, value in data.items():
        if not isinstance(key, str):
            continue
        if isinstance(value, bool):
            out[key] = {"enabled": bool(value), "approved_actions": {}}
        elif isinstance(value, dict):
            enabled = bool(value.get("enabled", False))
            raw_approved = value.get("approved_actions", {})
            approved: dict[str, bool] = {}
            if isinstance(raw_approved, dict):
                for action_id, approved_value in raw_approved.items():
                    if isinstance(action_id, str):
                        approved[action_id] = bool(approved_value)
            out[key] = {"enabled": enabled, "approved_actions": approved}
    return out


def save_plugin_state(state: dict[str, Any]) -> None:
    try:
        PLUGIN_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(PLUGIN_STATE_FILE, state, sort_keys=True)
    except Exception:
        _note_fallback()


def _is_relative_safe_path(value: str) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    p = Path(value)
    if p.is_absolute():
        return False
    parts = p.parts
    return ".." not in parts and not any(part.strip() == "" for part in parts)


def _safe_child_path(base: Path, relative: str) -> Path | None:
    if not _is_relative_safe_path(relative):
        return None
    try:
        target = (base / relative).resolve()
        root = base.resolve()
        if root == target or root in target.parents:
            return target
    except Exception:
        return None
    return None


def _find_python_runner() -> list[str] | None:
    # In a source checkout, sys.executable is a real Python interpreter. In a
    # frozen EXE it is the app itself, so prefer py/python from PATH there.
    if not getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        if exe.exists():
            return [str(exe)]
    py_launcher = shutil.which("py")
    if py_launcher:
        return [py_launcher, "-3"]
    for name in ("python", "python3"):
        exe = shutil.which(name)
        if exe:
            return [exe]
    return None


@dataclass(frozen=True)
class PluginIssue:
    severity: str
    message_key: str
    detail: str = ""


@dataclass
class PluginAction:
    action_id: str
    title: str
    description: str
    action_type: str
    script: str
    timeout_seconds: int = DEFAULT_PLUGIN_TIMEOUT_SECONDS


@dataclass
class PluginRunResult:
    ok: bool
    plugin_id: str
    action_id: str
    exit_code: int | None
    output: str
    error: str
    report_path: Path | None
    duration_seconds: float


@dataclass
class PluginImportResult:
    ok: bool
    message: str
    imported_path: Path | None = None
    plugin_id: str = ""


@dataclass
class PluginManifest:
    plugin_id: str
    path: Path
    manifest_path: Path
    name: str
    description: str
    version: str
    author: str
    plugin_type: str
    risk: str
    permissions: list[str]
    languages: list[str]
    min_app_version: str
    manifest_sha256: str
    enabled: bool = False
    valid: bool = False
    execution_approved: bool = False
    executable_actions_blocked: bool = True
    actions: list[PluginAction] = field(default_factory=list)
    issues: list[PluginIssue] = field(default_factory=list)

    @property
    def severity(self) -> str:
        if any(i.severity == "error" for i in self.issues) or not self.valid:
            return "error"
        if any(i.severity == "warning" for i in self.issues):
            return "warning"
        return "ok"

    @property
    def permissions_text(self) -> str:
        return ", ".join(self.permissions) if self.permissions else "—"

    @property
    def can_execute(self) -> bool:
        return self.valid and self.enabled and bool(self.actions) and not self.executable_actions_blocked


class PluginManager:
    """Defensive plugin registry.

    Das interne Plugin-Testsystem bleibt bewusst restriktiv: plugin code is
    never imported into the app process. Executable plugin actions are optional,
    require an explicit manifest action, an explicit permission and a user
    confirmation, and are started as an external Python process without shell.
    """

    def __init__(self, language: str = DEFAULT_LANGUAGE):
        self.language = normalize_language(language)
        self.plugin_dir = PLUGIN_DIR
        self.state = _load_plugin_state()

    def ensure_plugin_dir(self) -> Path:
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        readme = self.plugin_dir / "README_PLUGINS.txt"
        if not readme.exists():
            atomic_write_text(
                readme,
                "Sioni Windows Toolkit Pro - Plugin-Ordner\n\n"
                "Dieses Verzeichnis ist für lokale Plugins vorgesehen.\n"
                "Plugins werden nur nach Manifestprüfung angezeigt. Ausführbarer Code wird nur nach ausdrücklicher Nutzerfreigabe als externer Prozess gestartet.\n",
            )
        return self.plugin_dir

    def _entry(self, plugin_id: str) -> dict[str, Any]:
        entry = self.state.get(plugin_id)
        if isinstance(entry, bool):
            entry = {"enabled": bool(entry), "approved_actions": {}}
        if not isinstance(entry, dict):
            entry = {"enabled": False, "approved_actions": {}}
        approved = entry.get("approved_actions")
        if not isinstance(approved, dict):
            entry["approved_actions"] = {}
        self.state[plugin_id] = entry
        return entry

    def set_enabled(self, plugin_id: str, enabled: bool) -> None:
        if PLUGIN_ID_RE.match(plugin_id or ""):
            entry = self._entry(plugin_id)
            entry["enabled"] = bool(enabled)
            save_plugin_state(self.state)

    def is_action_approved(self, plugin_id: str, action_id: str) -> bool:
        if not PLUGIN_ID_RE.match(plugin_id or "") or not PLUGIN_ACTION_ID_RE.match(action_id or ""):
            return False
        entry = self._entry(plugin_id)
        approved = entry.get("approved_actions", {})
        return bool(isinstance(approved, dict) and approved.get(action_id, False))

    def set_action_approved(self, plugin_id: str, action_id: str, approved: bool) -> None:
        if not PLUGIN_ID_RE.match(plugin_id or "") or not PLUGIN_ACTION_ID_RE.match(action_id or ""):
            return
        entry = self._entry(plugin_id)
        approved_actions = entry.setdefault("approved_actions", {})
        if not isinstance(approved_actions, dict):
            approved_actions = {}
            entry["approved_actions"] = approved_actions
        if approved:
            approved_actions[action_id] = True
        else:
            approved_actions.pop(action_id, None)
        save_plugin_state(self.state)

    def clear_execution_approval(self, plugin_id: str) -> None:
        if not PLUGIN_ID_RE.match(plugin_id or ""):
            return
        entry = self._entry(plugin_id)
        entry["approved_actions"] = {}
        save_plugin_state(self.state)

    def scan(self) -> list[PluginManifest]:
        base = self.ensure_plugin_dir()
        plugins: list[PluginManifest] = []
        seen: set[str] = set()
        for child in sorted(base.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.is_symlink():
                continue
            manifest_path = child / "plugin.json"
            plugin = self._read_manifest(child, manifest_path)
            if plugin.plugin_id in seen:
                plugin.valid = False
                plugin.issues.append(PluginIssue("error", "plugin.issue.duplicate_id", plugin.plugin_id))
            seen.add(plugin.plugin_id)
            plugins.append(plugin)
        return plugins

    def _read_manifest(self, folder: Path, manifest_path: Path) -> PluginManifest:
        data, err = _safe_json(manifest_path, MAX_MANIFEST_BYTES)
        fallback_id = folder.name.lower().replace(" ", "-")[:64] or "invalid"
        if data is None:
            return PluginManifest(
                plugin_id=fallback_id,
                path=folder,
                manifest_path=manifest_path,
                name=folder.name,
                description="",
                version="—",
                author="—",
                plugin_type="preview",
                risk="critical",
                permissions=[],
                languages=[],
                min_app_version="",
                manifest_sha256="",
                enabled=False,
                valid=False,
                issues=[PluginIssue("error", "plugin.issue.manifest_read_failed", err or "unknown")],
            )

        plugin_id = str(data.get("id") or fallback_id).strip()
        name = _as_localized(data.get("name"), self.language, plugin_id)
        description = _as_localized(data.get("description"), self.language, "")
        version = str(data.get("version") or "0.0.0").strip()[:80]
        author = str(data.get("author") or "—").strip()[:160]
        schema = str(data.get("schema_version") or "").strip()
        plugin_type = str(data.get("type") or "preview").strip().lower()
        risk = str(data.get("risk") or "medium").strip().lower()
        min_app_version = str(data.get("min_app_version") or "").strip()[:80]
        permissions_raw = data.get("permissions") or []
        permissions = [str(p).strip() for p in permissions_raw if str(p).strip()] if isinstance(permissions_raw, list) else []
        languages = self._detect_languages(folder, data)
        issues: list[PluginIssue] = []

        if schema != PLUGIN_SCHEMA_VERSION:
            issues.append(PluginIssue("error", "plugin.issue.schema_invalid", schema or "—"))
        if not PLUGIN_ID_RE.match(plugin_id):
            issues.append(PluginIssue("error", "plugin.issue.id_invalid", plugin_id))
        if plugin_type not in PLUGIN_TYPES:
            issues.append(PluginIssue("error", "plugin.issue.type_invalid", plugin_type))
        if risk not in RISK_LEVELS:
            issues.append(PluginIssue("error", "plugin.issue.risk_invalid", risk))
        unknown_permissions = [p for p in permissions if p not in ALLOWED_PERMISSIONS]
        if unknown_permissions:
            issues.append(PluginIssue("error", "plugin.issue.permission_unknown", ", ".join(unknown_permissions)))
        if any(p in HIGH_RISK_PERMISSIONS for p in permissions) and risk not in {"high", "critical"}:
            issues.append(PluginIssue("warning", "plugin.issue.risk_too_low", ", ".join(sorted(set(permissions) & HIGH_RISK_PERMISSIONS))))

        actions = self._read_actions(folder, data, permissions, issues)
        executable_blocked = False
        if actions and "execute_plugin_code" not in permissions:
            executable_blocked = True
        if actions and risk not in {"high", "critical"}:
            # Executable plugin code is never low/medium risk in SWT. Keep this
            # a warning rather than an error so users can inspect the plugin, but
            # execution still requires explicit confirmation in the UI.
            issues.append(PluginIssue("warning", "plugin.issue.code_risk_should_be_high", risk))

        try:
            file_count = sum(1 for p in folder.rglob("*") if p.is_file())
            if file_count > MAX_PLUGIN_FILES_SOFT:
                issues.append(PluginIssue("warning", "plugin.issue.many_files", str(file_count)))
        except Exception:
            _note_fallback()

        valid = not any(i.severity == "error" for i in issues)
        state_entry = self._entry(plugin_id)
        enabled = bool(state_entry.get("enabled", False)) and valid
        approved_actions = state_entry.get("approved_actions", {})
        execution_approved = bool(actions and isinstance(approved_actions, dict) and approved_actions.get(actions[0].action_id, False))
        return PluginManifest(
            plugin_id=plugin_id,
            path=folder,
            manifest_path=manifest_path,
            name=name,
            description=description,
            version=version,
            author=author,
            plugin_type=plugin_type,
            risk=risk,
            permissions=permissions,
            languages=languages,
            min_app_version=min_app_version,
            manifest_sha256=_hash_file(manifest_path) if manifest_path.exists() else "",
            enabled=enabled,
            valid=valid,
            execution_approved=execution_approved,
            executable_actions_blocked=executable_blocked,
            actions=actions,
            issues=issues,
        )

    def _read_actions(self, folder: Path, data: dict[str, Any], permissions: list[str], issues: list[PluginIssue]) -> list[PluginAction]:
        raw = data.get("actions") or []
        if not isinstance(raw, list):
            issues.append(PluginIssue("error", "plugin.issue.actions_invalid", "actions"))
            return []
        actions: list[PluginAction] = []
        for idx, item in enumerate(raw[:10]):
            if not isinstance(item, dict):
                issues.append(PluginIssue("error", "plugin.issue.action_invalid", str(idx)))
                continue
            action_id = str(item.get("id") or f"action{idx+1}").strip()
            action_type = str(item.get("type") or "").strip().lower()
            title = _as_localized(item.get("title"), self.language, action_id)
            description = _as_localized(item.get("description"), self.language, "")
            script = str(item.get("script") or "").strip()
            timeout = item.get("timeout_seconds", DEFAULT_PLUGIN_TIMEOUT_SECONDS)
            try:
                timeout_int = max(5, min(120, int(timeout)))
            except Exception:
                timeout_int = DEFAULT_PLUGIN_TIMEOUT_SECONDS
            if not PLUGIN_ACTION_ID_RE.match(action_id):
                issues.append(PluginIssue("error", "plugin.issue.action_id_invalid", action_id))
                continue
            if action_type not in ACTION_TYPES:
                issues.append(PluginIssue("error", "plugin.issue.action_type_invalid", action_type or "—"))
                continue
            if action_type == "python_script":
                if "execute_plugin_code" not in permissions:
                    issues.append(PluginIssue("error", "plugin.issue.action_permission_missing", "execute_plugin_code"))
                    continue
                script_path = _safe_child_path(folder, script)
                if script_path is None or script_path.suffix.lower() != ".py":
                    issues.append(PluginIssue("error", "plugin.issue.script_path_invalid", script or "—"))
                    continue
                if not script_path.exists() or not script_path.is_file():
                    issues.append(PluginIssue("error", "plugin.issue.script_missing", script))
                    continue
                if script_path.stat().st_size > MAX_PLUGIN_SCRIPT_BYTES:
                    issues.append(PluginIssue("error", "plugin.issue.script_too_large", script))
                    continue
                self._static_scan_script(script_path, permissions, issues)
                actions.append(PluginAction(action_id, title, description, action_type, script, timeout_int))
        return actions

    def _static_scan_script(self, script_path: Path, permissions: list[str], issues: list[PluginIssue]) -> None:
        try:
            text = script_path.read_text(encoding="utf-8", errors="ignore")[:MAX_PLUGIN_SCRIPT_BYTES]
        except Exception as exc:
            issues.append(PluginIssue("error", "plugin.issue.script_read_failed", f"{script_path.name}: {exc}"))
            return
        low = text.lower()
        network_hits = sorted({tok for tok in SUSPICIOUS_NETWORK_TOKENS if tok.lower() in low})
        system_hits = sorted({tok for tok in SUSPICIOUS_SYSTEM_TOKENS if tok.lower() in low})
        if network_hits and "network_access" not in permissions:
            issues.append(PluginIssue("error", "plugin.issue.network_permission_missing", ", ".join(network_hits[:5])))
        if system_hits and not ({"run_readonly_commands", "run_admin_commands", "modify_system"} & set(permissions)):
            issues.append(PluginIssue("warning", "plugin.issue.system_tokens_detected", ", ".join(system_hits[:5])))

    def _detect_languages(self, folder: Path, data: dict[str, Any]) -> list[str]:
        found: set[str] = set()
        declared = data.get("languages")
        if isinstance(declared, list):
            for code in declared:
                norm = normalize_language(code)
                if norm in SUPPORTED_LANGUAGES:
                    found.add(norm)
        locale_dir = folder / "locales"
        if locale_dir.exists() and locale_dir.is_dir() and not locale_dir.is_symlink():
            for path in locale_dir.glob("*.json"):
                norm = normalize_language(path.stem)
                if norm in SUPPORTED_LANGUAGES and path.stat().st_size <= MAX_LOCALE_BYTES:
                    found.add(norm)
        return sorted(found, key=lambda c: list(SUPPORTED_LANGUAGES.keys()).index(c) if c in SUPPORTED_LANGUAGES else 99)

    def create_template_plugin(self) -> Path:
        target = self.ensure_plugin_dir() / "example-safe-python-diagnostic"
        target.mkdir(parents=True, exist_ok=True)
        (target / "locales").mkdir(exist_ok=True)
        manifest = {
            "schema_version": PLUGIN_SCHEMA_VERSION,
            "id": "example.safe-python-diagnostic",
            "name": {
                "de": "Beispiel: sicheres Python-Diagnoseplugin",
                "en": "Example: safe Python diagnostic plugin",
                "fr": "Exemple : plugin de diagnostic Python sûr",
                "es": "Ejemplo: plugin de diagnóstico Python seguro",
                "it": "Esempio: plugin diagnostico Python sicuro",
                "pt": "Exemplo: plugin de diagnóstico Python seguro",
            },
            "description": {
                "de": "Führt ein kleines lokales Python-Skript als externen Prozess aus und schreibt nur Textausgabe.",
                "en": "Runs a small local Python script as an external process and only writes text output.",
                "fr": "Exécute un petit script Python local comme processus externe et écrit uniquement une sortie texte.",
                "es": "Ejecuta un pequeño script local de Python como proceso externo y solo escribe salida de texto.",
                "it": "Esegue un piccolo script Python locale come processo esterno e scrive solo output di testo.",
                "pt": "Executa um pequeno script Python local como processo externo e escreve apenas saída de texto.",
            },
            "version": "0.2.0",
            "author": "SWT Plugin Template",
            "type": "diagnostic",
            "risk": "high",
            "min_app_version": APP_VERSION,
            "permissions": ["execute_plugin_code", "read_system_info", "write_reports"],
            "languages": ["de", "en", "fr", "es", "it", "pt"],
            "actions": [
                {
                    "id": "run",
                    "type": "python_script",
                    "title": {
                        "de": "Testdiagnose ausführen",
                        "en": "Run test diagnostic",
                        "fr": "Exécuter le diagnostic de test",
                        "es": "Ejecutar diagnóstico de prueba",
                        "it": "Esegui diagnostica di test",
                        "pt": "Executar diagnóstico de teste",
                    },
                    "description": {
                        "de": "Gibt eine kurze System-/Plugin-Testmeldung aus.",
                        "en": "Prints a short system/plugin test message.",
                        "fr": "Affiche un court message de test système/plugin.",
                        "es": "Muestra un breve mensaje de prueba de sistema/plugin.",
                        "it": "Mostra un breve messaggio di test sistema/plugin.",
                        "pt": "Mostra uma breve mensagem de teste de sistema/plugin.",
                    },
                    "script": "plugin_main.py",
                    "timeout_seconds": 15,
                }
            ],
        }
        atomic_write_json(target / "plugin.json", manifest)
        script = (
            "from __future__ import annotations\n"
            "import json, os, platform, sys\n"
            "result = {\n"
            "    'status': 'ok',\n"
            "    'message': 'SWT plugin test executed safely as external Python process.',\n"
            "    'python': sys.version.split()[0],\n"
            "    'platform': platform.platform(),\n"
            "    'cwd': os.getcwd(),\n"
            "}\n"
            "print(json.dumps(result, ensure_ascii=False, indent=2))\n"
        )
        atomic_write_text(target / "plugin_main.py", script)
        readme = (
            "SWT Plugin Template\n\n"
            "Dieses Beispiel enthält ausführbaren Python-Code. SWT importiert ihn nicht in den App-Prozess, sondern startet ihn nur nach Freigabe als externen Prozess.\n"
        )
        atomic_write_text(target / "README.txt", readme)
        for code in SUPPORTED_LANGUAGES:
            locale = {
                "plugin.title": manifest["name"][code],
                "plugin.description": manifest["description"][code],
            }
            atomic_write_json(target / "locales" / f"{code}.json", locale)
        return target

    def import_plugin_zip(self, zip_path: Path) -> PluginImportResult:
        self.ensure_plugin_dir()
        zip_path = Path(zip_path)
        if not zip_path.exists() or not zip_path.is_file():
            return PluginImportResult(False, "plugin.import.error_missing")
        if zip_path.stat().st_size > MAX_PLUGIN_ZIP_BYTES:
            return PluginImportResult(False, "plugin.import.error_too_large")
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                infos = zf.infolist()
                if not infos:
                    return PluginImportResult(False, "plugin.import.error_empty")
                if len(infos) > MAX_PLUGIN_FILES_SOFT:
                    return PluginImportResult(False, "plugin.import.error_many_files")
                top_levels: set[str] = set()
                total_size = 0
                for info in infos:
                    name = info.filename.replace("\\", "/")
                    if name.startswith("/") or name.startswith("../") or "/../" in name:
                        return PluginImportResult(False, "plugin.import.error_unsafe_path")
                    parts = [p for p in name.split("/") if p]
                    if not parts:
                        continue
                    top_levels.add(parts[0])
                    if not info.is_dir():
                        suffix = Path(parts[-1]).suffix.lower()
                        if suffix in BLOCKED_IMPORT_EXTENSIONS or (suffix and suffix not in ALLOWED_IMPORT_EXTENSIONS):
                            return PluginImportResult(False, "plugin.import.error_blocked_file")
                        total_size += int(info.file_size or 0)
                if len(top_levels) != 1:
                    return PluginImportResult(False, "plugin.import.error_top_level")
                if total_size > MAX_PLUGIN_ZIP_BYTES * 2:
                    return PluginImportResult(False, "plugin.import.error_too_large")
                top = next(iter(top_levels))
                if f"{top}/plugin.json" not in {i.filename.replace('\\\\', '/') for i in infos} and f"{top}\\plugin.json" not in {i.filename for i in infos}:
                    return PluginImportResult(False, "plugin.import.error_no_manifest")
                with tempfile.TemporaryDirectory(prefix="swt_plugin_import_") as tmp:
                    tmp_path = Path(tmp)
                    zf.extractall(tmp_path)
                    src = tmp_path / top
                    plugin = self._read_manifest(src, src / "plugin.json")
                    if not plugin.valid:
                        return PluginImportResult(False, "plugin.import.error_manifest_invalid", plugin_id=plugin.plugin_id)
                    target = self.plugin_dir / src.name
                    if target.exists():
                        return PluginImportResult(False, "plugin.import.error_exists", plugin_id=plugin.plugin_id)
                    shutil.copytree(src, target)
                    return PluginImportResult(True, "plugin.import.ok", imported_path=target, plugin_id=plugin.plugin_id)
        except zipfile.BadZipFile:
            return PluginImportResult(False, "plugin.import.error_bad_zip")
        except Exception:
            return PluginImportResult(False, "plugin.import.error_failed")

    def run_default_action(self, plugin: PluginManifest) -> PluginRunResult:
        if not plugin.valid:
            return PluginRunResult(False, plugin.plugin_id, "", None, "", "invalid_plugin", None, 0.0)
        if not plugin.enabled:
            return PluginRunResult(False, plugin.plugin_id, "", None, "", "plugin_not_enabled", None, 0.0)
        if not plugin.actions:
            return PluginRunResult(False, plugin.plugin_id, "", None, "", "no_action", None, 0.0)
        if plugin.executable_actions_blocked:
            return PluginRunResult(False, plugin.plugin_id, "", None, "", "execution_blocked", None, 0.0)
        action = plugin.actions[0]
        runner = _find_python_runner()
        if not runner:
            return PluginRunResult(False, plugin.plugin_id, action.action_id, None, "", "python_not_found", None, 0.0)
        script = _safe_child_path(plugin.path, action.script)
        if script is None or not script.exists() or script.suffix.lower() != ".py":
            return PluginRunResult(False, plugin.plugin_id, action.action_id, None, "", "script_missing", None, 0.0)
        cmd = [*runner, str(script)]
        env = os.environ.copy()
        env["SWT_PLUGIN_ID"] = plugin.plugin_id
        env["SWT_PLUGIN_ACTION"] = action.action_id
        env["SWT_APP_VERSION"] = APP_VERSION
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(plugin.path),
                text=True,
                capture_output=True,
                timeout=action.timeout_seconds,
                shell=False,
                env=env,
                **hidden_subprocess_kwargs(enabled=os.name == "nt"),
            )
            duration = time.monotonic() - start
            output = ((proc.stdout or "") + ("\n[stderr]\n" + proc.stderr if proc.stderr else ""))[:MAX_PLUGIN_OUTPUT_CHARS]
            ok = proc.returncode == 0
            report = self._write_run_report(plugin, action, proc.returncode, output, "", duration)
            return PluginRunResult(ok, plugin.plugin_id, action.action_id, proc.returncode, output, "", report, duration)
        except subprocess.TimeoutExpired as exc:
            duration = time.monotonic() - start
            output = ((exc.stdout or "") + ("\n[stderr]\n" + exc.stderr if exc.stderr else ""))[:MAX_PLUGIN_OUTPUT_CHARS]
            report = self._write_run_report(plugin, action, None, output, "timeout", duration)
            return PluginRunResult(False, plugin.plugin_id, action.action_id, None, output, "timeout", report, duration)
        except Exception as exc:
            duration = time.monotonic() - start
            report = self._write_run_report(plugin, action, None, "", f"{type(exc).__name__}: {exc}", duration)
            return PluginRunResult(False, plugin.plugin_id, action.action_id, None, "", f"{type(exc).__name__}: {exc}", report, duration)

    def _write_run_report(self, plugin: PluginManifest, action: PluginAction, exit_code: int | None, output: str, error: str, duration: float) -> Path | None:
        try:
            safe_id = sanitize_filename_component(plugin.plugin_id, fallback="plugin", max_length=80)
            path = allocate_report_path(PLUGIN_RUN_DIR, safe_id, ".txt")
            content = (
                "Sioni Windows Toolkit Pro - Plugin-Ausführung\n"
                f"App-Version: {APP_VERSION}\n"
                f"Plugin: {plugin.name} ({plugin.plugin_id})\n"
                f"Aktion: {action.title} ({action.action_id})\n"
                f"Risiko: {plugin.risk}\n"
                f"Exitcode: {exit_code if exit_code is not None else '—'}\n"
                f"Dauer: {duration:.2f} s\n"
                f"Fehler: {error or '—'}\n\n"
                "Ausgabe:\n"
                f"{output or '—'}\n"
            )
            atomic_write_text(path, content)
            return path
        except Exception:
            return None

    def report_text(self, plugins: list[PluginManifest]) -> str:
        lines = [
            "Sioni Windows Toolkit Pro - Plugin-Bericht",
            f"App-Version: {APP_VERSION}",
            f"Plugin-Ordner: {self.plugin_dir}",
            f"Plugins gefunden: {len(plugins)}",
            "",
            "Sicherheitsstand 1.6.4 intern: Plugin-Code kann nur nach Aktivierung und ausdrücklicher Nutzerfreigabe als externer Python-Prozess gestartet werden. Es erfolgt kein Import in den App-Prozess.",
            "",
        ]
        for plugin in plugins:
            lines.extend([
                f"[{plugin.severity.upper()}] {plugin.name} ({plugin.plugin_id})",
                f"  Version: {plugin.version}",
                f"  Autor: {plugin.author}",
                f"  Typ: {plugin.plugin_type}",
                f"  Risiko: {plugin.risk}",
                f"  Aktiviert: {'ja' if plugin.enabled else 'nein'}",
                f"  Rechte: {plugin.permissions_text}",
                f"  Sprachen: {', '.join(plugin.languages) if plugin.languages else '—'}",
                f"  Aktionen: {', '.join(a.action_id for a in plugin.actions) if plugin.actions else '—'}",
                f"  Manifest-SHA256: {plugin.manifest_sha256 or '—'}",
                f"  Pfad: {plugin.path}",
            ])
            if plugin.issues:
                lines.append("  Hinweise:")
                for issue in plugin.issues:
                    extra = f" ({issue.detail})" if issue.detail else ""
                    lines.append(f"    - {issue.severity}: {issue.message_key}{extra}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"
