"""Preview-first support export. Raw snapshots are kept in memory, never on disk."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import platform
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .atomic_io import atomic_zip_output
from .report_paths import allocate_report_path


@dataclass(frozen=True)
class PrivacyOptions:
    identities: bool = True
    paths: bool = True
    network: bool = True

    @property
    def fully_enabled(self) -> bool:
        return self.identities and self.paths and self.network


@dataclass(frozen=True)
class SupportSnapshot:
    entries: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class SupportPreview:
    entries: tuple[tuple[str, bytes], ...]
    options: PrivacyOptions

    @property
    def size(self) -> int:
        return sum(len(payload) for _, payload in self.entries)


def _valid_name(name: str) -> bool:
    path = PurePosixPath(name)
    return (bool(name) and '\x00' not in name and not path.is_absolute() and '..' not in path.parts and
            ':' not in name and '\\' not in name and name == path.as_posix())


def redact_private_text(text: str, options: PrivacyOptions = PrivacyOptions(), *,
                        environment: dict[str, str] | None = None) -> str:
    env = dict(os.environ) if environment is None else environment
    out = text
    if options.paths:
        # Replace both normal and JSON-escaped spellings of known storage paths.
        values = [env.get(key, '') for key in ('USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP')]
        if environment is None:
            values.append(str(Path.home()))
        for value in sorted((v for v in values if len(v) > 2), key=len, reverse=True):
            for spelling in (value.replace('\\', '\\\\'), value, value.replace('\\', '/')):
                out = re.sub(re.escape(spelling), '[PATH]', out, flags=re.I)
        # Other absolute Windows/UNC paths are redacted too, not just C:\Users.
        out = re.sub(r'(?i)(?<![\w])(?:[a-z]:[\\/]|\\\\)[^\r\n<>"|]*', '[PATH]', out)
        out = re.sub(r'(?i)(?:/home/|/Users/)[^\s<>"|]+', '[PATH]', out)
    if options.identities:
        names = [env.get('USERNAME') or env.get('USER', ''), env.get('COMPUTERNAME', '')]
        if environment is None:
            names.append(platform.node())
        for name in sorted(set(names), key=len, reverse=True):
            if name:
                out = re.sub(r'(?<![\w])' + re.escape(name) + r'(?![\w])', '[IDENTITY]', out, flags=re.I)
        # Other user names in standard local profile paths.
        out = re.sub(r'(?i)([\\/]+Users[\\/]+)[^\\/\s"<>]+', r'\1[USER]', out)
        out = re.sub(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b', '[EMAIL]', out)
    if options.network:
        out = re.sub(r'(?i)(?<![0-9a-f])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f])', '[MAC]', out)
        def ip_replace(match: re.Match) -> str:
            value = match[0]
            try:
                ipaddress.ip_address(value.split('%', 1)[0])
            except ValueError:
                return value
            return '[IP]'
        out = re.sub(r'(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])', ip_replace, out)
        out = re.sub(r'(?i)(?<![\w:])[0-9a-f]*:[0-9a-f:%._-]*:[0-9a-f:%._-]*(?![\w:])', ip_replace, out)
        # Network labels in console output and JSON. Never alter diagnostic keys.
        labels = r'(?:SSID|BSSID|hostname|host name|computername|computer name|DNS suffix|DNS-Suffix|DNS-Suffixsuchliste|Computername|Rechnername|Nom de l.hôte|Nombre de host|Nome host|Nome do host)'
        out = re.sub(r'(?im)^(\s*' + labels + r'\s*[. ]*[:=]\s*).*$', r'\1[NETWORK]', out)
        out = re.sub(r'(?i)("' + labels + r'"\s*:\s*)"(?:\\.|[^"\\])*"', r'\1"[NETWORK]"', out)
        # Host names in URLs; paths may contain tokens and are also private.
        out = re.sub(r'(?i)https?://[^\s<>"\]]+', '[URL]', out)
    return out


def render_support_preview(snapshot: SupportSnapshot, options: PrivacyOptions = PrivacyOptions(),
                           selected: set[str] | None = None) -> SupportPreview:
    entries: list[tuple[str, bytes]] = []
    seen: set[str] = set()
    for name, text in snapshot.entries:
        if name.casefold() == 'support_manifest.json' or not _valid_name(name) or name.casefold() in seen:
            raise ValueError(f'Unsafe or duplicate support member: {name}')
        seen.add(name.casefold())
        if selected is not None and name not in selected:
            continue
        redacted = redact_private_text(text, options)
        # Redaction must preserve valid JSON; process strings, not serialized escape syntax.
        if name.endswith('.json'):
            try:
                data = json.loads(text)
                def visit(value):
                    if isinstance(value, str):
                        return redact_private_text(value, options)
                    if isinstance(value, list):
                        return [visit(v) for v in value]
                    if isinstance(value, dict):
                        result = {}
                        for k, v in value.items():
                            normalized = re.sub(r'[^a-z]', '', str(k).casefold())
                            if options.network and normalized in {'ssid', 'bssid', 'hostname', 'domain', 'dnssuffix', 'ipaddress', 'macaddress'}:
                                result[k] = '[NETWORK]'
                            elif options.identities and normalized in {'username', 'user', 'computername', 'machinename'}:
                                result[k] = '[IDENTITY]'
                            else:
                                result[k] = visit(v)
                        return result
                    return value
                redacted = json.dumps(visit(data), ensure_ascii=False, indent=2)
            except json.JSONDecodeError:
                pass
        entries.append((name, redacted.encode('utf-8')))
    if not entries:
        raise ValueError('No support files selected')
    manifest = {'schema': 1, 'automatic_upload': False,
                'privacy': {'identities': options.identities, 'paths': options.paths, 'network': options.network},
                'notice': 'Pattern-based redaction is not a guarantee of anonymity. Review before sharing.',
                'files': [{'path': name, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()} for name, raw in entries]}
    entries.append(('SUPPORT_MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')))
    return SupportPreview(tuple(entries), options)


def write_support_preview(preview: SupportPreview, target_dir: Path) -> Path:
    """Write exactly the bytes that were previewed; do not recollect any logs."""
    names = [name.casefold() for name, _ in preview.entries]
    if len(names) != len(set(names)) or not all(_valid_name(name) for name, _ in preview.entries):
        raise ValueError('Invalid support preview')
    target_dir.mkdir(parents=True, exist_ok=True)
    target = allocate_report_path(target_dir, 'Sioni_Windows_Toolkit_Pro_Supportpaket', '.zip')
    with atomic_zip_output(target) as archive:
        for name, raw in preview.entries:
            archive.writestr(name, raw)
    return target
