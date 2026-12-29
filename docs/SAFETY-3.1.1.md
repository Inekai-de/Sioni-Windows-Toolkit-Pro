# Sioni Windows Toolkit Pro 3.1.1

## Änderungen in 3.1.1 · Changes in 3.1.1

| Nr. | Deutsch | English |
|---|---|---|
| 01 | Der Update-Reset prüft Windows-Verzeichnis und Cache-Pfade vor dem Dienststopp. | Update reset validates the active Windows directory and cache paths before stopping services. |
| 02 | Nachkontrollen lassen sich abbrechen und separat wiederholen. Eine Fehlersperre bleibt bestehen. | Cancel and retry verification separately. A failure lock remains in place. |
| 03 | Beschädigte Journalzeilen bleiben erhalten. Erneutes Lesen verlängert ihre 24-Stunden-Schutzpause nicht. | Damaged log entries are preserved. Reading them again does not restart the 24-hour hold. |
| 04 | Prüft die App nur eine Voraussetzung, bleibt die Wirkung offen. | A prerequisite check alone leaves the outcome unconfirmed. |
| 05 | Die Kachelauswahl scrollt zu den Aktionen, ohne einen Befehl auszuführen. | Selecting a tile reveals the actions without running a command. |
| 06 | Die Suche erkennt auch Programme und Parameter wie `sfc /verifyonly`. | Search matches executable names and arguments such as `sfc /verifyonly`. |
| 07 | Die vollständige Liste zählt 102 verfügbare Einträge. ResetBase bleibt gesperrt. | The full list counts 102 available commands. ResetBase stays blocked. |
| 08 | Schmale Tabellen lassen mehr Platz für Befehlsnamen und Risiko. | Narrow tables prioritise names and risk levels. |
| 09 | Werkzeugmenü und Katalog nutzen für dieselben Aktionen dieselbe Freigabe. | Menu and catalogue shortcuts share the same approval path. |
| 10 | Alle sechs Sprachen beschreiben `chkdsk C:` korrekt. Die Aktionen unterscheiden interne Prüfungen und Terminalstarts. | All six languages describe `chkdsk C:` correctly. Actions distinguish internal checks from terminal launches. |
| 11 | Beim Sprachwechsel gibt die App die bisherigen Menüs frei. | Changing languages releases old menus. |
| 12 | Die Suche verwendet Karten wieder. Die Auswahl vermeidet doppelte Detailaufrufe. | Search reuses tiles. Selection avoids duplicate detail updates. |
| 13 | Getrennte Module verwalten Pfade, Journal, Befehlsansicht und Fehlerprotokoll. | Separate modules handle paths, the journal, command presentation and fallback logging. |

## Tests

[Windows x64](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/actions/runs/52565896156) · [Reparaturen / Repairs](../tests/test_311_repairs.py) · [Bedienung / UI](../tests/test_311_view.py)

Lokal bestanden 775 Tests. Zwei Windows-Tests laufen separat im Windows-Build. Beim Leeren der Suche in der Kachelansicht sank der Median von 49,7 auf 22,8 ms (24 Durchläufe, 102 Einträge, 1280 × 720, Qt unter Linux ohne Bildschirm). Die Messwerte lassen sich nicht direkt auf Windows übertragen.

775 tests passed locally. The Windows build runs the two platform-specific cases separately. Median time to clear tile search fell from 49.7 to 22.8 ms in 24 headless Linux Qt cycles with 102 entries at 1280 × 720. Windows timings may differ.

Alternative Windows-Pfade und Fehlerzustände wurden simuliert. Keine Eingriffe an beschädigten Produktivsystemen und keine manuelle Windows-Prüfung aller Skalierungsstufen.

Alternate Windows paths and failure states were simulated. No repairs on damaged production systems or manual Windows checks at every display scale.

## Umfang und Grenzen

