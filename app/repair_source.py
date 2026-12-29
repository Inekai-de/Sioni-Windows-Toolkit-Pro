"""User-selected DISM sources. File paths are passed as data, never shell code."""
from __future__ import annotations

import base64
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Callable

from .command_catalog import CommandSpec
from .console_encoding import decode_console_output
from .windows_process_isolation import hidden_subprocess_kwargs
from .windows_system_tools import system_tool

RESTORE_COMMAND = 'DISM /Online /Cleanup-Image /RestoreHealth'


class SourceError(Exception):
    def __init__(self, key: str, detail: str = ''):
        self.key, self.detail = key, detail
        super().__init__(key + (': ' + detail if detail else ''))


@dataclass(frozen=True)
class ImageEntry:
    path: str
    index: int
    name: str


@dataclass(frozen=True)
class ImageDetails:
    entry: ImageEntry
    architecture: str
    version: str
    revision: int
    edition: str
    languages: tuple[str, ...]
    size: int
    mtime_ns: int


@dataclass(frozen=True)
class SourceCatalog:
    images: tuple[ImageEntry, ...]
    target: dict
    iso_path: str = ''


@dataclass(frozen=True)
class RepairSource:
    path: str
    index: int
    limit_access: bool
    size: int
    mtime_ns: int

    def validate(self) -> None:
        path = Path(self.path)
        if path.suffix.lower() not in {'.wim', '.esd'} or not path.is_absolute():
            raise SourceError('invalid_file')
        if isinstance(self.index, bool) or not isinstance(self.index, int) or self.index < 1:
            raise SourceError('invalid_index')
        try:
            stat = path.stat()
        except OSError as exc:
            raise SourceError('source_changed', str(exc)) from exc
        if not path.is_file() or (stat.st_size, stat.st_mtime_ns) != (self.size, self.mtime_ns):
            raise SourceError('source_changed')

    def arguments(self) -> list[str]:
        # No cmd.exe or PowerShell parsing of this file path occurs in capture mode.
        kind = Path(self.path).suffix[1:].upper()
        args = ['/Online', '/Cleanup-Image', '/RestoreHealth', f'/Source:{kind}:{self.path}:{self.index}']
        if self.limit_access:
            args.append('/LimitAccess')
        return args


@dataclass(frozen=True)
class RepairCommandSpec(CommandSpec):
    repair_source: RepairSource | None = None


def has_restore_health(spec: CommandSpec) -> bool:
    return any(command.casefold() == RESTORE_COMMAND.casefold() for command in spec.commands)


def configure_spec(spec: CommandSpec, source: RepairSource | None) -> CommandSpec:
    if source is None:
        return spec
    if not has_restore_health(spec):
        raise SourceError('invalid_command')
    source.validate()
    display = subprocess.list2cmdline(['DISM', *source.arguments()])
    commands = tuple(display if c.casefold() == RESTORE_COMMAND.casefold() else c for c in spec.commands)
    values = asdict(spec)
    values.pop('repair_source', None)
    return RepairCommandSpec(**(values | {'commands': commands}), repair_source=source)


def source_for(spec: CommandSpec) -> RepairSource | None:
    return getattr(spec, 'repair_source', None)


def source_arguments(spec: CommandSpec, command: str) -> list[str] | None:
    source = source_for(spec)
    if source is None:
        return None
    display = subprocess.list2cmdline(['DISM', *source.arguments()])
    if command != display:
        return None
    source.validate()
    return source.arguments()


