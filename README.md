# Sioni Windows Toolkit Pro 3

**[Installer herunterladen (EXE)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3/Sioni_Windows_Toolkit_Pro_3_Setup_Windows_x64.exe)** · **[Portable Version herunterladen (ZIP)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3/Sioni_Windows_Toolkit_Pro_3_Portable_Windows_x64.zip)**

Kostenloses Privatprojekt für Windows 10 und 11 (x64). Das Toolkit bündelt 103 Befehle und Hilfen für Diagnose, Wartung und Reparatur. Es zeigt vor dem Start, was ein Befehl tut, welche Rechte er braucht und welche Risiken er hat.

[Alle Downloads und Prüfsummen](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/latest) · [Fehler melden](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/issues) · [MIT-Lizenz](LICENSE)

## Welche Datei brauche ich?

| Datei | Verwendung |
| --- | --- |
| [Setup für Windows x64](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3/Sioni_Windows_Toolkit_Pro_3_Setup_Windows_x64.exe) | Normale Installation oder Umstieg von einer älteren Ausgabe |
| [Portable Version (ZIP)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3/Sioni_Windows_Toolkit_Pro_3_Portable_Windows_x64.zip) | Vollständig entpacken und die Anwendung starten. Die Datei `portable.flag` neben der EXE belassen. Einstellungen und Protokolle liegen im Unterordner `Data`. |
| Onedir … x64.zip | Entpackte Anwendung mit separaten Bibliotheken, ohne Setup |
| Portable … x64.exe | Ersatzdatei für das integrierte Portable-Update. Beim ersten Start die ZIP verwenden. |

## Erste Schritte

1. Beim ersten Start den Datenordner bestätigen. Beim Wechsel von einer Beta die bisherige Installation beenden und das Setup einmal manuell starten.
2. In der Übersicht einen Bereich öffnen oder mit **Strg+F** suchen. Für eine erste Diagnose eignet sich **SFC nur prüfen**.
3. Beschreibung und Befehl lesen. Erst mit **Ausführen** starten. Änderungen am System vorab absichern. Administratorrechte nur bei Bedarf anfordern.
4. Ergebnis im Protokoll prüfen. Vor einer Weitergabe persönliche Daten aus dem Protokoll entfernen.
5. Über **Ansicht** zwischen Kacheln und klassischer Liste wechseln. Ein Klick auf den Versionsstatus öffnet die Updateprüfung.

![Kachelübersicht](docs/tiles.png)

![Klassische Ansicht mit Befehlen und Beschreibungen](docs/classic.png)

Die Bilder zeigen die deutsche Oberfläche aus einem isolierten Qt-Testlauf. Die Betriebssystemanzeige hängt vom Testsystem ab.

## Updates und Datenschutz

App-Updates kommen ausschließlich aus den GitHub Releases dieses Projekts. Das Toolkit prüft die signierten TUF-Metadaten, Pakettyp, Version, Größe und SHA-256 vor der Installation. Die automatische Suche ist abschaltbar. Bei der Anfrage sieht GitHub die IP-Adresse und angeforderten Dateien. Die App sendet dabei keine Diagnoseprotokolle. Bereits installierte ältere Versionen kennen diese GitHub-Adresse noch nicht.

## Entwicklung

Für einen lokalen Test unter Python 3.12 die Abhängigkeiten aus `requirements.txt` und pytest installieren. Die Windows-Pakete entstehen mit `python tools/build.py` in einem frischen Checkout. Die Umgebungsvariable `ISCC` verweist auf ISCC.exe von Inno Setup 7. Der Windows-Test prüft in einem temporären Verzeichnis zwei laufende Instanzen und eine unabhängige Kopie. Die Anwendung selbst enthält keine privaten Signaturschlüssel.

Der eigene Quellcode steht unter der MIT-Lizenz. Für mitgelieferte Bibliotheken und Marken gelten die Bedingungen der jeweiligen Rechteinhaber. Sioni ist ein unabhängiges Projekt.