Die Übersicht erfasst alle 103 Katalogeinträge. 102 bleiben in der vollständigen Ansicht verfügbar. Diagnose ist der Ausgangszustand. Eine Freigabe gilt jeweils für die ausgewählte Aktion. Ein manueller Start ist auch ohne Empfehlung des Assistenten möglich.

1. Diagnosebefehle brauchen keine Freigabe für eine Reparatur. Berichte, Protokolle und temporäre Dateien können entstehen.
2. Der Assistent empfiehlt Reparaturen anhand des Befunds. Nach erfolgreicher DISM-Reparatur folgt die SFC-Prüfung.
3. Der Dialog sperrt ungeeignete und unvollständig erkannte lokale Quellen. Vor Verwendung prüft die App Dateigröße und Änderungszeit erneut. Diese Kontrolle bestätigt keine Echtheit. Nur vertrauenswürdige Originalmedien verwenden.
4. Gemeinsame Buildfamilien sind 18362/18363, 19041–19045, 22621/22631 und 26100/26200/26300. Andere Builds müssen übereinstimmen.
5. Die Edition, Architektur, installierten Oberflächensprachen und der Revisionsstand müssen passen. Ältere Revisionen sind gesperrt.
6. Die App fragt Windows Update nach laufenden Installationen und prüft auf SetupHost. Fehler bei der Abfrage sperren die Reparatur. Dies ist eine Momentaufnahme. Ein paralleler Download oder späterer Start lässt sich damit nicht ausschließen.
7. Kritische Neustarthinweise von Windows Update und CBS blockieren Reparaturen. Ausstehende Dateiumbenennungen allein gelten als Hinweis.
8. Vor einer Komponentenbereinigung muss DISM mit ScanHealth einen fehlerfreien Speicher melden.
9. ResetBase ist ausgeblendet und für Ausführung und Kopieren gesperrt.
10. Der Update-Assistent bietet keinen pauschalen Cache-Reset als nächsten Schritt an.
11. Ein Fehler stoppt die Befehlsfolge. Beim Update-Reset prüft die App die Dienstwiederherstellung. Bereits vorgenommene Änderungen können bestehen bleiben.
12. Die letzte Spalte nennt die Reichweite der Nachkontrolle. Eine erreichbare Update-API beweist keine erfolgreiche Installation. Die Wirkung externer Werkzeuge und Neustarts muss der Anwender prüfen.
13. Das lokale Journal blockiert fehlgeschlagene, unterbrochene und extern ungeklärte Reparaturen im selben Datenordner für 24 Stunden. Auch verwandte Sequenzen werden berücksichtigt. Die Sperre gilt nicht für reine Werkzeugaufrufe und Neustarts.
14. Im gewählten Datenordner protokolliert `logs/repair-3.1.jsonl` Freigaben, Vorprüfungen, Schritte und Ergebnisse. Das App-Protokoll und das Dienstjournal liefern weitere Details. Externes Verhalten nach der Übergabe kann die App nicht beobachten. Vor dem Teilen persönliche Daten entfernen.
15. Vor kritischen Änderungen fordert die App zum Erstellen eines Systemabbilds auf. Sie erstellt oder prüft dieses Abbild nicht. Ein Wiederherstellungspunkt ist dafür kein Ersatz.

## Scope and limitations

The list covers all 103 catalogue entries. Diagnostics are the default. Changes require individual approval. The assistant uses findings, while manual actions remain possible. Local media must match the installed system and meet its patch level. Use trusted media. Active installation and restart signals block repairs. These are point-in-time checks. The store must pass ScanHealth before cleanup. ResetBase is unavailable. Failed sequences stop and service recovery is checked. The last column describes the exact scope of verification. A successful API query does not prove a later update will install.

The local repair journal holds failed, interrupted or externally unresolved repairs for 24 hours within the same data directory. Inspect external results manually. Protect personal data in logs. Create a full system image before high-risk changes. The toolkit does not create that image.

## Legende · Key

