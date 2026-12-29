## Sioni Windows Toolkit Pro 3.1

Kostenloses Privatprojekt für Windows 10 und 11 (x64) unter MIT-Lizenz.

**[Setup herunterladen](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1/Sioni_Windows_Toolkit_Pro_3.1_Setup_Windows_x64.exe)** · **[Portable ZIP herunterladen](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1/Sioni_Windows_Toolkit_Pro_3.1_Portable_Windows_x64.zip)** · [Kurzanleitung und Screenshots](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro#erste-schritte)

### Was sich ändert

- Die App beginnt im Diagnosemodus. Systemeingriffe brauchen eine einmalige Freigabe. Vor kritischen Eingriffen zuerst ein vollständiges Systemabbild erstellen.
- Der Assistent empfiehlt Reparaturen anhand von Befunden. Nach DISM folgt die SFC-Prüfung. Ein Update-Reset ist kein Standardschritt mehr.
- Lokale Reparaturquellen müssen zu Architektur, Buildfamilie, Edition, installierten Oberflächensprachen und Patchstand passen.
- Erkannte laufende Installationen, kritische Neustarts und ungeklärte Updatezustände blockieren Reparaturen. Vor der Bereinigung prüft DISM den Komponentenspeicher. ResetBase entfällt aus der Bedienung.
- Die App beendet fehlerhafte Sequenzen, prüft die Dienstwiederherstellung und protokolliert die Nachkontrollen. Fehlgeschlagene oder ungeklärte Eingriffe bleiben im gleichen Datenordner 24 Stunden gesperrt. Externe Ergebnisse bitte selbst prüfen.
- Klassische Ansicht und Kacheln bleiben verfügbar. [Prüfübersicht](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/blob/v3.1/docs/SAFETY-3.1.md)

Version 3 kann das Update über GitHub abrufen. Bei Version 2.5 oder einer Beta die alte App beenden und das Setup manuell starten. Für die portable Variante die ZIP vollständig entpacken.

### English

Start with diagnostics. Approve each change separately and create a full system image before high-risk actions. Version 3.1 adds stricter repair media checks, update and reboot guards, failure handling and verification. ResetBase is hidden. Failed or unresolved interventions are held for 24 hours in the same data directory. Verify external results manually. Both layouts and all six languages remain available.

Use the built-in GitHub updater in version 3. For older releases, exit the app and run Setup or extract the full portable ZIP. Compare the SHA-256 hash with SHA256SUMS.txt.
