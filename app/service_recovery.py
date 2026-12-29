"""Bounded, journaled service recovery for the two existing Update reset flows.

No change to service start types, dependency configuration, ACLs or catalog order.
A normal reset retains its documented running-root postcondition. On abort, only
roots that Sioni demonstrably started may be returned to their prior stopped state.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .settings_store import read_json_object

RESET_IDS = frozenset({'update_reset', 'update_repair_sequence'})
ROOT_SERVICES = ('wuauserv', 'bits', 'cryptsvc', 'msiserver')
_NAME = re.compile(r'[A-Za-z0-9_.@$ -]{1,256}')


@dataclass(frozen=True)
class ServiceState:
    name: str
    status: str
    requires: tuple[str, ...]


def net_service_command(command: str) -> tuple[str, str] | None:
    match = re.fullmatch(r'\s*net\s+(stop|start)\s+(wuauserv|bits|cryptsvc|msiserver)\s*', command, re.I)
    return (match[1].lower(), match[2].lower()) if match else None


def decode_envelope(output: str) -> dict:
    text = output.strip().lstrip('\ufeff')
    if not text.startswith('{'):
        text = base64.b64decode(text, validate=True).decode('utf-8')
    data = json.loads(text)
    if not isinstance(data, dict) or data.get('schema') != 1:
        raise ValueError('Invalid service-recovery envelope')
    return data


def validate_snapshot(data: dict) -> tuple[ServiceState, ...]:
    rows = data.get('services')
    if not isinstance(rows, list) or not 4 <= len(rows) <= 64:
        raise ValueError('Incomplete or excessive service snapshot')
    states: list[ServiceState] = []
    names: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid service row')
        name, status, requires = row.get('name'), row.get('status'), row.get('requires')
        if not isinstance(name, str) or not _NAME.fullmatch(name) or name.lower() in names:
            raise ValueError('Invalid/duplicate service name')
        if status not in ('Running', 'Stopped'):
            raise ValueError(f'Service {name} is not in a stable Running/Stopped state: {status}')
        if not isinstance(requires, list) or any(not isinstance(x, str) or not _NAME.fullmatch(x) for x in requires):
            raise ValueError('Invalid dependencies')
        names.add(name.lower())
        states.append(ServiceState(name, status, tuple(requires)))
    if not set(ROOT_SERVICES).issubset(names):
        raise ValueError('Missing reset root service')
    dependency_order(tuple(states))  # Reject unexpected cycles before any stop.
    return tuple(states)


def dependency_order(states: tuple[ServiceState, ...]) -> tuple[ServiceState, ...]:
    index = {row.name.lower(): row for row in states}
    visiting, visited, result = set(), set(), []
    def visit(name):
        if name in visiting:
            raise ValueError('Cyclic service graph')
        if name in visited or name not in index:
            return
        visiting.add(name)
        for required in index[name].requires:
            visit(required.lower())
        visiting.remove(name)
        visited.add(name)
        result.append(index[name])
    for name in index:
        visit(name)
    return tuple(result)


def recovery_plan(states: tuple[ServiceState, ...], *, aborted: bool,
                  started_by_us: set[str], attempted_starts: set[str] | None = None) -> list[dict[str, str]]:
    ordered = dependency_order(states)
    result = [{'name': row.name, 'target': 'Running'} for row in ordered if row.status == 'Running']
    if aborted:
        started = {s.lower() for s in started_by_us}
        result += [{'name': row.name, 'target': 'Stopped'} for row in reversed(ordered)
                   if row.status == 'Stopped' and row.name.lower() in ROOT_SERVICES and row.name.lower() in started]
        # A killed/failed start may have changed a service without a successful exit.
        # Do not force-stop an ambiguously/concurrently started service. Verify and
        # explicitly report an incomplete restoration instead of claiming success.
        uncertain = {x.lower() for x in (attempted_starts or set())} - started
        result += [{'name': row.name, 'target': 'Stopped', 'mode': 'verify'} for row in ordered
                   if row.status == 'Stopped' and row.name.lower() in uncertain]
    return result


def _encoded_result(expression: str) -> str:
    return f"$json = {expression} | ConvertTo-Json -Depth 8 -Compress; [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))"


# Address exact SCM names directly, including dependent kernel/filter drivers.
# Get-Service/GetServices enumeration omits device-driver services.
CAPTURE_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.ServiceProcess -ErrorAction Stop
$seen = @{}
function Visit-Service([System.ServiceProcess.ServiceController]$svc) {
    try {
        $name = $svc.ServiceName
        if ($seen.ContainsKey($name)) { return }
        if ($seen.Count -ge 64) { throw 'Service dependency graph exceeds safety limit' }
        $svc.Refresh()
        $requires = @($svc.ServicesDependedOn)
        try { $requiredNames = @($requires | ForEach-Object {$_.ServiceName}) }
        finally { foreach ($required in $requires) { $required.Dispose() } }
        $seen[$name] = [pscustomobject]@{name=$name;status=$svc.Status.ToString();requires=$requiredNames}
        $dependents = @($svc.DependentServices)
        try { foreach ($dep in $dependents) { Visit-Service $dep } }
        finally { foreach ($dep in $dependents) { $dep.Dispose() } }
    } finally { $svc.Dispose() }
}
foreach ($name in @('wuauserv','bits','cryptsvc','msiserver')) {
    Visit-Service ([System.ServiceProcess.ServiceController]::new($name, '.'))
}
''' + _encoded_result('@{schema=1;services=@($seen.Values)}')

VERIFY_STOPPED_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.ServiceProcess -ErrorAction Stop
$states = @(foreach ($name in @('wuauserv','bits','cryptsvc')) {
    $svc = [System.ServiceProcess.ServiceController]::new($name, '.')
    try {
        $svc.Refresh()
        [pscustomobject]@{name=$svc.ServiceName;status=$svc.Status.ToString()}
    } finally { $svc.Dispose() }
})
''' + _encoded_result('@{schema=1;states=$states}')


def stopped_roots(data: dict) -> bool:
    rows = data.get('states')
    if not isinstance(rows, list):
        return False
    expected = {'wuauserv', 'bits', 'cryptsvc'}
    names = [str(row.get('name', '')).lower() for row in rows if isinstance(row, dict)]
    return len(names) == 3 and set(names) == expected and all(row.get('status') == 'Stopped' for row in rows)


def restore_script(plan: list[dict[str, str]]) -> str:
    for row in plan:
        if not _NAME.fullmatch(row.get('name', '')) or row.get('target') not in ('Running', 'Stopped') or row.get('mode', 'ensure') not in ('ensure', 'verify'):
            raise ValueError('Invalid recovery operation')
    payload = base64.b64encode(json.dumps(plan).encode('utf-8')).decode('ascii')
    return r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.ServiceProcess -ErrorAction Stop
$plan = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__PLAN__')) | ConvertFrom-Json
$results = @(foreach ($row in @($plan)) {
    $name = [string]$row.name
    $target = [string]$row.target
    $ok = $false; $errorText = ''; $after = 'Unknown'; $svc = $null
    try {
        $svc = [System.ServiceProcess.ServiceController]::new($name, '.')
        $svc.Refresh()
        if ($row.mode -eq 'verify') {
            # Read-only verification for ambiguous/cancelled starts.
        } elseif ($target -eq 'Running') {
            if ($svc.Status -eq [System.ServiceProcess.ServiceControllerStatus]::StopPending) {
                $svc.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Stopped, [TimeSpan]::FromSeconds(15))
            }
            $svc.Refresh()
            if ($svc.Status -eq [System.ServiceProcess.ServiceControllerStatus]::Stopped) { $svc.Start() }
            $svc.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Running, [TimeSpan]::FromSeconds(15))
        } elseif ($target -eq 'Stopped') {
            if ($svc.Status -eq [System.ServiceProcess.ServiceControllerStatus]::StartPending) {
                $svc.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Running, [TimeSpan]::FromSeconds(15))
            }
            $svc.Refresh()
            if ($svc.Status -ne [System.ServiceProcess.ServiceControllerStatus]::Stopped) {
                # Never force-stop dependents which may have started concurrently.
                $dependents = @($svc.DependentServices)
                try {
                    $active = @($dependents | Where-Object {$_.Status -ne [System.ServiceProcess.ServiceControllerStatus]::Stopped})
                    if ($active.Count -gt 0) { throw 'Dependent services are active; refusing forced stop' }
                } finally { foreach ($dep in $dependents) { $dep.Dispose() } }
                # SCM single-service stop, not ServiceController.Stop() which can
                # recursively stop dependents that started after the check.
                $scExe = [IO.Path]::Combine([Environment]::SystemDirectory, 'sc.exe')
                & $scExe stop $name | Out-Null
                if ($LASTEXITCODE -ne 0) { throw ('Single-service stop refused: ' + $LASTEXITCODE) }
                $svc.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Stopped, [TimeSpan]::FromSeconds(15))
            }
        }
        $svc.Refresh(); $after=$svc.Status.ToString(); $ok=($after -eq $target)
    } catch { $errorText=$_.Exception.Message }
    finally { if ($null -ne $svc) { $svc.Dispose() } }
    [pscustomobject]@{name=$name;target=$target;after=$after;ok=$ok;error=$errorText}
})
'''.replace('__PLAN__', payload) + _encoded_result('@{schema=1;results=$results}')


def recovery_verified(plan: list[dict[str, str]], data: dict) -> bool:
    rows = data.get('results')
    if not isinstance(rows, list) or len(rows) != len(plan):
        return False
    for expected, actual in zip(plan, rows):
        if not isinstance(actual, dict) or str(actual.get('name', '')).lower() != expected['name'].lower():
            return False
        if actual.get('target') != expected['target'] or actual.get('after') != expected['target'] or actual.get('ok') is not True:
            return False
    return True


def unfinished_recovery_journals(log_dir: Path) -> list[Path]:
    return [p for p in sorted(log_dir.glob('service-recovery-*.json'))[-100:]
            if not p.is_symlink() and read_json_object(p, backup_corrupt=False).get('phase') in
            ('prepared', 'executing', 'recovering', 'incomplete')]