def _powershell_argv(script: str) -> list[str]:
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    return [system_tool('powershell'), '-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded]


def terminal_script(program: str, arguments: list[str]) -> str:
    # PowerShell single-quoted literals never expand $, %, backticks or subexpressions.
    from .powershell_literals import single_quoted as quote
    return '& ' + ' '.join(quote(value) for value in [program, *arguments])


def run_native(argv: list[str], *, cancelled: Callable[[], bool], env: dict | None = None) -> str:
    if cancelled():
        raise SourceError('cancelled')
    kwargs = hidden_subprocess_kwargs(enabled=os.name == 'nt')
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, shell=False, **kwargs) as proc:
        deadline = time.monotonic() + 120
        while True:
            try:
                output, _ = proc.communicate(timeout=0.15)
                break
            except subprocess.TimeoutExpired:
                if cancelled() or time.monotonic() >= deadline:
                    proc.terminate()
                    try:
                        proc.communicate(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.communicate()
                    raise SourceError('cancelled' if cancelled() else 'timeout')
    if cancelled():
        raise SourceError('cancelled')
    # JSON emitted by PowerShell is explicit UTF-8; native DISM uses the console code page.
    if '-EncodedCommand' in argv:
        text = output.decode('utf-8-sig', errors='replace').strip()
    else:
        text = decode_console_output(output)
    if proc.returncode:
        raise SourceError('probe_failed', text[-6000:])
    return text


_RESOLVE_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
try {
    $p = $env:SIONI_REPAIR_SOURCE_PATH
    $files = @()
    if ([IO.Path]::GetExtension($p) -ieq '.iso') {
        $disk = Get-DiskImage -ImagePath $p -ErrorAction Stop
        if (-not $disk.Attached) {
            $disk = Mount-DiskImage -ImagePath $p -StorageType ISO -Access ReadOnly -PassThru -ErrorAction Stop
        }
        $volumes = @($disk | Get-Volume -ErrorAction Stop)
        foreach ($volume in $volumes) {
            if ($volume.DriveLetter) {
                foreach ($name in @('install.wim','install.esd')) {
                    $candidate = '{0}:\sources\{1}' -f $volume.DriveLetter,$name
                    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $files += $candidate }
                }
            }
        }
    } else { $files = @($p) }
    $reg = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $arch = $env:PROCESSOR_ARCHITEW6432
    if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    $languages = @(Get-ChildItem -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\MUI\UILanguages' -ErrorAction SilentlyContinue | ForEach-Object { $_.PSChildName })
    [ordered]@{
        files = @($files)
        target = @{ edition = [string]$reg.EditionID; build = [int]$reg.CurrentBuildNumber; revision = [int]$reg.UBR; architecture = [string]$arch; languages = @($languages) }
    } | ConvertTo-Json -Depth 5 -Compress
} catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }
'''


def parse_images(text: str, path: str) -> tuple[ImageEntry, ...]:
    blocks = re.split(r'(?mi)^\s*Index\s*:\s*(\d+)\s*$', text)
    images = []
    for offset in range(1, len(blocks), 2):
        index = int(blocks[offset])
        name = re.search(r'(?mi)^\s*Name\s*:\s*(.+)$', blocks[offset + 1])
        if index < 1 or name is None or any(item.index == index for item in images):
            raise SourceError('invalid_images')
        images.append(ImageEntry(path, index, name.group(1).strip()))
    if not images or len(images) > 128:
        raise SourceError('invalid_images')
    return tuple(images)


def inspect_source(path: str, cancelled: Callable[[], bool]) -> SourceCatalog:
    file = Path(path)
    if file.suffix.lower() not in {'.wim', '.esd', '.iso'} or not file.is_absolute() or not file.is_file():
        raise SourceError('invalid_file')
    env = os.environ.copy()
    env['SIONI_REPAIR_SOURCE_PATH'] = str(file)
    raw = run_native(_powershell_argv(_RESOLVE_SCRIPT), cancelled=cancelled, env=env)
    try:
        payload = json.loads(raw)
        paths = payload['files']
        target = payload['target']
        if not isinstance(paths, list) or not isinstance(target, dict):
            raise ValueError('Unexpected source data')
    except (ValueError, KeyError, TypeError) as exc:
        raise SourceError('invalid_images', str(exc)) from exc
    if not paths:
        raise SourceError('no_install_image')
    images = []
    for name in paths:
        image = Path(name)
        if image.suffix.lower() not in {'.wim', '.esd'} or not image.is_absolute() or not image.is_file():
            raise SourceError('invalid_file')
        raw = run_native([system_tool('dism'), '/English', '/Get-WimInfo', f'/WimFile:{image}'], cancelled=cancelled)
        images.extend(parse_images(raw, str(image)))
    return SourceCatalog(tuple(images), target, str(file) if file.suffix.lower() == '.iso' else '')


def inspect_image(entry: ImageEntry, cancelled: Callable[[], bool]) -> ImageDetails:
    path = Path(entry.path)
    try:
        before = path.stat()
    except OSError as exc:
        raise SourceError('source_changed', str(exc)) from exc
    raw = run_native([system_tool('dism'), '/English', '/Get-WimInfo', f'/WimFile:{path}', f'/Index:{entry.index}'], cancelled=cancelled)
    def value(label: str) -> str:
        found = re.search(r'(?mi)^\s*' + re.escape(label) + r'\s*:\s*([^\r\n]+)', raw)
        return found.group(1).strip() if found else ''
    if value('Index') != str(entry.index):
        raise SourceError('invalid_images')
    languages = tuple(dict.fromkeys(re.findall(r'(?mi)^\s+([a-z]{2,3}-[a-zA-Z-]{2,20})(?:\s+\(Default\))?\s*$', raw)))
    revision = value('ServicePack Build')
    try:
        after = path.stat()
    except OSError as exc:
        raise SourceError('source_changed', str(exc)) from exc
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise SourceError('source_changed')
    return ImageDetails(entry, value('Architecture'), value('Version'), int(revision) if revision.isdigit() else 0, value('Edition'), languages, after.st_size, after.st_mtime_ns)


def normalize_arch(value: str) -> str:
    return {'amd64':'x64','9':'x64','0':'x86','12':'arm64','aarch64':'arm64'}.get(value.casefold(), value.casefold())


def compatibility_issues(details: ImageDetails, target: dict) -> tuple[bool, tuple[str, ...]]:
    source_arch, target_arch = normalize_arch(details.architecture), normalize_arch(str(target.get('architecture','')))
    if source_arch not in {'x86', 'x64', 'arm', 'arm64'} or target_arch not in {'x86', 'x64', 'arm', 'arm64'}:
        return True, ('architecture_unknown',)
    if source_arch != target_arch:
        return True, ('architecture_mismatch',)
    warnings = []
    version = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:\.\d+)?', details.version)
    if version is None:
        warnings.append('version_unknown')
    else:
        major, minor, build = map(int, version.groups())
        if (major,minor) != (10,0):
            return True, ('version_mismatch',)
        try:
            target_build = int(target.get('build',0))
            revision = int(target.get('revision',0))
        except (TypeError, ValueError):
            return True, ('version_unknown',)
        families = ({18362,18363}, set(range(19041,19046)), {22621,22631}, {26100,26200,26300})
        if build < 10240 or (build != target_build and not any({build,target_build} <= f for f in families)):
            warnings.append('build_mismatch')
        if not details.revision or revision <= 0:
            warnings.append('version_unknown')
        elif details.revision < revision:
            warnings.append('source_older')
    if not details.edition or details.edition.casefold() != str(target.get('edition','')).casefold():
        warnings.append('edition_mismatch')
    installed = {str(x).casefold() for x in (target.get('languages') or []) if x}
    provided = {x.casefold() for x in details.languages}
    if not installed or not provided or not installed.issubset(provided):
        warnings.append('language_mismatch')
    return bool(warnings), tuple(warnings)
