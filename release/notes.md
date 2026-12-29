## Sioni Windows Toolkit Pro 3

Kostenloses Privatprojekt für Windows 10 und 11 (x64) unter MIT-Lizenz.

**[Setup herunterladen](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3/Sioni_Windows_Toolkit_Pro_3_Setup_Windows_x64.exe)** · **[Portable ZIP herunterladen](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3/Sioni_Windows_Toolkit_Pro_3_Portable_Windows_x64.zip)** · [Kurzanleitung und Screenshots](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro#erste-schritte)

### Umstieg von 2.5 oder einer Beta

Die ältere App schließen und einmal das Setup von dieser Seite starten. Für den portablen Betrieb die ZIP entpacken und den vorhandenen Datenordner sichern. Die einzelne Portable-EXE ist für den integrierten Updater vorgesehen.

### Änderungen

- Über **Ansicht** zwischen Kacheln und klassischer Befehlsliste wechseln.
- 103 Befehle mit Hinweisen zu Risiko, Administratorrechten und weiteren Schritten.
- SFC-Auswertung berücksichtigt Integritätsverletzungen auch bei Exitcode 0.
- Beim Update wartet das Setup auf die Toolkit-Prozesse des gewählten Installationsordners.
- App-Updates ausschließlich über GitHub mit signierten TUF-Metadaten und SHA-256-Prüfung.

### Dateien prüfen

In PowerShell mit `Get-FileHash .\Dateiname.exe -Algorithm SHA256` die Prüfsumme ermitteln und mit `SHA256SUMS.txt` vergleichen. Windows kann beim Start einen unbekannten Herausgeber anzeigen. Die Signatur des Updatekatalogs ist von einer Windows-Code-Signatur unabhängig.
