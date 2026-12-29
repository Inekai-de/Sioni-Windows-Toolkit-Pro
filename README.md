# Sioni Windows Toolkit Pro 3.1.1

**Deutsch** · [English](README.en.md)

**[Installer herunterladen (EXE)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Setup_Windows_x64.exe)** · **[Portable ZIP](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Portable_Windows_x64.zip)** · [Quellpaket](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Quellcode.zip) · [SHA-256](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/SHA256SUMS.txt)

**3.1.1 startet mit Diagnose.** Bestätige einen Eingriff nur bei einem konkreten Problem. Erstelle vor kritischen Änderungen ein vollständiges Systemabbild. [Schutzmaßnahmen und Befehlsliste](docs/SAFETY-3.1.1.md)

[![Version 3.1.1](https://img.shields.io/badge/Version-3.1.1-1469b8)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/tag/v3.1.1) ![Windows x64](https://img.shields.io/badge/Windows-x64-155399) ![Sprachen](https://img.shields.io/badge/Sprachen-6-087966) ![Portable ZIP](https://img.shields.io/badge/Portable-ZIP-087966) [![MIT](https://img.shields.io/badge/License-MIT-6450ad)](LICENSE) [![Downloads](https://img.shields.io/github/downloads/Inekai-de/Sioni-Windows-Toolkit-Pro/total?color=1469b8)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases) [![Windows build](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/actions/workflows/windows.yml/badge.svg)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/actions/workflows/windows.yml)

Kostenloses Privatprojekt für Windows 10 und 11 (x64). Das Toolkit bündelt 102 Befehle und Hilfen für Diagnose, Wartung und Reparatur. Es zeigt vor dem Start, was ein Befehl tut, welche Rechte er braucht und welche Risiken er hat.

**6 Oberflächensprachen**  
Deutsch · English · Español · Français · Italiano · Português

## Welche Datei brauche ich?

| Datei | Verwendung |
| --- | --- |
| [Setup für Windows x64](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Setup_Windows_x64.exe) | Normale Installation oder Umstieg von einer älteren Ausgabe |
| [Portable Version (ZIP)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Portable_Windows_x64.zip) | Vollständig entpacken und die Anwendung starten. Die Datei `portable.flag` neben der EXE belassen. Einstellungen und Protokolle liegen im Unterordner `Data`. |
| [Onedir-ZIP](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Onedir_Windows_x64.zip) | Entpackte Anwendung mit separaten Bibliotheken, ohne Setup |
| [Portable-Update (EXE)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Portable_Windows_x64.exe) | Ersatzdatei für das integrierte Portable-Update. Beim ersten Start die ZIP verwenden. |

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

App-Updates kommen ausschließlich aus den GitHub Releases dieses Projekts. Das Toolkit prüft die signierten TUF-Metadaten, Pakettyp, Version, Größe und SHA-256 vor der Installation. Die automatische Suche ist abschaltbar. Bei der Anfrage sieht GitHub die IP-Adresse und angeforderten Dateien. Die App sendet dabei keine Diagnoseprotokolle. Ab Version 3 lässt sich das Update direkt in der App abrufen.

## Entwicklung

Für einen lokalen Test unter Python 3.12 die Abhängigkeiten aus `requirements.txt` und pytest installieren. Die Windows-Pakete entstehen mit `python tools/build.py` in einem frischen Checkout. Die Umgebungsvariable `ISCC` verweist auf ISCC.exe von Inno Setup 7. Der Windows-Test prüft in einem temporären Verzeichnis zwei laufende Instanzen und eine unabhängige Kopie. Die Anwendung selbst enthält keine privaten Signaturschlüssel.

Der eigene Quellcode steht unter der MIT-Lizenz. Für mitgelieferte Bibliotheken und Marken gelten die Bedingungen der jeweiligen Rechteinhaber. Sioni ist ein unabhängiges Projekt.

[Alle Downloads und Prüfsummen](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/latest) · [Fehler melden](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/issues) · [MIT-Lizenz](LICENSE)

## Mehr von Sioni

[Sioni](https://sioni.de/) · [Forum](https://forum.sioni.de/) · [Sioni Mail Studio](https://github.com/Inekai-de/Sioni-Mail-Studio) · [Sioni Song Studio](https://github.com/Inekai-de/Sioni-Song-Studio)
