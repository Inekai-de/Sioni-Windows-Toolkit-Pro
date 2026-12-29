"""Evidence-based Windows Update guidance. Reading never changes Windows."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import html
import json
import re

SNAPSHOT_DATE = "2026-10-18"
MICROSOFT_KB = "https://support.microsoft.com/en-us/servicing/os/windows-11/2026/10/kb5127648-windows-11-24h2-25h2-26h2-security-update"
MICROSOFT_HELP = "https://support.microsoft.com/en-us/windows/windows-update-troubleshooter-19bc41ca-ad72-ae67-af3c-89ce169755dd"
REPORTED_CODES = ("0x800F0845", "0x80070306", "0x800F0989")
RELATED_KBS = ("KB5127648", "KB5089549", "KB5121003", "KB5129195", "KB5124010", "KB5124012")
SYMPTOMS = ("installation", "network", "rdp", "sac", "audio", "xbox")

# Registry, hotfix inventory and update history are read-only. Each collection
# has its own failure marker; a missing log is never reported as a clean scan.
EVIDENCE_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$r = @{ build=''; edition=''; installed=@(); events=@(); history=@(); unavailable=@() }
try { $os=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'; $r.build="$($os.CurrentBuildNumber).$($os.UBR)"; $r.edition=$os.EditionID } catch { $r.unavailable += 'os' }
try { $r.installed=@(Get-HotFix | Select-Object -ExpandProperty HotFixID) } catch { $r.unavailable += 'hotfixes' }
foreach ($log in @('System','Microsoft-Windows-WindowsUpdateClient/Operational')) {
 try {
  $e=@(Get-WinEvent -FilterHashtable @{LogName=$log;ProviderName='Microsoft-Windows-WindowsUpdateClient';Level=2;StartTime=(Get-Date).AddDays(-30)} -MaxEvents 30 -ErrorAction Stop)
  $r.events += @($e | ForEach-Object { @{date=$_.TimeCreated.ToString('s'); id=$_.Id; message=$_.Message; log=$log} })
 } catch { if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { $r.unavailable += $log } }
}
try {
 $s=New-Object -ComObject Microsoft.Update.Session; $q=$s.CreateUpdateSearcher(); $n=[Math]::Min(50,$q.GetTotalHistoryCount())
 if ($n -gt 0) { $r.history=@($q.QueryHistory(0,$n) | Where-Object {$_.Date -ge (Get-Date).AddDays(-30)} | ForEach-Object { @{date=$_.Date.ToString('s'); title=$_.Title; code=('0x{0:X8}' -f ($_.HResult -band 0xffffffffL)); result=[int]$_.ResultCode; operation=[int]$_.Operation} }) }
} catch { $r.unavailable += 'history' }
$r | ConvertTo-Json -Depth 5 -Compress
"""


@dataclass(frozen=True)
class UpdateEvidence:
    build: str = ""
    edition: str = ""
    installed: tuple[str, ...] = ()
    failures: str = ""
    unavailable: tuple[str, ...] = ()
    collected_at: str = ""


def extract_codes(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys("0x" + m.upper() for m in re.findall(
        r"(?i)(?<![\w])0x([0-9a-f]{8})(?![\w])", text)))


def extract_kbs(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(m.upper() for m in re.findall(r"(?i)\bKB\d{7}\b", text)))


def parse_evidence(raw: str) -> UpdateEvidence:
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("object required")
        if not all(isinstance(data.get(key), list) for key in ('installed', 'events', 'history', 'unavailable')):
            raise ValueError("incomplete query result")
        lines = []
        for event in data.get("events", []) or []:
            if isinstance(event, dict):
                lines.append(f"{event.get('date', '')} [{event.get('log', '')}, ID {event.get('id', '')}] {event.get('message', '')}")
        for event in data.get("history", []) or []:
            # Only failed/partially failed INSTALLATIONS, never old successful
            # updates or uninstallations, are evidence for an install error.
            if isinstance(event, dict) and event.get("result") in (3, 4, 5) and event.get("operation") == 1:
                lines.append(f"{event.get('date', '')} {event.get('title', '')}: {event.get('code', '')} [Result {event.get('result')}]")
        installed = data.get("installed", []) or []
        missing = data.get("unavailable", []) or []
        if not isinstance(installed, list) or not isinstance(missing, list):
            raise ValueError("arrays required")
        return UpdateEvidence(str(data.get("build", "")), str(data.get("edition", "")),
                              extract_kbs(" ".join(str(i) for i in installed)), "\n".join(lines)[:60000],
                              tuple(str(i) for i in missing), datetime.now().astimezone().isoformat(timespec="seconds"))
    except (ValueError, TypeError, AttributeError):
        return UpdateEvidence(unavailable=("query",))


