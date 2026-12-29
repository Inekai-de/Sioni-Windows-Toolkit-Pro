"""Policy shared by both views, preparation and the managed Windows runner."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from .windows_system_tools import system_tool

# Only explicitly reviewed queries, reports and viewers bypass authorisation.
DIAGNOSTICS = frozenset("""
dism_checkhealth dism_scanhealth sfc_verifyonly component_analyze chkdsk_scan
powercfg_batteryreport powercfg_energy powercfg_sleepstudy powercfg_sleepstates
powercfg_lastwake powercfg_waketimers powercfg_requests powercfg_wake_armed
powercfg_current_scheme reliability_monitor eventviewer systeminfo driverquery
dxdiag performance_monitor resource_monitor system_diagnostics_report dxdiag_report
device_driver_check event_log_analysis hardware_suspicion_preview ipconfig_all
quick_wlan_report quick_wlan_status quick_wlan_driver_info quick_winhttp_proxy_show
quick_route_table quick_arp_table quick_net_connections quick_calc quick_notepad
quick_winver screenshot_10s winget_list optimize_volume_analyze eventlogs_backup
system_information
""".split())
HANDOFF = frozenset("""
system_protection memory_diagnostic windows_repair_install quick_display_mode
quick_sound_panel quick_network_panel quick_taskmgr quick_regedit quick_cleanmgr
windows_tools_folder control_panel_home programs_features system_properties_advanced
device_manager disk_management services_console task_scheduler
""".split())
RESTART = {'plain_restart', 'quick_safe_mode', 'advanced_startup',
           'quick_restart_force', 'quick_shutdown_force'}
DISABLED = 'component_cleanup_resetbase'
CRITICAL = {'component_cleanup','standard_repair_sequence','update_reset',
            'update_repair_sequence','windows_repair_install','chkdsk_f_terminal',
            'rstrui','disk_management','quick_regedit','quick_cleanmgr','cleanmgr_sagerun',
            'winget_upgrade_all','dism_restorehealth','sfc_scannow','network_full_reset'}
RESET = {'update_reset','update_repair_sequence'}
DISM = {'dism_restorehealth','standard_repair_sequence','update_repair_sequence'}
SFC = {'sfc_scannow','standard_repair_sequence','update_repair_sequence'}
GROUPS = (RESET, DISM, SFC, {'chkdsk_f_terminal','chkdsk_r_terminal'},
          {'network_full_reset','tcpip_reset','winsock_reset','renew_ip'})

def needs_check(cid):
    return cid not in DIAGNOSTICS | HANDOFF | RESTART | {'quick_clipboard_clear','quick_graphics_reset'}


def journal():
    from .app_info import LOG_DIR
    return Path(LOG_DIR) / 'repair-3.1.jsonl'


def record(cid, event, **info):
    if cid in DIAGNOSTICS:
        return
    path = journal()
    from .repair_journal import append
    append(path, dict(time=time.time(), command=cid, event=event, pid=os.getpid(), **info))


def retry_reason(cid):
    from .repair_journal import reason
    if not needs_check(cid):
        return ''
    related = {cid}
    for group in GROUPS:
        if cid in group:
            related.update(group)
    return reason(journal(), related, time.time())


def retry_blocked(cid):
    return bool(retry_reason(cid))


def native(name, args, timeout):
    from PySide6.QtCore import QThread
    from .console_encoding import decode_console_output
    worker = QThread.currentThread()
    with subprocess.Popen([system_tool(name), *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as proc:
        until = time.monotonic() + timeout
        try:
            while True:
                if worker.isInterruptionRequested():
                    raise InterruptedError('Check cancelled')
                if time.monotonic() >= until:
                    raise subprocess.TimeoutExpired(name, timeout)
                try:
                    output, _ = proc.communicate(timeout=0.2)
                    return proc.returncode, decode_console_output(output).strip()
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()


def powershell(script):
    return native('powershell', ['-NoProfile','-NonInteractive','-Command',
        "$ErrorActionPreference='Stop';" + script], 25)


UPDATE_STATE = """
$i=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateInstaller()
if ($i.IsBusy -or (Get-Process -Name SetupHost -ErrorAction SilentlyContinue)) { 'busy' }
elseif ((New-Object -ComObject Microsoft.Update.SystemInfo).RebootRequired) { 'reboot' }
else { 'idle' }
"""


def store_clean():
    code, output = native('dism', ['/Online','/English','/Cleanup-Image','/ScanHealth'], 3600)
    return code == 0 and 'no component store corruption detected' in output.lower()


def block_reason(cid, pending=False, *, fast=False, continuing=False):
    if cid == DISABLED:
        return 'ResetBase'
    if not needs_check(cid):
        return ''
    if pending:
        return 'Neustart erforderlich / Restart required'
    try:
        if not continuing:
            hold = retry_reason(cid)
            if hold:
                return hold
            if cid in RESET and os.name == 'nt':
                from .update_paths import validate_cache
                validate_cache()
        code, state = powershell(UPDATE_STATE)
        if not code and state == 'idle' and not fast and cid == 'component_cleanup':
            if not store_clean():
                return 'DISM ScanHealth: Kein fehlerfreier Befund / Healthy store not confirmed'
            code, state = powershell(UPDATE_STATE)
        if code or state != 'idle':
            return 'Windows Update: ' + (state if state in ('busy','reboot') else 'Status unklar / unknown')
    except (OSError, ValueError, subprocess.SubprocessError):
        return 'Sicherheitsprüfung fehlgeschlagen / Safety check failed'
    return ''


CHECKS = {
    'quick_restart_explorer': '(Get-Process explorer)',
    'quick_hardware_rescan': '(Get-PnpDevice -PresentOnly | Select-Object -First 1)',
    'quick_network_adapters_restart': "(Get-NetAdapter -Physical | Where-Object Status -eq Up)",
    'quick_time_resync': "(Get-Service W32Time).Status -eq 'Running'",
    'flush_dns': '(Get-Command Get-DnsClientCache)',
    'quick_dns_register': '(Get-DnsClient | Where-Object RegisterThisConnectionsAddress)',
    'renew_ip': "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.AddressState -eq 'Preferred' -and $_.IPAddress -notmatch '^(127[.]|169[.]254[.])' })",
    'network_full_reset': '(Get-NetIPInterface) -and (Get-Service Dnscache)',
    'tcpip_reset': '(Get-NetIPInterface)',
    'winsock_reset': '[Net.Sockets.Socket]::OSSupportsIPv4 -or [Net.Sockets.Socket]::OSSupportsIPv6',
    'store_reset_package': "(Get-AppxPackage Microsoft.WindowsStore).Status -eq 'Ok'",
    'apps_register_all': "@(Get-AppxPackage -AllUsers | Where-Object Status -ne Ok).Count -eq 0",
    'windows_update_interactive_scan': '(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher().GetTotalHistoryCount() -ge 0',
    'optimize_volume_auto': "@(Get-Volume | Where-Object { $_.DriveLetter -and $_.HealthStatus -ne 'Healthy' }).Count -eq 0",
}
SERVICES = {'quick_print_spooler_restart':'Spooler','quick_audio_restart':'Audiosrv',
            'quick_search_service_restart':'WSearch','quick_update_services_restart':'BITS,wuauserv'}


def verify(cid):
    """Return a precise scope. A process exit is never proof a symptom vanished."""
    if cid in DISM or cid == 'component_cleanup':
        if not store_clean():
            return False, 'DISM /ScanHealth'
    if cid in SFC:
        from .command_catalog import find_command
        from .output_analysis import analyze_command_output
        code, output = native('sfc', ['/verifyonly'], 3600)
        if code or 'SFC clean' not in analyze_command_output(find_command('sfc_verifyonly'), output, code, admin_state=True).matched:
            return False, 'SFC /verifyonly'
    if cid in RESET:
        code, text = powershell("""$s=New-Object -ComObject Microsoft.Update.Session
