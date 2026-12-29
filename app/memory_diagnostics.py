"""Read existing Windows Memory Diagnostic results; never schedule or run a test."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Callable

from .process_capture import run_captured_process
from .windows_system_tools import system_tool
from .view_sorting import typed_key

PROVIDER = 'Microsoft-Windows-MemoryDiagnostics-Results'
MAX_RESULTS = 10
# Use invariant event metadata; messages are displayed verbatim, not heuristically
# converted into an assertion that the user's RAM is healthy.
QUERY = r'''
$ErrorActionPreference = 'Stop'
try {
    $events = @(Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-MemoryDiagnostics-Results'} -MaxEvents 10 -ErrorAction Stop)
} catch {
    if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') { $events = @() } else { throw }
}
$rows = @($events | ForEach-Object {
    $message = $_.Message
    [pscustomobject]@{id=[int]$_.Id;record_id=[long]$_.RecordId;time=$_.TimeCreated.ToUniversalTime().ToString('o');provider=$_.ProviderName;message=[string]$message;xml=$_.ToXml()}
})
$json = @{schema=1;events=$rows} | ConvertTo-Json -Depth 5 -Compress
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
'''.strip()


@dataclass(frozen=True)
class MemoryDiagnosticResult:
    event_id: int
    record_id: int
    timestamp: str
    provider: str
    message: str
    xml: str


def parse_results(output: str) -> tuple[MemoryDiagnosticResult, ...]:
    text = output.strip().lstrip('\ufeff')
    if not text.startswith('{'):
        text = base64.b64decode(text, validate=True).decode('utf-8')
    data = json.loads(text)
    if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('events'), list):
        raise ValueError('Invalid memory diagnostics result envelope')
    results = []
    for row in data['events'][:MAX_RESULTS]:
        if not isinstance(row, dict) or row.get('provider') != PROVIDER:
            raise ValueError('Unexpected event provider')
        if type(row.get('id')) is not int or type(row.get('record_id')) is not int:
            raise ValueError('Invalid event identifier')
        stamp = str(row.get('time', '')).strip()
        if not stamp or not isinstance(typed_key(stamp, 'timestamp')[0][1], (int, float)):
            raise ValueError('Invalid event timestamp')
        results.append(MemoryDiagnosticResult(row['id'], row['record_id'], stamp, PROVIDER,
                                             str(row.get('message') or ''), str(row.get('xml') or '')))
    return tuple(sorted(results, key=lambda x: (typed_key(x.timestamp, 'timestamp'), x.record_id), reverse=True))


def read_memory_diagnostics(cancel_requested: Callable[[], bool] | None = None) -> tuple[MemoryDiagnosticResult, ...]:
    result = run_captured_process([system_tool('powershell'), '-NoProfile', '-NonInteractive', '-Command', QUERY],
                                  timeout=30, cancel_requested=cancel_requested)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout or f'PowerShell exit code {result.returncode}')
    return parse_results(result.stdout)


def result_text(results: tuple[MemoryDiagnosticResult, ...]) -> str:
    return '\n\n'.join(f'{row.timestamp} | {row.provider} | Event {row.event_id} | Record {row.record_id}\n{row.message}\n{row.xml}' for row in results)