| Code | Deutsch | English |
|---|---|---|
| D | Abfrage, Bericht oder Anzeige | Query, report or viewer |
| A | Überwachter Eingriff | Managed action |
| T | Externes Werkzeug | External tool |
| W | Windows-Oberfläche öffnen | Open Windows UI |
| H | Direkthilfe | Direct helper |
| R | Neustart oder Ausschalten | Restart or power off |
| C | Nur kopieren | Copy only |
| X | Gesperrt | Blocked |

## Befehlsprüfung · Command review

| ID | Deutsch | English | Art / Type | Nachkontrolle / Check |
|---|---|---|---|---|
| `dism_checkhealth` | DISM Schnellprüfung | DISM quick check | D | — |
| `dism_scanhealth` | DISM gründliche Prüfung | DISM thorough scan | D | — |
| `dism_restorehealth` | DISM Komponentenstore reparieren | Repair DISM component store | A | DISM /ScanHealth |
| `sfc_verifyonly` | SFC nur prüfen | SFC check only | D | — |
| `sfc_scannow` | SFC Systemdateien reparieren | Repair SFC system files | A | SFC /verifyonly |
| `standard_repair_sequence` | Standard-Reparatursequenz | Standard repair sequence | A | DISM /ScanHealth + SFC /verifyonly |
| `component_analyze` | Komponentenstore analysieren | Analyze component store | D | — |
| `component_cleanup` | Komponentenstore bereinigen | Clean up component store | A | DISM /ScanHealth |
| `chkdsk_scan` | Dateisystem prüfen (CHKDSK) | Check file system (CHKDSK) | D | — |
| `chkdsk_f_terminal` | CHKDSK Reparatur planen | Schedule CHKDSK repair | T | Manual |
| `chkdsk_r_terminal` | CHKDSK Oberflächenprüfung | CHKDSK surface scan | T | Manual |
| `windows_update_interactive_scan` | Windows Update suchen und öffnen | Search for Windows Update and open | A | Update history API |
| `update_reset` | Reset Update-Komponenten | Reset update components | A | Services + Windows Update API |
| `update_repair_sequence` | Update-Reparatursequenz | Update repair sequence | A | DISM /ScanHealth + SFC /verifyonly + Services + Windows Update API |
| `flush_dns` | DNS-Cache leeren | Flush DNS cache | A | Availability of Get-DnsClientCache only |
| `renew_ip` | IP-Adresse erneuern | Renew IP address | A | Preferred IPv4 |
| `winsock_reset` | Winsock zurücksetzen | Reset Winsock | A | Socket support |
| `tcpip_reset` | TCP/IP zurücksetzen | Reset TCP/IP | A | IP interface |
| `network_full_reset` | Netzwerk Standard-Reparatur | Standard network repair | A | IP interface + DNS service |
| `winhttp_proxy_reset` | WinHTTP Proxy zurücksetzen | Reset WinHTTP proxy | A | WinHTTP |
| `store_wsreset` | Microsoft Store Cache zurücksetzen | Reset Microsoft Store cache | T | Manual |
| `store_reset_package` | Store-App per PowerShell zurücksetzen | Reset Store app via PowerShell | A | Store package status |
| `apps_register_all` | Windows-Apps neu registrieren | Re-register Windows apps | A | AppX package status |
| `bootrec_classic` | Bootrec klassische Reparaturbefehle | Bootrec classic repair commands | C | Manual |
| `bcdboot_uefi` | BCDboot UEFI-Startdateien reparieren | Repair BCDboot UEFI boot files | C | Manual |
| `advanced_startup` | Erweiterte Startoptionen öffnen | Open advanced startup options | R | After restart |
| `rstrui` | Systemwiederherstellung starten | Start System Restore | T | Manual |
| `windows_repair_install` | Windows 11: Jetzt neu installieren (Hilfe) | Windows 11: Reinstall now (help) | W | Manual |
| `system_protection` | Computerschutz öffnen | Open system protection | W | Manual |
| `powercfg_batteryreport` | Battery Report erstellen | Create Battery Report | D | — |
| `powercfg_energy` | Energy Report erstellen | Create Energy Report | D | — |
| `powercfg_sleepstudy` | Sleep Study erstellen | Create Sleep Study | D | — |
| `powercfg_sleepstates` | Verfügbare Energiesparzustände anzeigen | Show available power states | D | — |
| `powercfg_lastwake` | Letzten Aufwecker anzeigen | Show last wake source | D | — |
| `powercfg_waketimers` | Aktive Wecktimer anzeigen | Show active wake timers | D | — |
| `powercfg_requests` | Energieanforderungen anzeigen | Show power requests | D | — |
| `powercfg_wake_armed` | Geräte mit Aufweckberechtigung anzeigen | Show devices allowed to wake the PC | D | — |
| `powercfg_current_scheme` | Aktiven Energiesparplan anzeigen | Show active power plan | D | — |
| `reliability_monitor` | Zuverlässigkeitsverlauf öffnen | Open Reliability Monitor | D | — |
| `eventviewer` | Ereignisanzeige öffnen | Open Event Viewer | D | — |
| `systeminfo` | Systeminformationen ausgeben | Output system information | D | — |
| `driverquery` | Treiberliste ausgeben | Output driver list | D | — |
| `memory_diagnostic` | Windows-Speicherdiagnose starten | Start Windows Memory Diagnostic | W | Manual |
| `dxdiag` | DirectX-Diagnose öffnen | Open DirectX Diagnostic Tool | D | — |
| `performance_monitor` | Leistungsüberwachung öffnen | Open Performance Monitor | D | — |
| `resource_monitor` | Ressourcenmonitor öffnen | Open Resource Monitor | D | — |
| `system_diagnostics_report` | Windows-Systemdiagnosebericht starten | Start Windows system diagnostics report | D | — |
| `dxdiag_report` | DirectX-Diagnosebericht speichern | Save DirectX diagnostics report | D | — |
| `device_driver_check` | Geräte- & Treibercheck | Device & driver check | D | — |
| `event_log_analysis` | Windows-Fehleranalyse | Windows error analysis | D | — |
| `hardware_suspicion_preview` | Hardware-Stabilitätscheck | Hardware stability check | D | — |
| `ipconfig_all` | Netzwerkdetails ausgeben | Output network details | D | — |
| `component_cleanup_resetbase` | Komponentenstore bereinigen: ResetBase | Clean up component store: ResetBase | X | Blocked |
| `system_reset` | Windows-Zurücksetzen öffnen | Open Windows reset | T | Manual |
| `plain_restart` | Windows sofort neu starten | Restart Windows now | R | After restart |
| `quick_safe_mode` | Abgesicherten Modus starten | Start Safe Mode | R | After restart |
| `quick_graphics_reset` | Grafiktreiber neu initialisieren | Reinitialize graphics driver | H | Shortcut dispatch |
| `quick_audio_restart` | Windows-Audio neu starten | Restart Windows Audio | A | Get-Service Audiosrv |
| `quick_print_spooler_restart` | Druckdienst neu starten | Restart print service | A | Get-Service Spooler |
| `quick_time_resync` | Windows-Zeit neu synchronisieren | Resynchronize Windows time | A | W32Time service |
| `quick_hardware_rescan` | Hardwareänderungen neu erkennen | Rescan hardware changes | A | PnP inventory |
| `quick_clipboard_clear` | Aktuelle Zwischenablage leeren | Clear current clipboard | H | Clipboard formats |
| `quick_network_adapters_restart` | Aktive Netzwerkadapter neu starten | Restart active network adapters | A | Adapter state |
| `quick_search_service_restart` | Windows-Suchdienst neu starten | Restart Windows Search service | A | Get-Service WSearch |
| `quick_update_services_restart` | Windows Update und BITS neu starten | Restart Windows Update and BITS | A | Get-Service BITS,wuauserv |
| `quick_wlan_report` | WLAN-Fehlerbericht erstellen | Create Wi-Fi troubleshooting report | D | — |
| `quick_display_mode` | Bildschirmmodus auswählen | Choose display mode | W | Manual |
| `quick_wlan_status` | WLAN-Status anzeigen | Show Wi-Fi status | D | — |
| `quick_wlan_driver_info` | WLAN-Treiberinformationen anzeigen | Show Wi-Fi driver information | D | — |
| `quick_dns_register` | DNS-Registrierung erneuern | Refresh DNS registration | A | DNS registration setting |
| `quick_winhttp_proxy_show` | WinHTTP-Proxy anzeigen | Show WinHTTP proxy | D | — |
| `quick_route_table` | Routingtabelle anzeigen | Show routing table | D | — |
| `quick_arp_table` | ARP-Tabelle anzeigen | Show ARP table | D | — |
| `quick_net_connections` | Netzwerkverbindungen und Ports anzeigen | Show network connections and ports | D | — |
| `quick_sound_panel` | Klassische Sound-Einstellungen öffnen | Open classic Sound settings | W | Manual |
| `quick_network_panel` | Netzwerkadapter öffnen | Open network adapters | W | Manual |
| `quick_calc` | Taschenrechner öffnen | Open Calculator | D | — |
| `quick_notepad` | Editor öffnen | Open Notepad | D | — |
| `quick_winver` | Windows-Version anzeigen | Show Windows version | D | — |
| `quick_taskmgr` | Task-Manager öffnen | Open Task Manager | W | Manual |
| `quick_regedit` | Registrierungs-Editor öffnen | Open Registry Editor | W | Manual |
| `quick_restart_explorer` | Explorer neu starten | Restart Explorer | A | Explorer process |
| `quick_shutdown_force` | Windows sofort herunterfahren erzwingen | Force Windows shutdown now | R | After restart |
| `quick_restart_force` | Windows sofort neu starten erzwingen | Force Windows restart now | R | After restart |
| `quick_cleanmgr` | Datenträgerbereinigung öffnen | Open Disk Cleanup | W | Manual |
| `screenshot_10s` | Screenshot mit 10 Sekunden Verzögerung | Screenshot with 10-second delay | D | — |
| `winget_list` | Installierte Programme per winget anzeigen | Show installed programs via winget | D | — |
| `winget_upgrade_all` | Alle winget-Updates starten | Start all winget updates | T | Manual |
| `cleanmgr_sageset` | Datenträgerbereinigung konfigurieren | Configure Disk Cleanup | T | Manual |
| `cleanmgr_sagerun` | Datenträgerbereinigung ausführen | Run Disk Cleanup | T | Manual |
| `optimize_volume_analyze` | Laufwerke analysieren | Analyze drives | D | — |
| `optimize_volume_auto` | Laufwerke Windows-gerecht optimieren | Optimize drives the Windows way | A | Volume health |
| `eventlogs_backup` | Ereignisprotokolle sichern | Back up event logs | D | — |
| `eventlogs_clear_after_backup` | Ereignisprotokolle sichern und leeren | Back up and clear event logs | A | EVTX + exit codes |
| `windows_tools_folder` | Windows-Tools öffnen | Open Windows Tools | W | Manual |
| `control_panel_home` | Systemsteuerung öffnen | Open Control Panel | W | Manual |
| `system_information` | Systeminformationen öffnen | Open System Information | D | — |
| `programs_features` | Programme und Features öffnen | Open Programs and Features | W | Manual |
| `system_properties_advanced` | Erweiterte Systemeinstellungen öffnen | Open advanced system settings | W | Manual |
| `device_manager` | Geräte-Manager öffnen | Open Device Manager | W | Manual |
| `disk_management` | Datenträgerverwaltung öffnen | Open Disk Management | W | Manual |
| `services_console` | Diensteverwaltung öffnen | Open Services | W | Manual |
| `task_scheduler` | Aufgabenplanung öffnen | Open Task Scheduler | W | Manual |