$n=$s.CreateUpdateSearcher().GetTotalHistoryCount()
if ($n -ge 0 -and !(Get-Service wuauserv,bits,cryptsvc | Where-Object StartType -eq Disabled)) { 'OK' }""")
        if code or text != 'OK':
            return False, 'Windows Update API'
    if cid == 'eventlogs_clear_after_backup':
        return None, 'EVTX + Windows exit codes'
    if cid == 'winhttp_proxy_reset':
        code, text = powershell(r'''if (!(Get-ItemPropertyValue 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Internet Settings\Connections' -Name WinHttpSettings -ErrorAction SilentlyContinue)) { 'OK' } else { $b=Get-ItemPropertyValue 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Internet Settings\Connections' -Name WinHttpSettings; if ($b.Length -ge 12 -and [BitConverter]::ToUInt32($b,8) -eq 1) { 'OK' } }''')
        return (not code and text == 'OK'), 'WinHTTP'
    if cid in CHECKS:
        code, result = powershell("if (" + CHECKS[cid] + ") { 'OK' }")
        return (None if not code and result == 'OK' else False), 'Windows / ' + cid
    if cid in SERVICES:
        code, text = powershell("if (!(Get-Service " + SERVICES[cid] + " | Where-Object Status -ne Running)) { 'OK' }")
        return (not code and text == 'OK'), 'Get-Service'
    if cid in RESET:
        return None, 'Windows Update API'
    if cid in DISM | SFC | {'component_cleanup'}:
        return True, ' + '.join(label for ids,label in (
            (DISM | {'component_cleanup'},'DISM /ScanHealth'),(SFC,'SFC /verifyonly'),
            (RESET,'Windows Update API')) if cid in ids)
    return None, 'Exitcode 0 · Wirkung manuell prüfen / Check result manually'


def can_recheck(spec):
    return spec.run_mode == 'capture' and spec.id in (
        DISM | RESET | SFC | {'component_cleanup', 'winhttp_proxy_reset'} | CHECKS.keys() | SERVICES.keys())