def matches_issue_context(evidence: UpdateEvidence) -> bool:
    """A matching build/KB is context, never proof of a fault."""
    return bool(set(evidence.installed) & set(RELATED_KBS)) or evidence.build in {
        f"{base}.{rev}" for base in (26100, 26200, 26300) for rev in (9445, 9457, 9550, 9711)
    }


def guidance_html(translator, evidence: UpdateEvidence, entered: str = "", symptom: str = "installation", *, theme="light") -> str:
    from .help_content import _detail_css
    t = lambda key, **kw: translator.text("update245." + key, "update245." + key, **kw)
    esc = html.escape
    codes = extract_codes(evidence.failures + "\n" + entered)
    kbs = extract_kbs(evidence.failures + "\n" + entered)
    known_codes = [c for c in codes if c in REPORTED_CODES]
    out = [f'<html><head><style>{_detail_css(theme)}</style></head><body>',
           '<h2>' + esc(t("title")) + '</h2><p>' + esc(t("intro")) + '</p>',
           '<p>' + esc(t('help')) + '</p>',
           '<p class="meta">' + esc(t("snapshot", date=SNAPSHOT_DATE)) + '</p>',
           '<h3>' + esc(t("evidence")) + '</h3><table>']
    for key, value in (("build", evidence.build), ("edition", evidence.edition),
                       ("collected", evidence.collected_at), ("installed", ", ".join(evidence.installed)),
                       ("codes", ", ".join(codes)), ("mentioned", ", ".join(kbs))):
        out.append('<tr><td>' + esc(t(key)) + '</td><td>' + esc(value or t("unknown")) + '</td></tr>')
    out.append('</table>')
    if evidence.unavailable:
        out.append('<p><b>' + esc(t("incomplete")) + '</b> ' + esc(", ".join(evidence.unavailable)) + '</p>')
    if entered.strip():
        out.append('<p>' + esc(t("manual")) + '</p>')
    out.append('<h3>' + esc(t("assessment")) + '</h3>')
    out.append('<p>' + esc(t("context_yes" if matches_issue_context(evidence) else "context_no")) + '</p>')
    out.append('<p>' + esc(t("reported", codes=", ".join(known_codes)) if known_codes else t("no_match")) + '</p>')
    other = [c for c in codes if c not in REPORTED_CODES]
    if other:
        out.append('<p>' + esc(t("other", codes=", ".join(other))) + '</p>')
    out.append('<h3>' + esc(t("next")) + '</h3><ol>')
    out.extend('<li><p>' + esc(t("step" + str(i))) + '</p></li>' for i in range(1, 5))
    out.append('</ol><h3>' + esc(t("symptom." + (symptom if symptom in SYMPTOMS else "installation"))) + '</h3>')
    out.append('<p>' + esc(t("advice." + (symptom if symptom in SYMPTOMS else "installation"))) + '</p>')
    out.append('<p>' + esc(t("limits")) + '</p><h3>' + esc(t("sources")) + '</h3><ul>')
    for url, key in ((MICROSOFT_KB, "source_kb"), (MICROSOFT_HELP, "source_help")):
        out.append(f'<li><a href="{esc(url)}">{esc(t(key))}</a></li>')
    out.append('</ul><h3>' + esc(t("raw")) + '</h3><p>' + esc(t("privacy")) + '</p><pre>'
               + esc(evidence.failures or t("no_events")) + '</pre></body></html>')
    return ''.join(out)


def knowledge_html(translator) -> str:
    """Static help without claiming that a device has been examined."""
    t = lambda key, **kw: html.escape(translator.text('update245.'+key, key, **kw))
    out = ['<h2>'+t('title')+'</h2><p>'+t('help')+'</p><p>'+t('snapshot', date=SNAPSHOT_DATE)+'</p>']
    for symptom in SYMPTOMS:
        out.append('<h3>'+t('symptom.'+symptom)+'</h3><p>'+t('advice.'+symptom)+'</p>')
    out.append('<p>'+t('limits')+'</p><p>'+t('privacy')+'</p>')
    for url, key in ((MICROSOFT_KB, 'source_kb'), (MICROSOFT_HELP, 'source_help')):
        out.append(f'<p><a href="{html.escape(url)}">{t(key)}</a></p>')
    return ''.join(out)
