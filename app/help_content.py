from __future__ import annotations

from .recovery_log import note as _note_fallback
import html
from typing import Iterable, Any

from .app_info import APP_COPYRIGHT, APP_NAME, APP_SHORT_NAME, APP_VERSION

# Aktueller Hilfe-Stand: 3.0
from .command_catalog import CATEGORIES, COMMANDS, CommandSpec
from .command_localization import localized_command_title, localized_command_short, localized_command_runtime, localized_command_description, localized_command_when_to_use
from .os_compat import APP_RUNTIME_NOTE, OS_LABELS, compatibility_for, compatibility_table_rows, localized_runtime_note
from .runtime_paths import asset_dir


ASSET_DIR = asset_dir()
HELP_LOGO = ASSET_DIR / "app_logo_help_about.png"


def _logo_uri() -> str:
    try:
        if HELP_LOGO.exists():
            return HELP_LOGO.as_uri()
    except Exception:
        _note_fallback()
    return ""


def _detail_css(theme: str = "light") -> str:
    if theme == "dark_gray":
        return """
        body { font-family: Segoe UI, Arial, sans-serif; color: #d4dce6; font-size: 10pt; background: #1f232b; }
        p, li, td, div, span { color: #d4dce6; }
        h2 { margin-top: 0; color: #e5ebf2; font-size: 15pt; }
        h3 { color: #86bdf4; font-size: 11pt; margin-bottom: 4px; }
        p { line-height: 1.35; }
        ul { margin-top: 4px; }
        .meta { color: #aeb8c6; }
        .box { background: #20262f; border: 1px solid #343f4d; padding: 9px; border-radius: 4px; }
        pre { background: #171a20; color: #d7dfe9; border: 1px solid #343f4d; padding: 9px; font-family: Consolas, monospace; white-space: pre-wrap; word-wrap: break-word; }
        li { margin-bottom: 3px; }
        table { border-collapse: collapse; width: 100%; margin: 6px 0 8px 0; }
        th { text-align: left; background: #252b35; border: 1px solid #343f4d; padding: 5px; }
        td { vertical-align: top; border: 1px solid #303945; padding: 5px; }
        """
    if theme == "dark":
        return """
        body { font-family: Segoe UI, Arial, sans-serif; color: #eef3f8; font-size: 10pt; background: #101722; }
        p, li, td, div, span { color: #eef3f8; }
        h2 { margin-top: 0; color: #f2f6fb; font-size: 15pt; }
        h3 { color: #9ed0ff; font-size: 11pt; margin-bottom: 4px; }
        p { line-height: 1.35; }
        ul { margin-top: 4px; }
        .meta { color: #b5c0cf; }
        .box { background: #171d27; border: 1px solid #344155; padding: 9px; border-radius: 4px; }
        pre { background: #090d13; color: #e8eef7; border: 1px solid #344155; padding: 9px; font-family: Consolas, monospace; white-space: pre-wrap; word-wrap: break-word; }
        li { margin-bottom: 3px; }
        table { border-collapse: collapse; width: 100%; margin: 6px 0 8px 0; }
        th { text-align: left; background: #1d2531; border: 1px solid #344155; padding: 5px; }
        td { vertical-align: top; border: 1px solid #2b3647; padding: 5px; }
        """
    return """
        body { font-family: Segoe UI, Arial, sans-serif; color: #182234; font-size: 10pt; }
        h2 { margin-top: 0; color: #102033; font-size: 15pt; }
        h3 { color: #12365a; font-size: 11pt; margin-bottom: 4px; }
        p { line-height: 1.35; }
        ul { margin-top: 4px; }
        .meta { color: #475569; }
        .box { background: #f7f9fc; border: 1px solid #d7dee8; padding: 9px; border-radius: 4px; }
        pre { background: #f6f8fb; border: 1px solid #d7dee8; padding: 9px; font-family: Consolas, monospace; white-space: pre-wrap; word-wrap: break-word; }
        li { margin-bottom: 3px; }
        table { border-collapse: collapse; width: 100%; margin: 6px 0 8px 0; }
        th { text-align: left; background: #eef2f6; border: 1px solid #d8e0ea; padding: 5px; }
        td { vertical-align: top; border: 1px solid #e1e7ef; padding: 5px; }
    """


def _manual_css(theme: str = "light") -> str:
    if theme == "dark_gray":
        return """
        body { font-family: Segoe UI, Arial, sans-serif; color: #d4dce6; font-size: 10pt; background: #1f232b; }
        p, li, td, div, span { color: #d4dce6; }
        h1 { color: #e5ebf2; font-size: 18pt; margin: 0 0 8px 0; }
        h2 { color: #86bdf4; font-size: 13pt; margin-top: 18px; border-bottom: 1px solid #343f4d; padding-bottom: 3px; }
        h3 { color: #cbd5e1; font-size: 11pt; margin-bottom: 4px; }
        p, li { line-height: 1.38; }
        .lead { color: #aeb8c6; }
        .manual-head { display: table; width: 100%; margin-bottom: 12px; border-bottom: 1px solid #343f4d; padding-bottom: 12px; }
        .manual-logo { display: table-cell; width: 64px; vertical-align: middle; }
        .manual-title { display: table-cell; vertical-align: middle; }
        .manual-logo img { width: 52px; height: 52px; }
        .warning { background: #3a2b0d; border: 1px solid #806224; padding: 10px; border-radius: 4px; }
        .ok { background: #102c20; border: 1px solid #2d7048; padding: 10px; border-radius: 4px; }
        code { background: #1a1f28; color: #d7dfe9; padding: 1px 4px; border-radius: 3px; }
        table { border-collapse: collapse; width: 100%; margin: 8px 0 14px 0; }
        th { text-align: left; background: #252b35; border: 1px solid #343f4d; padding: 6px; }
        td { vertical-align: top; border: 1px solid #303945; padding: 6px; }
        """
    if theme == "dark":
        return """
        body { font-family: Segoe UI, Arial, sans-serif; color: #eef3f8; font-size: 10pt; background: #101722; }
        p, li, td, div, span { color: #eef3f8; }
        h1 { color: #ffffff; font-size: 18pt; margin: 0 0 8px 0; }
        h2 { color: #9ed0ff; font-size: 13pt; margin-top: 18px; border-bottom: 1px solid #344155; padding-bottom: 3px; }
        h3 { color: #dce6f2; font-size: 11pt; margin-bottom: 4px; }
        p, li { line-height: 1.38; }
        .lead { color: #b5c0cf; }
        .manual-head { display: table; width: 100%; margin-bottom: 12px; border-bottom: 1px solid #344155; padding-bottom: 12px; }
        .manual-logo { display: table-cell; width: 64px; vertical-align: middle; }
        .manual-title { display: table-cell; vertical-align: middle; }
        .manual-logo img { width: 52px; height: 52px; }
        .warning { background: #3a2b0d; border: 1px solid #8c6a24; padding: 10px; border-radius: 4px; }
        .ok { background: #102f20; border: 1px solid #2f7c4a; padding: 10px; border-radius: 4px; }
        code { background: #1b2533; color: #e8eef7; padding: 1px 4px; border-radius: 3px; }
        table { border-collapse: collapse; width: 100%; margin: 8px 0 14px 0; }
        th { text-align: left; background: #1d2531; border: 1px solid #344155; padding: 6px; }
        td { vertical-align: top; border: 1px solid #2b3647; padding: 6px; }
        """
    return """
        body { font-family: Segoe UI, Arial, sans-serif; color: #182234; font-size: 10pt; }
        h1 { color: #102033; font-size: 18pt; margin: 0 0 8px 0; }
        h2 { color: #12365a; font-size: 13pt; margin-top: 18px; border-bottom: 1px solid #d8e0ea; padding-bottom: 3px; }
        h3 { color: #172033; font-size: 11pt; margin-bottom: 4px; }
        p, li { line-height: 1.38; }
        .lead { color: #475569; }
        .manual-head { display: table; width: 100%; margin-bottom: 12px; border-bottom: 1px solid #d8e0ea; padding-bottom: 12px; }
        .manual-logo { display: table-cell; width: 64px; vertical-align: middle; }
        .manual-title { display: table-cell; vertical-align: middle; }
        .manual-logo img { width: 52px; height: 52px; }
        .warning { background: #fff6df; border: 1px solid #e2c879; padding: 10px; border-radius: 4px; }
        .ok { background: #e8f6ee; border: 1px solid #a9d7bb; padding: 10px; border-radius: 4px; }
        code { background: #f1f5f9; padding: 1px 4px; border-radius: 3px; }
        table { border-collapse: collapse; width: 100%; margin: 8px 0 14px 0; }
        th { text-align: left; background: #eef2f6; border: 1px solid #d8e0ea; padding: 6px; }
        td { vertical-align: top; border: 1px solid #e1e7ef; padding: 6px; }
    """



CATEGORY_GUIDES: dict[str, dict[str, str]] = {
    "Systemdateien": {
        "purpose": "Prüft und repariert die Windows-Komponenten, aus denen Windows seine geschützten Systemdateien wiederherstellt.",
        "typical": "Windows wirkt instabil, Funktionen fehlen, Updates schlagen fehl, Systemdateien wurden beschädigt oder SFC meldet Fehler.",
        "order": "Erst DISM /CheckHealth oder /ScanHealth, dann DISM /RestoreHealth, anschließend SFC /scannow. Danach neu starten und bei Bedarf SFC noch einmal laufen lassen.",
        "avoid": "Nicht mehrfach hintereinander ohne Anlass starten. Wenn DISM dauerhaft mit Quellenfehlern abbricht, braucht man eine saubere Windows-Quelle/ISO oder eine andere Reparaturstrategie.",
    },
    "Datenträger": {
        "purpose": "Prüft Dateisystem, Laufwerksstruktur und bei /r zusätzlich die lesbaren Bereiche des Datenträgers.",
        "typical": "Explorer hängt, Dateien lassen sich nicht öffnen, Windows meldet Laufwerksfehler, Programme stürzen beim Zugriff auf bestimmte Daten ab.",
        "order": "Erst chkdsk C: /scan. Nur bei echten Fehlern /f planen. /r nur bei starkem Verdacht auf defekte Sektoren oder klassische HDD-Probleme.",
        "avoid": "Vor /f oder /r wichtige Daten sichern. Auf großen Laufwerken kann /r sehr lange dauern und belastet den Datenträger stark.",
    },
    "Windows Update": {
        "purpose": "Repariert Update-Caches, Update-Dienste und Komponenten, die Windows Update zum Herunterladen, Prüfen und Installieren nutzt.",
        "typical": "Updates hängen, Fehlercodes erscheinen, Update-Suche startet nicht, Downloads bleiben bei bestimmten Prozentwerten stehen.",
        "order": "Zuerst DISM/SFC prüfen. Dann Windows-Update-Komponenten zurücksetzen. Danach neu starten und Windows Update erneut suchen lassen.",
        "avoid": "Nicht bei jedem kleinen Update-Hänger sofort alle Caches löschen. Bei laufenden Installationen vorher warten oder sauber neu starten.",
    },
    "Netzwerk": {
        "purpose": "Setzt lokale Netzwerk-Caches, Winsock, TCP/IP-Parameter oder Proxy-Einstellungen zurück.",
        "typical": "Keine Namensauflösung, einzelne Webseiten gehen nicht, Updates finden keinen Server, VPN/Proxy/Filtersoftware hat Netzwerkpfade verbogen.",
        "order": "Erst ipconfig /all ansehen, dann DNS-Cache leeren. Winsock/TCP-IP-Reset nur, wenn einfache Schritte nicht reichen. Danach neu starten.",
        "avoid": "Bei Firmen-, VPN- oder Spezialnetzwerken vorsichtig sein. Ein Reset kann manuelle Proxy-, VPN- oder Adaptereinstellungen beeinflussen.",
    },

    "Energie & Akku": {
        "purpose": "Sammelt powercfg-Diagnosen für Laptop-Akku, Energieverbrauch, Standby, Aufwecken und Energiesparpläne.",
        "typical": "Kurze Akkulaufzeit, Akkuverschleiß, Standby entlädt den Akku, Gerät wacht unerwartet auf oder geht nicht in den Energiesparmodus.",
        "order": "Erst Battery Report und verfügbare Energiesparzustände prüfen. Bei Standby-/Verbrauchsproblemen Energy Report, Sleep Study, Requests und Wake-Timer ansehen.",
        "avoid": "Berichte nicht als Reparatur verstehen. powercfg-Diagnosen erklären Ursachen, ändern aber in dieser App bewusst keine Energiepläne oder Geräteberechtigungen.",
    },
    "Store & Apps": {
        "purpose": "Repariert Microsoft Store, App-Pakete und App-Registrierungen.",
        "typical": "Store startet nicht, Apps schließen sofort, App-Updates hängen, Windows-Apps fehlen oder reagieren nicht.",
        "order": "Erst wsreset.exe. Danach gezielt Store-App zurücksetzen. Alle Apps neu registrieren nur als stärkere Maßnahme.",
        "avoid": "Die Neu-Registrierung aller Apps nicht als Standardpflege verwenden. Bei beschädigten Benutzerprofilen kann ein neues Profil sinnvoller sein.",
    },
    "Boot & Wiederherstellung": {
        "purpose": "Öffnet Wiederherstellungswege und dokumentiert Boot-Reparaturbefehle für die Windows-Wiederherstellungsumgebung.",
        "typical": "Windows startet nicht, Bootloader fehlt, Startreparatur wird benötigt, Wiederherstellungspunkt soll zurückgespielt werden.",
        "order": "Im laufenden Windows zuerst Wiederherstellung/erweiterte Startoptionen. Bootrec/BCDboot nur in der Wiederherstellungsumgebung und mit klarer Partitionslage.",
        "avoid": "Nicht blind auf Dual-Boot-, BitLocker- oder Sonderpartitionierungs-Systemen ausführen. Boot-Reparaturen können Startkonfigurationen verändern.",
    },
    "Diagnose": {
        "purpose": "Sammelt Informationen, bevor repariert wird: Fehlerverlauf, Ereignisprotokolle, Treiberlisten, Systemdaten und Speicherdiagnose.",
        "typical": "Unklare Abstürze, wiederkehrende Fehler, Bluescreens, Treiberprobleme, Support- oder Dokumentationsbedarf.",
        "order": "Erst Zuverlässigkeitsverlauf, Geräte- & Treibercheck und Ereignisanzeige prüfen. Dann systeminfo/driverquery sammeln. Speicherdiagnose nur bei Verdacht auf RAM-Probleme.",
        "avoid": "Diagnoseausgaben nicht mit Reparaturen verwechseln. Nicht jeder protokollierte Fehler ist automatisch die Ursache des Problems.",
    },
    "Stabilität & Hardware": {
        "purpose": "Bündelt sichere Windows-nahe Diagnosepunkte für Hardware, Treiber, RAM, DirectX und Leistungsbeobachtung.",
        "typical": "Bei Abstürzen, Bluescreens, Treiberfehlern, RAM-Verdacht, Grafik-/Audio-Problemen oder unklarer Systemlast.",
        "order": "Erst Zuverlässigkeitsverlauf und Systeminformationen prüfen, dann Geräte-Manager, DirectX-Diagnose, Treiberliste, Speicherdiagnose oder Leistungsüberwachung gezielt öffnen.",
        "avoid": "Keine aggressiven Belastungstests ohne Vorbereitung. Die App enthält bewusst sichere Diagnose-Einstiege und keine aggressiven Hardware-Stresstests.",
    },

    "Soforthilfe": {
        "purpose": "Bündelt kleine, klar begrenzte Windows-Helfer für typische Alltagshänger, ohne gleich eine große Reparatursequenz zu starten.",
        "typical": "Grafik hängt, Ton ist plötzlich weg, Druckwarteschlange reagiert nicht, Uhrzeit stimmt nicht, Hardware wird nicht erkannt oder Copy/Paste hängt.",
        "order": "Nur den zum konkreten Symptom passenden Helfer verwenden. Erst den kleinen Eingriff probieren; wenn das Problem bleibt, anschließend die passende Diagnosekategorie öffnen.",
        "avoid": "Nicht mehrere Helfer wahllos hintereinander starten. Soforthilfe ersetzt keine Ursachenanalyse, wenn ein Fehler regelmäßig wiederkommt.",
    },
    "Schnellzugriff & Wartung": {
        "purpose": "Bündelt häufig genutzte Windows-Tools und praktische Wartungsbefehle, die man sonst oft über Ausführen/RUNMRU startet.",
        "typical": "Schnell Taschenrechner, Editor, Task-Manager, winver, regedit oder Datenträgerbereinigung öffnen, Explorer neu starten, einen Screenshot mit 10 Sekunden Verzögerung vorbereiten, winget-Pakete anzeigen oder Programme gesammelt aktualisieren.",
        "order": "Bei reinen Werkzeugen direkt über Ausführen öffnen; harmlose Schnellzugriffe wie Taschenrechner, Editor, winver, Task-Manager, Screenshot und Datenträgerbereinigung starten direkt bzw. mit kurzer Bestätigung passend zum Risiko. winget list und winget upgrade laufen im Terminal, damit lange oder breite Konsolenausgaben sauber lesbar bleiben. Bei Explorer-Neustart und winget-Update vorher prüfen, ob offene Arbeiten oder Installer laufen. Sofort-Neustart/Herunterfahren nur gezielt verwenden.",
        "avoid": "Keine Registry-Änderungen auf Verdacht. Erzwungenes Herunterfahren/Neustarten kann ungespeicherte Daten verlieren. winget upgrade --all nicht unbeaufsichtigt auf kritischen Systemen laufen lassen. Schnellzugriffe sind Komfortwerkzeuge, keine Reparaturbefehle.",
    },
    "Erweiterte Wartung": {
        "purpose": "Bündelt optionale Wartungsfunktionen für erfahrene Nutzer. Die Kategorie ist zusätzlich gesperrt und muss im Expertenmodus bewusst über die Menüleiste freigeschaltet werden.",
        "typical": "Erweiterte Datenträgerbereinigung vorbereiten/ausführen, Laufwerke analysieren/optimieren und Ereignisprotokolle vor riskanter Wartung sichern.",
        "order": "Erst sichern und analysieren, dann gezielt bereinigen oder optimieren. Ereignisprotokolle vor jeder späteren Löschaktion exportieren.",
        "avoid": "Nicht als tägliche Standardpflege verwenden. Nicht während Windows-Updates, Installationen oder produktiver Arbeit starten. Ereignisprotokolle nur nach Backup und bewusster Bestätigungsphrase leeren.",
    },
    "Systemwerkzeuge": {
        "purpose": "Öffnet native Windows-Verwaltungskonsolen für Geräte, Datenträger, Dienste und geplante Aufgaben.",
        "typical": "Treiberstatus prüfen, Laufwerksbuchstaben setzen, Dienststatus ansehen, Autostart-/Wartungsaufgaben untersuchen.",
        "order": "Erst anschauen und dokumentieren. Änderungen an Diensten, Partitionen oder Aufgaben nur gezielt und nachvollziehbar machen.",
        "avoid": "Keine Dienste blind deaktivieren, keine Partitionen formatieren/löschen und keine Aufgaben entfernen, deren Zweck unklar ist.",
    },
}


COMMAND_GUIDES: dict[str, dict[str, str]] = {
    "dism_checkhealth": {
        "result": "Wenn keine Beschädigung gemeldet wird, ist das nur ein Schnellbefund. Bei weiterem Verdacht kann ScanHealth folgen.",
        "not_use": "Nicht als Reparatur verstehen. Der Befehl prüft nur eine bereits bekannte Beschädigungsmarkierung.",
        "next": "Bei Auffälligkeiten DISM gründliche Prüfung oder direkt RestoreHealth starten.",
    },
    "dism_scanhealth": {
        "result": "Findet der Scan Beschädigungen, ist RestoreHealth der nächste Reparaturschritt.",
        "not_use": "Nicht abbrechen, nur weil einige Minuten scheinbar wenig passiert. DISM kann längere Zeit bei Prozentwerten stehen bleiben.",
        "next": "Danach DISM /RestoreHealth und anschließend SFC /scannow.",
    },
    "dism_restorehealth": {
        "result": "Exitcode 0 bedeutet: DISM hat den Vorgang ohne Prozessfehler beendet. Fachlich zählt zusätzlich die Textausgabe.",
        "not_use": "Bei fehlender Internetverbindung oder beschädigter Reparaturquelle kann der Befehl scheitern. Dann nicht endlos wiederholen.",
        "next": "Nach erfolgreichem Lauf SFC /scannow starten und Windows neu starten.",
    },
    "sfc_verifyonly": {
        "result": "Meldet SFC Integritätsverletzungen, wurden Fehler gefunden, aber noch nicht repariert.",
        "not_use": "Nicht geeignet, wenn du bereits reparieren willst. Dann scannow verwenden.",
        "next": "Bei Fehlern erst DISM /RestoreHealth, dann SFC /scannow.",
    },
    "sfc_scannow": {
        "result": "SFC kann melden, dass keine Fehler gefunden wurden, Fehler repariert wurden oder einige Dateien nicht repariert werden konnten.",
        "not_use": "Nicht während großer Windows-Updates oder unmittelbar während Installationen starten.",
        "next": "Wenn nicht alles repariert wurde: DISM /RestoreHealth, Neustart, SFC erneut starten.",
    },
    "standard_repair_sequence": {
        "result": "Die Sequenz repariert zuerst die Quelle für Systemdateien und danach die Systemdateien selbst.",
        "not_use": "Nicht als tägliche Wartung verwenden. Das ist eine Reparaturkette für konkrete Fehlerbilder.",
        "next": "Danach neu starten, Zuverlässigkeitsverlauf prüfen und bei Bedarf gezielte Update-/Treiberdiagnose durchführen.",
    },
    "component_analyze": {
        "result": "Die Ausgabe zeigt, ob eine Komponentenstore-Bereinigung empfohlen wird.",
        "not_use": "Nicht mit einer Reparatur verwechseln. Es wird nur analysiert.",
        "next": "Falls sinnvoll: StartComponentCleanup. ResetBase nur auf stabilen Systemen.",
    },
    "component_cleanup": {
        "result": "Alte, nicht mehr benötigte Komponentenstände werden bereinigt.",
        "not_use": "Nicht während Windows Update läuft. Vorher Update-Installationen abschließen.",
        "next": "Nach Abschluss Speicherplatz prüfen. Bei stabilen Systemen kann optional ResetBase diskutiert werden.",
    },
    "component_cleanup_resetbase": {
        "result": "Windows entfernt alte Komponentenstände endgültiger. Rollback einzelner älterer Updates wird eingeschränkt.",
        "not_use": "Nicht auf frisch instabilen Systemen, nicht vor Fehleranalyse, nicht wenn du Updates eventuell deinstallieren musst.",
        "next": "Nur nach Backup und wenn das System stabil läuft.",
    },
    "chkdsk_scan": {
        "result": "Findet der Online-Scan Fehler, kann Windows eine Reparatur beim Neustart empfehlen.",
        "not_use": "Nicht ausreichend, wenn Windows bereits klar Dateisystemreparatur beim Neustart verlangt.",
        "next": "Bei Fehlern chkdsk C: /f planen und vorher offene Arbeiten schließen.",
    },
    "chkdsk_f_terminal": {
        "result": "Auf dem Systemlaufwerk plant Windows die Reparatur meist für den nächsten Neustart.",
        "not_use": "Nicht ohne Backup, wenn wichtige Daten bereits auffällig beschädigt wirken.",
        "next": "Neustarten, Laufwerksprüfung durchlaufen lassen, danach Ereignisanzeige prüfen.",
    },
    "chkdsk_r_terminal": {
        "result": "Prüft Dateisystem und lesbare Bereiche. Auf HDDs kann das sehr lange dauern.",
        "not_use": "Auf sterbenden Datenträgern kann starke Last riskant sein. Erst Daten sichern, wenn der Verdacht auf Hardwaredefekt besteht.",
        "next": "SMART-/Herstellertool prüfen und bei Fehlern Datenträger ersetzen.",
    },
    "update_reset": {
        "result": "Windows legt Update-Cacheordner neu an. Alte Downloadreste werden nicht mehr verwendet.",
        "not_use": "Nicht während ein Update gerade aktiv installiert wird.",
        "next": "Neu starten, Windows Update öffnen und erneut suchen lassen.",
    },
    "update_repair_sequence": {
        "result": "Kombiniert Cache-Reset, Komponentenreparatur und Systemdateiprüfung.",
        "not_use": "Nicht als erster Schritt bei kleinen Update-Verzögerungen. Erst einfache Neustarts abwarten und Windows Update danach erneut prüfen.",
        "next": "Nach Abschluss neu starten und Windows Update erneut ausführen.",
    },
    "flush_dns": {
        "result": "Lokale DNS-Zwischenspeicher werden gelöscht. Neue Namensauflösungen werden frisch angefragt.",
        "not_use": "Hilft nicht bei echter Router-, Provider- oder WLAN-Störung.",
        "next": "Falls es nicht reicht: ipconfig /all prüfen, Router/DNS/VPN untersuchen.",
    },
    "renew_ip": {
        "result": "Der Rechner gibt die aktuelle DHCP-Adresse frei und fordert eine neue an.",
        "not_use": "Nicht bei statisch manuell konfigurierten IP-Setups ohne vorherige Dokumentation.",
        "next": "Danach ipconfig /all prüfen: IP, Gateway und DNS müssen plausibel sein.",
    },
    "winsock_reset": {
        "result": "Der Winsock-Katalog wird zurückgesetzt. Manche Netzwerkfilter/VPN-Stacks müssen danach neu initialisiert werden.",
        "not_use": "In Firmenumgebungen/VPN-Setups nur gezielt, weil Filtertreiber/Clients betroffen sein können.",
        "next": "Unbedingt neu starten.",
    },
    "tcpip_reset": {
        "result": "TCP/IP-Parameter werden auf Windows-Standardwerte zurückgesetzt.",
        "not_use": "Nicht ohne Dokumentation, wenn spezielle statische Adaptereinstellungen aktiv sind.",
        "next": "Neu starten, Adapterdaten prüfen, gegebenenfalls statische Einstellungen wieder eintragen.",
    },
    "network_full_reset": {
        "result": "Kombiniert DNS-Flush, Winsock-Reset und TCP/IP-Reset.",
        "not_use": "Nicht als erster Schritt bei einem simplen WLAN-Aussetzer. Erst Verbindung/Router prüfen.",
        "next": "Neu starten und Verbindung testen.",
    },
    "winhttp_proxy_reset": {
        "result": "Der WinHTTP-Proxy wird gelöscht. Windows Update und Dienste verwenden dann keinen alten Dienst-Proxy mehr.",
        "not_use": "Nicht in Netzwerken mit absichtlich gesetztem Unternehmensproxy ohne Rücksprache.",
        "next": "Windows Update/Store erneut testen.",
    },
    "store_wsreset": {
        "result": "Der Store-Cache wird geleert und der Store startet meist anschließend neu.",
        "not_use": "Hilft nicht bei tief beschädigten App-Paketen oder Kontoproblemen.",
        "next": "Wenn das nicht reicht: Store-App per PowerShell zurücksetzen.",
    },
    "store_reset_package": {
        "result": "Setzt das Store-App-Paket zurück, ohne alle Windows-Apps anzufassen.",
        "not_use": "Nicht nötig, wenn nur ein Download gerade hängt und ein Neustart reicht.",
        "next": "Store starten, App-Updates erneut suchen.",
    },
    "apps_register_all": {
        "result": "Registriert AppX-Manifestdateien für alle Benutzer erneut. Es können viele Meldungen erscheinen; nicht jede Meldung ist kritisch.",
        "not_use": "Nicht als Standardpflege. Bei stark beschädigten Profilen kann das Symptome überdecken, aber nicht die Ursache beheben.",
        "next": "Danach abmelden/neustarten und betroffene Apps testen.",
    },
    "bootrec_classic": {
        "result": "Diese Befehle sind nur dokumentiert/kopierbar. Sie reparieren MBR/Bootsektor/BCD-Suche in der Wiederherstellungsumgebung.",
        "not_use": "Nicht blind bei UEFI, BitLocker, Dual-Boot oder unbekannter Partitionslage ausführen.",
        "next": "Erst in WinRE Laufwerksbuchstaben und Bootmodus klären.",
    },
    "bcdboot_uefi": {
        "result": "Schreibt Windows-Startdateien für UEFI neu. Der richtige Zielpfad ist entscheidend.",
        "not_use": "Nicht verwenden, wenn die EFI-Partition oder Windows-Partition nicht eindeutig ist.",
        "next": "In WinRE Partitionen mit diskpart prüfen, dann gezielt ausführen.",
    },
    "advanced_startup": {
        "result": "Windows startet in die erweiterten Startoptionen mit Toolkit Pro, Starteinstellungen und Wiederherstellungswerkzeugen.",
        "not_use": "Nicht starten, wenn gerade ungesicherte Arbeiten offen sind.",
        "next": "Dort Startreparatur, Systemwiederherstellung oder Eingabeaufforderung gezielt wählen.",
    },
    "quick_safe_mode": {
        "result": "Öffnet zuerst eine Anleitung. Erst nach Bestätigung startet Windows zu den erweiterten Startoptionen neu. Dort wird der abgesicherte Modus ausgewählt.",
        "not_use": "Vorher offene Arbeiten speichern. Für die Anmeldung brauchst du dein Kontokennwort statt PIN; bei Geräteverschlüsselung den BitLocker-Wiederherstellungsschlüssel bereithalten.",
        "next": "Problembehandlung → Erweiterte Optionen → Starteinstellungen → Neu starten. 4/F4: abgesicherter Modus; 5/F5: mit Netzwerktreibern. Nach der Prüfung Windows normal neu starten.",
    },
    "rstrui": {
        "result": "Öffnet die Systemwiederherstellung. Änderungen werden erst nach Auswahl eines Wiederherstellungspunkts durchgeführt.",
        "not_use": "Nicht geeignet, wenn Wiederherstellungspunkte deaktiviert sind oder persönliche Dateien das Problem sind.",
        "next": "Passenden Punkt vor Treiber-/Updateproblem wählen.",
    },
    "windows_repair_install": {
        "result": 'Das Öffnen der Einstellungen führt noch keine Reparatur aus. Die Option benötigt Windows 11 ab 22H2 mit dem optionalen Update vom Februar 2024 oder neuer. Auf durch Firma oder Schule verwalteten Geräten kann sie fehlen; unter Windows 10 gibt es sie nicht.',
        "not_use": 'Vorher wichtige Dateien sichern und offene Arbeiten speichern. Während der Installation Stromversorgung und Internetverbindung beibehalten. „Diesen PC zurücksetzen“ ist eine andere Funktion und entfernt Apps. Diese Anleitung hilft nicht, wenn Windows nicht mehr startet.',
        "next": '1. „Wiederherstellung öffnen“ wählen. 2. Bei „Probleme mithilfe von Windows Update beheben“ auf „Jetzt neu installieren“ klicken. 3. Die Neustartoption prüfen und erst dann mit „OK“ bestätigen. Windows lädt die Reparaturdateien über Windows Update. Anschließend neu starten und das ursprüngliche Problem prüfen.',
    },
    "system_protection": {
        "result": "Öffnet den Windows-Dialog Computerschutz. Dort können Systemschutz, Speicherplatz, Wiederherstellungspunkte und Systemwiederherstellung verwaltet werden.",
        "not_use": "Nicht verwechseln mit einer automatischen Reparatur. Änderungen im geöffneten Windows-Dialog wirken erst nach bewusster Auswahl.",
        "next": "Systemschutz prüfen und bei Bedarf manuell einen Wiederherstellungspunkt erstellen. Klassischer Alternativaufruf: sysdm.cpl ,4.",
    },
    "system_reset": {
        "result": "Öffnet den Windows-Zurücksetzen-Dialog. Das ist eine größere Reparaturstufe.",
        "not_use": "Nicht ohne vollständige Datensicherung und Prüfung der gewählten Optionen.",
        "next": "Vorher Diagnosepaket, Backup und Liste wichtiger Programme erstellen.",
    },
    "plain_restart": {
        "result": "Windows startet sofort neu.",
        "not_use": "Nicht starten, wenn noch Dateien offen sind oder Prozesse laufen, die sauber beendet werden müssen.",
        "next": "Nach dem Neustart den zuvor reparierten Bereich erneut testen.",
    },
    "reliability_monitor": {
        "result": "Zeigt Fehler in einer Zeitachse. Die zeitliche Nähe zu einem Absturz ist oft wichtiger als die bloße Fehlermenge.",
        "not_use": "Nicht jeden Eintrag überbewerten. Auch funktionierende Systeme protokollieren Warnungen.",
        "next": "Auffällige Zeitpunkte mit Ereignisanzeige und installierten Updates/Treibern vergleichen.",
    },
    "eventviewer": {
        "result": "Öffnet die zentrale Protokollansicht. Kritisch sind wiederkehrende Fehler mit passendem Zeitpunkt und Quelle.",
        "not_use": "Nicht wahllos nach jedem roten Symbol reparieren. Kontext zählt.",
        "next": "Fehlerquelle, Ereignis-ID und Uhrzeit notieren.",
    },
    "systeminfo": {
        "result": "Gibt Basisdaten aus: Windows-Build, BIOS, Hotfixes, Bootzeit, Systemtyp.",
        "not_use": "Enthält Systemnamen und technische Details; beim Weitergeben prüfen.",
        "next": "Für Support oder Vergleich in Diagnosepaket übernehmen.",
    },
    "driverquery": {
        "result": "Listet Treiber. Hilfreich, aber ohne weitere Analyse noch keine Ursache.",
        "not_use": "Nicht allein anhand der Liste Treiber löschen.",
        "next": "Bei Bluescreens zusätzlich Zuverlässigkeitsverlauf, Ereignisanzeige und Geräte-Manager prüfen.",
    },
    "memory_diagnostic": {
        "result": "Der eigentliche RAM-Test läuft nach Neustart. Ergebnisse stehen später in der Ereignisanzeige.",
        "not_use": "Nicht während wichtiger Arbeiten starten. Der Test braucht einen Neustart.",
        "next": "Nach dem Test Ereignisanzeige nach MemoryDiagnostics-Results prüfen.",
    },
    "dxdiag": {
        "result": "Öffnet die DirectX-Diagnose mit System-, Anzeige-, Sound- und Eingabedaten.",
        "not_use": "Beim Speichern oder Weitergeben der Ausgabe persönliche Systemdetails prüfen.",
        "next": "Bei Grafik-/Audio-Problemen Treiberstand, Fehlerhinweise und Anzeige-/Sound-Tabs prüfen.",
    },
    "performance_monitor": {
        "result": "Öffnet die Windows-Leistungsüberwachung für CPU-, RAM-, Datenträger-, Netzwerk- und Prozessindikatoren.",
        "not_use": "Nicht mit einem Stresstest verwechseln. Der Eintrag beobachtet Werte, belastet das System aber nicht bewusst.",
        "next": "Bei Auffälligkeiten gezielt Leistungsindikatoren beobachten und später mit 1.5-Diagnosefunktionen auswerten.",
    },
    "resource_monitor": {
        "result": "Öffnet den Ressourcenmonitor mit Detailansichten für CPU, Arbeitsspeicher, Datenträger und Netzwerk.",
        "not_use": "Nicht als Reparatur oder Stresstest verstehen. Der Eintrag beobachtet nur.",
        "next": "Bei hoher Last die betroffenen Prozesse, Datenträgerwarteschlangen oder Netzwerkverbindungen genauer prüfen.",
    },
    "system_diagnostics_report": {
        "result": "Startet perfmon /report und erstellt einen Windows-Systemdiagnosebericht mit Basisprüfungen und Warnungen.",
        "not_use": "Nicht während Installationen oder Updates starten, wenn die Messergebnisse dadurch verfälscht würden.",
        "next": "Warnungen und Fehler im Bericht prüfen und danach gezielt passende Diagnosepunkte öffnen.",
    },
    "dxdiag_report": {
        "result": "Speichert einen DirectX-Diagnosebericht als TXT-Datei im Sioni-Diagnoseordner.",
        "not_use": "Bericht nicht ungeprüft weitergeben; er enthält System-, Treiber- und Gerätedetails.",
        "next": "Bei Grafik-/Audio-/DirectX-Problemen Bericht prüfen oder gezielt an Support weitergeben.",
    },
    "event_log_analysis": {
        "result": "Öffnet die Windows-Fehleranalyse als In-App-Modul mit Hintergrundlauf, Fortschrittsbalken, Tabellen und TXT-/JSON-Bericht.",
        "next": "Zeitpunkte der gefundenen Ereignisse mit dem Fehlerbild vergleichen, Geräte-/Treibercheck prüfen und bei Häufungen gezielt Treiber, Datenträger, Windows Update oder Hardware untersuchen.",
        "not_use": "Nicht als endgültige Defektdiagnose verstehen. Einzelne Ereignisse können harmlos sein; wichtig sind Muster und Häufungen.",
    },
    "device_driver_check": {
        "result": "Öffnet den Geräte- & Treibercheck als In-App-Modul mit Hintergrundlauf, Fortschrittsbalken, verständlicher Auswertung und TXT-/JSON-Bericht.",
        "not_use": "Nicht als automatische Treiberreparatur verstehen. Der Check liest nur aus und installiert, entfernt oder aktualisiert keine Treiber.",
        "next": "Auffällige Geräte im Geräte-Manager prüfen, Treiberquelle kontrollieren und Änderungen nur gezielt über Hersteller-/Windows-Wege durchführen.",
    },
    "hardware_suspicion_preview": {
        "result": "Öffnet das In-App-Modul Hardware-Stabilitätscheck mit Fortschritt, Abbruch, Live-Monitor, Statuskarten, Gesamtbewertung, Begründungen, Empfehlungen und Berichtsexport.",
        "not_use": "Nicht als endgültige Defekt-Diagnose verstehen. Der Test ist eine vorsichtige Verdachtsrichtung und ersetzt keinen vollständigen Memtest, keinen echten VRAM-Test und keine Werkstattdiagnose.",
        "next": "Bei hohem Verdacht gezielt mit längeren Tests, Herstellerdiagnosen, Treiberprüfung, Temperatur-/Netzteilanalyse oder Hardwaretausch gegenprüfen.",
    },
    "ipconfig_all": {
        "result": "Zeigt IP, Gateway, DNS, DHCP und Adapterdaten. Falsche DNS-/Gateway-Werte fallen hier schnell auf.",
        "not_use": "Beim Teilen der Ausgabe öffentliche IPs, interne Struktur und Gerätenamen beachten.",
        "next": "Bei fehlendem Gateway/DNS Router, DHCP oder Adapterkonfiguration prüfen.",
    },
    "device_manager": {
        "result": "Zeigt Gerätefehler, deaktivierte Geräte und Treiberstatus.",
        "not_use": "Nicht blind Geräte deinstallieren, besonders nicht Speichercontroller, Netzwerkadapter oder Sicherheitsgeräte.",
        "next": "Fehlercode notieren, Treiberquelle prüfen, gegebenenfalls Treiber sauber neu installieren.",
    },
    "disk_management": {
        "result": "Zeigt Laufwerksbuchstaben, Partitionen, Offline-Datenträger und Dateisystemstatus.",
        "not_use": "Keine Partition löschen/formatieren, solange Daten noch gebraucht werden.",
        "next": "Bei fehlendem Laufwerksbuchstaben gezielt Buchstaben zuweisen; bei RAW/Offline erst Datenlage klären.",
    },
    "services_console": {
        "result": "Zeigt Dienststatus und Starttyp. Gut für Update-, Drucker-, Netzwerk- und Sicherheitsdienste.",
        "not_use": "Dienste nicht pauschal deaktivieren. Abhängigkeiten können Windows-Funktionen brechen.",
        "next": "Dienstnamen, Fehlercode und Abhängigkeiten prüfen.",
    },
    "task_scheduler": {
        "result": "Zeigt geplante Aufgaben und deren letzte Ausführung.",
        "not_use": "Keine unbekannten System-/Herstelleraufgaben löschen.",
        "next": "Auffällige Aufgaben deaktiviert testen statt sofort löschen.",
    },
    "windows_update_interactive_scan": {
        "result": "Öffnet die Windows-Update-Seite über den dokumentierten ms-settings-URI und versucht zusätzlich, eine Update-Suche anzustoßen. Ob und wann Windows die Suche sichtbar startet, entscheidet der Windows Update Client.",
        "not_use": "Nicht mehrfach hintereinander starten, wenn Windows Update bereits sucht oder gerade installiert. Der UsoClient-Aufruf ist ein praxisnaher Schnellstart, aber keine stabile, ausführlich dokumentierte öffentliche Microsoft-Schnittstelle.",
        "next": "In den Windows-Einstellungen den angezeigten Update-Status prüfen. Bei Fehlern erst Update-Dienste, Cache, Neustartstatus und DISM/SFC-Kontext gezielt untersuchen.",
    },
    "powercfg_batteryreport": {
        "result": "Erzeugt einen lokalen HTML-Bericht mit Akkukapazität, Ladezyklen und Verlauf, soweit Windows diese Daten bereitstellt.",
        "not_use": "Nicht als Reparatur verstehen. Der Bericht diagnostiziert nur und ersetzt keinen Hardwaretest des Akkus.",
        "next": "Bericht öffnen, Designkapazität mit voller Ladekapazität vergleichen und bei starkem Verschleiß Akku/Netzteil prüfen.",
    },
    "powercfg_energy": {
        "result": "Erzeugt einen Energiebericht mit Warnungen zu Energiesparzuständen, Treibern, Geräten und Konfiguration.",
        "not_use": "Nicht jede Warnung ist kritisch. Viele Hinweise sind auf Desktop-PCs oder Spezialhardware normal.",
        "next": "Bericht öffnen und wiederkehrende Treiber-, USB-, Display- oder Standby-Hinweise gezielt prüfen.",
    },
    "powercfg_sleepstudy": {
        "result": "Erzeugt, sofern unterstützt, einen Sleep-Study-Bericht zu Modern Standby, Entladung und Aktivitätsphasen.",
        "not_use": "Nicht auf Systemen erwarten, die Modern Standby/S0 nicht unterstützen.",
        "next": "Bei hoher Entladung im Standby auffällige Geräte, Treiber oder Hintergrundaktivitäten prüfen.",
    },
    "powercfg_sleepstates": {
        "result": "Zeigt, welche Energiesparzustände Windows und Firmware anbieten oder blockieren.",
        "not_use": "Nicht als Fehler werten, wenn bestimmte Zustände hardware- oder firmwarebedingt nicht verfügbar sind.",
        "next": "Bei fehlendem Standby BIOS/UEFI, Chipsatztreiber und Windows-Energieoptionen prüfen.",
    },
    "powercfg_lastwake": {
        "result": "Zeigt, welches Gerät oder Ereignis den letzten Aufweckvorgang ausgelöst hat, wenn Windows dies protokolliert hat.",
        "not_use": "Nicht verwertbar, wenn Windows keinen Aufwecker gespeichert hat oder das System manuell gestartet wurde.",
        "next": "Bei auffälligem Gerät Aufweckberechtigung und Geräte-Manager prüfen.",
    },
    "powercfg_waketimers": {
        "result": "Listet aktive Wecktimer, die Windows aus dem Energiesparzustand holen können.",
        "not_use": "Nicht pauschal deaktivieren; Backup-, Update- oder Wartungsaufgaben können bewusst Wecktimer nutzen.",
        "next": "Auffällige Timer über Aufgabenplanung oder Energieoptionen gezielt prüfen.",
    },
    "powercfg_requests": {
        "result": "Zeigt Prozesse, Treiber oder Geräte, die Ruhezustand, Bildschirmabschaltung oder Energiesparen verhindern.",
        "not_use": "Nicht sofort mit Overrides arbeiten. Erst prüfen, ob der Prozess gerade berechtigt aktiv ist.",
        "next": "Verursachenden Prozess beenden, konfigurieren oder Treiber aktualisieren.",
    },
    "powercfg_wake_armed": {
        "result": "Zeigt Geräte, die den Rechner aus dem Energiesparzustand aufwecken dürfen.",
        "not_use": "Nicht alle Aufweckrechte blind entfernen; Tastatur/Maus oder Netzwerk-Wake können gewünscht sein.",
        "next": "Aufweckrechte im Geräte-Manager gezielt anpassen.",
    },
    "powercfg_current_scheme": {
        "result": "Zeigt den aktuell aktiven Energiesparplan und dessen GUID.",
        "not_use": "Nicht mit einem Reparaturschritt verwechseln; es ist reine Anzeige.",
        "next": "Bei Leistungs- oder Standby-Problemen Plan, erweiterte Energieoptionen und Herstellerprofile vergleichen.",
    },
    "quick_graphics_reset": {
        "result": "Löst die Windows-Systemfunktion Win+Ctrl+Shift+B aus. Der Bildschirm kann kurz flackern oder schwarz werden.",
        "not_use": "Nicht mit einer Treiberneuinstallation verwechseln und nicht während einer laufenden Grafiktreiber-/Firmwareinstallation verwenden.",
        "next": "Wenn die Darstellung danach wieder stabil ist, Grafiktreiberereignisse und Treiberstand beobachten; bei Wiederholung Geräte- & Treibercheck nutzen.",
    },
    "quick_audio_restart": {
        "result": "Startet den Windows-Audiodienst neu; die Tonausgabe wird dabei kurz unterbrochen.",
        "not_use": "Nicht als Ersatz für eine Treiberdiagnose verwenden, wenn der Audiodienst wiederholt ausfällt.",
        "next": "Wenn der Ton nicht zurückkommt, Ausgabegerät, Geräte-Manager und Ereignisanzeige prüfen.",
    },
    "quick_print_spooler_restart": {
        "result": "Startet die Windows-Druckwarteschlange neu, ohne vorhandene Druckaufträge zu löschen.",
        "not_use": "Nicht mit dem Löschen der Druckwarteschlange verwechseln; blockierte Einzeljobs bleiben erhalten.",
        "next": "Wenn ein einzelner Auftrag weiter hängt, Druckerwarteschlange öffnen und den betroffenen Auftrag gezielt entfernen.",
    },
    "quick_time_resync": {
        "result": "Startet den Windows-Zeitdienst bei Bedarf und stößt eine erneute Synchronisierung mit der konfigurierten Zeitquelle an.",
        "not_use": "Ändert bewusst keine Zeitserver-, Domänen- oder Gruppenrichtlinienkonfiguration.",
        "next": "Bei erneut falscher Uhrzeit Zeitquelle, W32Time-Konfiguration, CMOS/UEFI-Uhr und Domänenrichtlinien prüfen.",
    },
    "quick_hardware_rescan": {
        "result": "Lässt Windows erneut nach Plug-and-Play-Hardwareänderungen suchen.",
        "not_use": "Ersetzt keine Treiberinstallation und behebt keine physisch defekte oder nicht versorgte Hardware.",
        "next": "Wenn das Gerät weiter fehlt, Geräte-Manager und Geräte- & Treibercheck öffnen.",
    },
    "quick_clipboard_clear": {
        "result": "Leert den aktuell aktiven Inhalt der Windows-Zwischenablage.",
        "not_use": "Der Verlauf unter Win+V wird nicht gelöscht; diese Funktion ist kein Datenschutz-Wipe für die gesamte Zwischenablagehistorie.",
        "next": "Wenn Copy/Paste weiterhin hängt, betroffene Anwendung oder Explorer neu starten und den Fehler eingrenzen.",
    },
    "quick_network_adapters_restart": {
        "result": "Startet alle aktuell aktiven physischen Netzwerkadapter neu; die Verbindung wird dabei kurz unterbrochen.",
        "not_use": "Nicht während Remote-Sitzungen, Downloads, VPN-Arbeiten oder anderer laufender Netzwerkübertragungen verwenden.",
        "next": "Wenn die Verbindung danach weiter ausfällt, IP-/DNS-Daten, Treiber und Ereignisanzeige prüfen.",
    },
    "quick_search_service_restart": {
        "result": "Startet den Windows-Suchdienst WSearch neu, ohne den vorhandenen Suchindex zu löschen.",
        "not_use": "Nicht mit einem Neuaufbau des Suchindex verwechseln; diese Soforthilfe startet nur den Dienst neu.",
        "next": "Wenn die Suche weiter hängt, Indizierungsoptionen und relevante Windows-Ereignisse prüfen.",
    },
    "quick_update_services_restart": {
        "result": "Startet nur Windows Update und BITS neu; Update-Cacheordner und Update-Daten bleiben unverändert.",
        "not_use": "Nicht während einer aktiven Updateinstallation oder laufenden BITS-Übertragung verwenden.",
        "next": "Wenn Windows Update weiter hängt, zuerst erneut testen und erst danach den vollständigen Update-Reset verwenden.",
    },
    "quick_wlan_report": {
        "result": "Erstellt den Windows-Drahtlosnetzwerkbericht als HTML-Datei und öffnet den aktuellen Bericht, wenn er gefunden wird.",
        "not_use": "Der Bericht kann Netzwerk-, Adapter- und Verbindungsdetails enthalten; vor dem Weitergeben prüfen.",
        "next": "Fehlerzeitpunkte, Verbindungsabbrüche und Adapterhinweise im Bericht mit dem tatsächlichen Problemzeitpunkt vergleichen.",
    },
    "quick_display_mode": {
        "result": "Öffnet die Windows-Auswahl für den Mehrbildschirm-/Projektionsmodus.",
        "not_use": "Sioni erzwingt keinen Modus; die eigentliche Auswahl erfolgt bewusst im Windows-Dialog.",
        "next": "Gewünschten Modus auswählen und anschließend prüfen, ob alle Bildschirme korrekt erkannt und angeordnet sind.",
    },
    "quick_wlan_status": {
        "result": "Zeigt aktuelle WLAN-Verbindungsdaten wie SSID, Signal, Kanal und Übertragungsrate.",
        "not_use": "Die Anzeige ändert keine WLAN-Profile oder Adaptereinstellungen.",
        "next": "Bei schwachem Signal Kanal, Access Point, Standort und Treiberinformationen vergleichen.",
    },
    "quick_wlan_driver_info": {
        "result": "Zeigt Treiber- und Fähigkeitsinformationen des WLAN-Adapters.",
        "not_use": "Es wird kein Treiber installiert, aktualisiert oder entfernt.",
        "next": "Treiberstand und unterstützte Funkstandards mit Gerätehersteller und Routerkonfiguration vergleichen.",
    },
    "quick_dns_register": {
        "result": "Stößt die dynamische DNS-Registrierung des Rechners erneut an.",
        "not_use": "Kein Ersatz für DNS-Flush, DHCP-Renew oder eine Korrektur falscher DNS-Server.",
        "next": "Namensauflösung erneut testen und bei Bedarf DNS-Server, Domänenstatus und Ereignisanzeige prüfen.",
    },
    "quick_winhttp_proxy_show": {
        "result": "Zeigt die aktuell konfigurierte WinHTTP-Proxyeinstellung an.",
        "not_use": "Reine Anzeige; der Proxy wird nicht zurückgesetzt oder verändert.",
        "next": "Bei unerwartetem Proxy gezielt prüfen, ob Richtlinie, Firmenumgebung oder Software die Konfiguration setzt.",
    },
    "quick_route_table": {
        "result": "Zeigt aktive IPv4-/IPv6-Routen und Schnittstellen an.",
        "not_use": "Es werden keine Routen hinzugefügt, gelöscht oder geändert.",
        "next": "Standardroute, Metriken und VPN-/Adapterrouten mit dem erwarteten Netzwerkweg vergleichen.",
    },
    "quick_arp_table": {
        "result": "Zeigt den aktuellen ARP-Cache mit lokalen IPv4-Zuordnungen an.",
        "not_use": "Die ARP-Tabelle wird nicht geleert oder manipuliert.",
        "next": "Auffällige IP-/MAC-Zuordnungen mit Router, DHCP-Leases und bekannten Geräten vergleichen.",
    },
    "quick_net_connections": {
        "result": "Zeigt aktive und lauschende TCP/UDP-Endpunkte samt Prozess-IDs.",
        "not_use": "Es werden keine Verbindungen getrennt und keine Prozesse beendet.",
        "next": "Unbekannte PIDs im Task-Manager oder mit weiterer Prozessdiagnose zuordnen.",
    },
    "quick_sound_panel": {
        "result": "Öffnet die klassische Windows-Verwaltung für Wiedergabe- und Aufnahmegeräte.",
        "not_use": "Sioni selbst ändert beim Öffnen keine Audioeinstellungen.",
        "next": "Standardgerät, Pegel, Eigenschaften und deaktivierte Geräte gezielt prüfen.",
    },
    "quick_network_panel": {
        "result": "Öffnet die klassische Windows-Ansicht der Netzwerkadapter.",
        "not_use": "Sioni selbst aktiviert, deaktiviert oder konfiguriert beim Öffnen keinen Adapter.",
        "next": "Adapterstatus und Eigenschaften prüfen; Änderungen nur bewusst und gezielt vornehmen.",
    },
    "quick_calc": {
        "result": "Öffnet den Windows-Rechner.",
        "not_use": "Nicht relevant für Reparaturen; reiner Komfort-Schnellzugriff.",
        "next": "Keine Folgeaktion nötig.",
    },
    "quick_notepad": {
        "result": "Öffnet den Editor für Notizen, Befehlsausgaben oder kurze Zwischenspeicher.",
        "not_use": "Nicht für vertrauliche Passwörter oder sensible Protokolle ohne Schutz verwenden.",
        "next": "Bei Supportfällen wichtige Fehlercodes oder Zeitpunkte notieren.",
    },
    "quick_winver": {
        "result": "Öffnet die Windows-Versionsanzeige.",
        "not_use": "Nicht mit vollständiger Build-/Updateanalyse verwechseln.",
        "next": "Buildnummer mit Updateverlauf oder Supporthinweisen abgleichen.",
    },
    "quick_taskmgr": {
        "result": "Öffnet den Task-Manager.",
        "not_use": "Keine unbekannten Systemprozesse blind beenden.",
        "next": "CPU/RAM/Datenträgerlast und Autostart prüfen.",
    },
    "quick_regedit": {
        "result": "Öffnet den Registrierungs-Editor.",
        "not_use": "Nicht ohne Sicherung und genaue Anleitung Änderungen vornehmen.",
        "next": "Vor Änderungen Schlüssel exportieren und Eingriffe dokumentieren.",
    },
    "quick_restart_explorer": {
        "result": "Startet den Windows-Explorer-Prozess neu; Taskleiste und Explorerfenster können kurz verschwinden.",
        "not_use": "Nicht während Dateioperationen, Kopiervorgängen oder ungespeicherten Explorer-Aktionen starten.",
        "next": "Wenn Taskleiste/Explorer danach stabil sind, war es wahrscheinlich ein Shell-Hänger.",
    },
    "quick_shutdown_force": {
        "result": "Erzwingt ein sofortiges Herunterfahren über Windows.",
        "not_use": "Nicht verwenden, wenn ungespeicherte Daten offen sind. Programme bekommen kaum Zeit zum sauberen Beenden.",
        "next": "Nur als bewusste Notfallaktion einsetzen.",
    },
    "quick_restart_force": {
        "result": "Erzwingt einen sofortigen Neustart über Windows.",
        "not_use": "Nicht verwenden, wenn Installationen, Updates oder ungespeicherte Arbeiten laufen.",
        "next": "Nach Neustart prüfen, ob der vorherige Hänger behoben ist.",
    },
    "quick_cleanmgr": {
        "result": "Öffnet die klassische Windows-Datenträgerbereinigung.",
        "not_use": "Nicht blind Systemdateien oder alte Update-Reste löschen, wenn ein Rollback noch benötigt wird.",
        "next": "Nur bewusst ausgewählte Kategorien bereinigen und danach freien Speicher prüfen.",
    },
    "screenshot_10s": {
        "result": "Startet das Snipping Tool mit Verzögerung, damit Menüs oder Fehlerfenster noch sichtbar gemacht werden können.",
        "not_use": "Nicht für sensible Inhalte verwenden, wenn der Screenshot weitergegeben werden soll.",
        "next": "Screenshot prüfen und sensible Daten vor Weitergabe schwärzen.",
    },
    "winget_list": {
        "result": "Listet installierte Programme, die winget erkennen kann.",
        "not_use": "Nicht als vollständiges Inventar aller Programme verstehen.",
        "next": "Bei Supportfällen Liste exportieren oder auffällige Versionen gezielt prüfen.",
    },
    "winget_upgrade_all": {
        "result": "Startet verfügbare Updates für winget-verwaltete Pakete. Rückfragen oder Lizenzhinweise können im Terminal erscheinen.",
        "not_use": "Nicht unbeaufsichtigt auf produktiven oder kritischen Systemen laufen lassen.",
        "next": "Nach Abschluss Programme testen und bei Fehlern betroffene Pakete einzeln prüfen.",
    },
    "cleanmgr_sageset": {
        "result": "Öffnet die erweiterte Cleanmgr-Auswahl und speichert die Auswahl als Profil 1313. Es wird noch nichts bereinigt.",
        "not_use": "Nicht mit der eigentlichen Bereinigung verwechseln. Dieser Schritt ist nur die Konfiguration.",
        "next": "Auswahl prüfen und speichern. Danach bei Bedarf Erweiterte Datenträgerbereinigung ausführen starten.",
    },
    "cleanmgr_sagerun": {
        "result": "Führt die mit cleanmgr /sageset:1313 gespeicherte Auswahl aus.",
        "not_use": "Nicht starten, wenn die Auswahl nicht bekannt ist oder gerade Windows-Updates/Installationen laufen.",
        "next": "Nach Abschluss Speicherplatz und betroffene Bereiche prüfen.",
    },
    "optimize_volume_analyze": {
        "result": "Analysiert Volumes über Optimize-Volume, ohne sie zu optimieren. Der Eintrag läuft über den nativen PowerShell-Runner der App, damit PowerShell-Variablen korrekt erhalten bleiben.",
        "not_use": "Nicht als Fehlerbehebung verstehen. Die Analyse liefert nur Hinweise.",
        "next": "Ausgabe prüfen. Optimierung nur starten, wenn sie sinnvoll erscheint.",
    },
    "optimize_volume_auto": {
        "result": "Startet die Windows-gerechte Optimierung erkannter Volumes über Optimize-Volume. Der Eintrag läuft über den nativen PowerShell-Runner der App, damit PowerShell-Variablen korrekt erhalten bleiben.",
        "not_use": "Nicht unnötig oft ausführen und nicht während produktiver Arbeit oder Installationen.",
        "next": "Nach Abschluss Ergebnis prüfen. Bei SSD/HDD-Unterschieden Windows die passende Optimierungsart überlassen.",
    },
    "eventlogs_backup": {
        "result": "Exportiert die Windows-Ereignisprotokolle als EVTX-Dateien in einen Zeitstempelordner unter LOCALAPPDATA. Der Eintrag läuft über den nativen PowerShell-Runner der App, damit PowerShell-Variablen korrekt erhalten bleiben.",
        "not_use": "Nicht mit Löschen verwechseln. Dieser Eintrag sichert nur und bereinigt keine Protokolle.",
        "next": "Exportordner prüfen und bei Support- oder Sicherheitsfällen sicher aufbewahren. Das Leeren ist nur über die separate Expertenfunktion mit zusätzlicher Bestätigungsphrase vorgesehen.",
    },
    "eventlogs_clear_after_backup": {
        "result": "Sichert Ereignisprotokolle zuerst als EVTX-Dateien und leert danach nur erfolgreich exportierte Protokolle.",
        "not_use": "Nicht als normale Wartung verwenden. Nach dem Leeren fehlen alte Protokolldaten für Support, Fehler- und Sicherheitsanalyse.",
        "next": "Exportordner prüfen und sicher aufbewahren. Bei Analysebedarf zuerst mit dem Backup arbeiten.",
    },
    "windows_tools_folder": {
        "result": "Öffnet den Windows-Tools-Ordner mit administrativen und klassischen Systemwerkzeugen.",
        "not_use": "Werkzeuge dort nicht blind starten, wenn deren Wirkung unklar ist.",
        "next": "Gezielt das passende Windows-Werkzeug auswählen.",
    },
    "control_panel_home": {
        "result": "Öffnet die klassische Systemsteuerung.",
        "not_use": "Nicht mit den modernen Windows-Einstellungen verwechseln; manche Punkte liegen inzwischen dort.",
        "next": "Bei älteren Verwaltungsfunktionen gezielt weiter navigieren.",
    },
    "system_information": {
        "result": "Öffnet msinfo32 mit detaillierten System-, Hardware- und Treiberinformationen.",
        "not_use": "Beim Weitergeben Systemnamen, Benutzerpfade und Serien-/Geräteinformationen prüfen.",
        "next": "Systemübersicht oder Problembereich exportieren, wenn Supportdaten benötigt werden.",
    },
    "programs_features": {
        "result": "Öffnet die klassische Programmliste zum Ändern oder Deinstallieren von Desktopprogrammen.",
        "not_use": "Nicht wahllos Programme entfernen; Abhängigkeiten und Lizenzdaten vorher prüfen.",
        "next": "Verdächtige oder problematische Programme gezielt reparieren/deinstallieren.",
    },
    "system_properties_advanced": {
        "result": "Öffnet die erweiterten Systemeinstellungen für Leistung, Benutzerprofile, Starten/Wiederherstellen und Umgebungsvariablen.",
        "not_use": "Nicht ohne Kenntnis Start-/Wiederherstellungsoptionen oder Umgebungsvariablen ändern.",
        "next": "Vor Änderungen aktuellen Zustand dokumentieren.",
    },
}


GLOSSARY: list[tuple[str, str]] = [
    ("Komponentenstore / WinSxS", "Interner Windows-Bestand an Komponenten, aus dem Reparaturen und Updates gespeist werden. DISM arbeitet vor allem hier."),
    ("SFC", "System File Checker. Prüft geschützte Windows-Systemdateien und repariert sie, wenn eine saubere Quelle verfügbar ist."),
    ("DISM", "Deployment Image Servicing and Management. In dieser App relevant für Prüfung und Reparatur des laufenden Windows-Images."),
    ("CHKDSK", "Prüft Dateisystem und Laufwerksstruktur. /f repariert logische Fehler, /r prüft zusätzlich lesbare Bereiche."),
    ("Winsock", "Windows-Schnittstelle für Netzwerkprogramme. Beschädigte Winsock-Ketten können Verbindungsprobleme verursachen."),
    ("TCP/IP-Stack", "Grundlegende Netzwerkprotokolle und lokale Adapter-/Routingkonfiguration von Windows."),
    ("DNS-Cache", "Lokaler Zwischenspeicher für Namen wie sioni.de zu IP-Adressen. Leeren hilft bei falscher Namensauflösung."),
    ("WinHTTP-Proxy", "Proxy-Einstellung für Dienste und Systemkomponenten, nicht identisch mit jedem Browser-Proxy."),
    ("BCD", "Boot Configuration Data. Windows-Startkonfiguration. Fehler hier können den Start verhindern."),
    ("WinRE", "Windows Recovery Environment, die Wiederherstellungsumgebung für Startreparatur, Systemwiederherstellung und Eingabeaufforderung."),
]


RISK_TEXT = {
    "niedrig": "Niedrig: überwiegend Diagnose oder kleine lokale Korrektur. Trotzdem Ausgabe lesen und nicht blind weiterklicken.",
    "mittel": "Mittel: nimmt echte Reparaturen oder Resets vor. Vorher offene Arbeiten speichern; nachher ist oft ein Neustart sinnvoll.",
    "hoch": "Hoch: kann Startverhalten, Datenträger, Rollback-Möglichkeiten oder Wiederherstellung beeinflussen. Nur gezielt nach Backup/Prüfung verwenden.",
}


MODE_TEXT = {
    "capture": "App-Ausgabe: Die App startet den Befehl über QProcess und zeigt die Ausgabe unten im Protokoll an.",
    "terminal": "Terminal/extern: Der Befehl oder das Windows-Werkzeug läuft sichtbar außerhalb der App, damit Rückfragen und GUI-Fenster nicht verdeckt werden.",
    "direct": "Direkt öffnen: Die App öffnet ein Windows-Werkzeug oder eine Windows-Einstellungsseite ohne Konsolenprotokoll. Das ist für reine Schnellzugriffe und native Windows-Dialoge vorgesehen.",
    "copy_only": "Nur Kopieren: Der Befehl ist für Recovery-/Bootsituationen gedacht und wird nicht im laufenden Windows gestartet.",
}


def _p(text: str) -> str:
    return f"<p>{html.escape(text)}</p>"


def _text_items(value: Any) -> list[str]:
    """Return a clean list of text items for HTML rendering.

    Defensive fix: a single string is also iterable in Python. Without this
    guard, entries such as notes=("Text") are rendered character by
    character as bullet points.
    """
    if value is None:
        return []
    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else []
    try:
        result: list[str] = []
        for item in value:
            text = str(item).strip()
            if text:
                result.append(text)
        return result
    except TypeError:
        text = str(value).strip()
        return [text] if text else []


def _li(items: Iterable[str] | str) -> str:
    return "".join(f"<li>{html.escape(item)}</li>" for item in _text_items(items))


def _pre(lines: Iterable[str] | str) -> str:
    return "\n".join(html.escape(line) for line in _text_items(lines))


CATEGORY_TRANSLATION_KEYS: dict[str, str] = {
    "Systemdateien": "system_files",
    "Datenträger": "storage",
    "Windows Update": "windows_update",
    "Netzwerk": "network",
    "Energie & Akku": "power_battery",
    "Store & Apps": "store_apps",
    "Boot & Wiederherstellung": "boot_recovery",
    "Diagnose": "diagnostics",
    "Stabilität & Hardware": "stability_hardware",
    "Soforthilfe": "first_aid",
    "Schnellzugriff & Wartung": "quick_maintenance",
    "Erweiterte Wartung": "advanced_maintenance",
    "Systemwerkzeuge": "system_tools",
}


def _translator_text(translator: Any | None, key: str, default: str, **values: object) -> str:
    try:
        if translator is not None and hasattr(translator, "text"):
            return translator.text(key, default, **values)
    except Exception:
        _note_fallback()
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def category_label(category: str, translator: Any | None = None) -> str:
    slug = CATEGORY_TRANSLATION_KEYS.get(str(category), "")
    if not slug:
        return str(category)
    return _translator_text(translator, f"category.{slug}.name", str(category))


def category_guide_text(category: str, field: str, translator: Any | None = None) -> str:
    guide = CATEGORY_GUIDES.get(str(category), {})
    default = str(guide.get(field, ""))
    slug = CATEGORY_TRANSLATION_KEYS.get(str(category), "")
    if not slug or not field:
        return default
    return _translator_text(translator, f"category.{slug}.{field}", default)


def _guide_for(spec: CommandSpec) -> dict[str, str]:
    return COMMAND_GUIDES.get(spec.id, {})


def command_guide_text(spec: CommandSpec, field: str, translator: Any | None = None) -> str:
    """Return localized command guide text for result/not_use/next.

    The static COMMAND_GUIDES dictionary remains the German fallback/source of
    truth. Locale files can override each guide field without changing command
    definitions or repair logic.
    """
    guide = _guide_for(spec)
    default = str(guide.get(field, ""))
    if not field:
        return default
    return _translator_text(translator, f"command.{spec.id}.guide.{field}", default)


def _compatibility_table(command_id: str, translator: Any | None = None) -> str:
    rows = []
    for os_label, status, note in compatibility_table_rows(command_id, translator):
        rows.append(
            "<tr>"
            f"<td>{html.escape(os_label)}</td>"
            f"<td>{html.escape(status)}</td>"
            f"<td>{html.escape(note)}</td>"
            "</tr>"
        )
    return (
        "<table>"
        "<tr>"
        f"<th>{html.escape(_translator_text(translator, 'manual.table.windows_version', 'Windows-Version'))}</th>"
        f"<th>{html.escape(_translator_text(translator, 'manual.table.status', 'Status'))}</th>"
        f"<th>{html.escape(_translator_text(translator, 'manual.table.note', 'Hinweis'))}</th>"
        "</tr>"
        + "".join(rows)
        + "</table>"
    )


def command_detail_html(spec: CommandSpec, *, compact: bool = False, theme: str = "light", translator: Any | None = None) -> str:
    category = CATEGORY_GUIDES.get(spec.category, {})
    guide = _guide_for(spec)
    category_name = category_label(spec.category, translator)
    notes = [_translator_text(translator, f"command.{spec.id}.notes.{index}", note)
             for index, note in enumerate(_text_items(spec.notes))]
    if not notes:
        notes.append("Keine Zusatzhinweise für diesen Eintrag hinterlegt.")

    risk_text = _translator_text(translator, f"risk.text.{spec.risk}", RISK_TEXT.get(spec.risk, spec.risk))
    mode_text = _translator_text(translator, f"mode.text.{spec.run_mode}", MODE_TEXT.get(spec.run_mode, spec.run_mode))
    admin_text = (_translator_text(translator, "detail.admin_rights_required_text", "Ja, die App fragt bei fehlenden Rechten nach einem UAC-Neustart.") if spec.admin_required else _translator_text(translator, "detail.admin_rights_optional_text", "Nein, der Eintrag kann ohne erhöhte Rechte geöffnet oder ausgeführt werden."))
    risk_label_text = _translator_text(translator, f"risk.label.{spec.risk}", spec.risk)
    mode_label_text = _translator_text(translator, f"mode.label.{spec.run_mode}", spec.run_mode)

    extra_sections = ""
    if not compact:
        extra_sections += f"""
        <h3>{html.escape(_translator_text(translator, "manual.category_context", "Kontext der Kategorie"))}</h3>
        {_p(category_guide_text(spec.category, 'purpose', translator) or _translator_text(translator, 'manual.no_category_context', 'Keine Kategorieerklärung hinterlegt.'))}
        <p><b>{html.escape(_translator_text(translator, "manual.typical_problems", "Typische Fehlerbilder:"))}</b> {html.escape(category_guide_text(spec.category, 'typical', translator) or _translator_text(translator, 'manual.not_stored', 'Nicht hinterlegt.'))}</p>
        <p><b>{html.escape(_translator_text(translator, "manual.recommended_order", "Sinnvolle Reihenfolge:"))}</b> {html.escape(category_guide_text(spec.category, 'order', translator) or _translator_text(translator, 'manual.not_stored', 'Nicht hinterlegt.'))}</p>
        <p><b>{html.escape(_translator_text(translator, "manual.do_not_use_blindly", "Nicht blind verwenden:"))}</b> {html.escape(category_guide_text(spec.category, 'avoid', translator) or _translator_text(translator, 'manual.not_stored', 'Nicht hinterlegt.'))}</p>
        """

    return f"""
    <html>
    <head>
      <style>{_detail_css(theme)}</style>
    </head>
    <body>
      <h2>{html.escape(localized_command_title(spec, translator))}</h2>
      <p class="meta"><b>{html.escape(_translator_text(translator, 'detail.category_label', 'Kategorie'))}:</b> {html.escape(category_name)} &nbsp; <b>{html.escape(_translator_text(translator, 'detail.risk_label', 'Risiko'))}:</b> {html.escape(risk_label_text.upper())} &nbsp; <b>{html.escape(_translator_text(translator, 'detail.admin_label', 'Admin'))}:</b> {html.escape(_translator_text(translator, 'status.yes', 'ja') if spec.admin_required else _translator_text(translator, 'status.no', 'nein'))} &nbsp; <b>{html.escape(_translator_text(translator, 'detail.mode', 'Modus'))}:</b> {html.escape(mode_label_text)} &nbsp; <b>{html.escape(_translator_text(translator, 'detail.runtime_label', 'Laufzeit'))}:</b> {html.escape(localized_command_runtime(spec, translator))}</p>

      <h3>{html.escape(_translator_text(translator, 'detail.heading_what', 'Was macht der Befehl?'))}</h3>
      {_p(localized_command_description(spec, translator))}

      <h3>{html.escape(_translator_text(translator, 'detail.heading_when_use', 'Wann verwenden?'))}</h3>
      {_p(localized_command_when_to_use(spec, translator) or _translator_text(translator, 'detail.no_specific_limit', 'Keine spezielle Eingrenzung hinterlegt.'))}

      <h3>{html.escape(_translator_text(translator, 'detail.heading_when_not', 'Wann nicht verwenden?'))}</h3>
      {_p(command_guide_text(spec, 'not_use', translator) or category_guide_text(spec.category, 'avoid', translator) or _translator_text(translator, 'detail.default_avoid', 'Nicht ohne konkreten Anlass verwenden.'))}

      <h3>{html.escape(_translator_text(translator, 'detail.heading_output_meaning', 'Was bedeutet die Ausgabe grob?'))}</h3>
      {_p(command_guide_text(spec, 'result', translator) or _translator_text(translator, 'detail.default_output_meaning', 'Exitcode 0 bedeutet nur, dass der Prozess technisch erfolgreich beendet wurde. Die Textausgabe muss fachlich gelesen werden.'))}

      <h3>{html.escape(_translator_text(translator, 'detail.heading_next_step', 'Nächster sinnvoller Schritt'))}</h3>
      {_p(command_guide_text(spec, 'next', translator) or category_guide_text(spec.category, 'order', translator) or _translator_text(translator, 'detail.default_next_step', 'Nach Abschluss Ausgabe prüfen und nur gezielt weiterarbeiten.'))}

      <h3>{html.escape(_translator_text(translator, 'detail.heading_risk_execution', 'Risiko und Ausführung'))}</h3>
      <div class="box">
        <p><b>{html.escape(_translator_text(translator, 'detail.risk_level', 'Risikostufe'))}:</b> {html.escape(risk_text)}</p>
        <p><b>{html.escape(_translator_text(translator, 'detail.execution_mode', 'Ausführungsart'))}:</b> {html.escape(mode_text)}</p>
        <p><b>{html.escape(_translator_text(translator, 'detail.admin_rights', 'Administratorrechte'))}:</b> {html.escape(admin_text)}</p>
      </div>

      <h3>{html.escape(_translator_text(translator, 'detail.heading_windows_compatibility', 'Windows-Versionen / Kompatibilität'))}</h3>
      <p>{html.escape(localized_runtime_note(translator))}</p>
      {_compatibility_table(spec.id, translator)}

      <h3>{html.escape(_translator_text(translator, 'detail.heading_commands', 'Befehl(e)'))}</h3>
      <pre>{_pre(spec.commands)}</pre>

      <h3>{html.escape(_translator_text(translator, 'detail.heading_notes_simple', 'Hinweise'))}</h3>
      <ul>{_li(notes)}</ul>
      {extra_sections}
    </body>
    </html>
    """


def manual_html(commands: Iterable[CommandSpec] = COMMANDS, categories: Iterable[str] = CATEGORIES, theme: str = "light", translator: Any | None = None) -> str:
    commands = list(commands)
    categories = list(categories)

    def tr(key: str, default: str, **values: object) -> str:
        try:
            if translator is not None and hasattr(translator, "text"):
                return translator.text(key, default, **values)
        except Exception:
            _note_fallback()
        try:
            return default.format(**values) if values else default
        except Exception:
            return default

    category_sections = []
    for category in categories:
        guide = CATEGORY_GUIDES.get(category, {})
        specs = [spec for spec in commands if spec.category == category]
        category_name = category_label(category, translator)
        command_rows = "".join(
            f"<tr><td>{html.escape(localized_command_title(spec, translator))}</td><td>{html.escape(spec.risk)}</td><td>{html.escape(localized_command_runtime(spec, translator))}</td><td>{html.escape(localized_command_short(spec, translator))}</td></tr>"
            for spec in specs
        )
        category_sections.append(f"""
          <h2>{html.escape(category_name)}</h2>
          <p>{html.escape(category_guide_text(category, 'purpose', translator))}</p>
          <p><b>{html.escape(tr("manual.typical_problems", "Typische Fehlerbilder:"))}</b> {html.escape(category_guide_text(category, 'typical', translator))}</p>
          <p><b>{html.escape(tr("manual.recommended_order_alt", "Empfohlene Reihenfolge:"))}</b> {html.escape(category_guide_text(category, 'order', translator))}</p>
          <p><b>{html.escape(tr("manual.limits_caution", "Grenze/Vorsicht:"))}</b> {html.escape(category_guide_text(category, 'avoid', translator))}</p>
          <table>
            <tr><th>{html.escape(tr("manual.table.command", "Befehl"))}</th><th>{html.escape(tr("manual.table.risk", "Risiko"))}</th><th>{html.escape(tr("manual.table.runtime", "Laufzeit"))}</th><th>{html.escape(tr("manual.table.short_description", "Kurzbeschreibung"))}</th></tr>
            {command_rows}
          </table>
        """)

    glossary_html = "".join(
        f"<tr><td>{html.escape(tr(f'manual.glossary.{idx}.term', term))}</td><td>{html.escape(tr(f'manual.glossary.{idx}.desc', desc))}</td></tr>"
        for idx, (term, desc) in enumerate(GLOSSARY, start=1)
    )
    logo_uri = _logo_uri()
    logo_html = f"<div class='manual-logo'><img src='{html.escape(logo_uri)}'></div>" if logo_uri else ""

    coverage_items = [
        ("manual.coverage.item.command_catalog", "Befehlskatalog mit allen {command_count} Einträgen, Kategorien, Risiko, Adminbedarf, Laufzeit und OS-Kompatibilität"),
        ("manual.coverage.item.details", "Detailansichten zu jedem Befehl mit Zweck, Einsatzfall, Ausgabe-Einordnung, Grenzen, nächstem Schritt und konkretem Befehl"),
        ("manual.coverage.item.repair_assistant", "Reparatur-Assistent mit geführten Profilen für Erstdiagnose, instabiles Windows, Windows Update, Netzwerk und Boot/Wiederherstellung"),
        ("manual.coverage.item.system_status", "Systemstatus mit Windows-Build, Adminstatus, Neustartstatus, Speicher, Netzwerk, Windows Update, BitLocker und Computerschutz"),
        ("manual.coverage.item.event_analysis", "Windows-Fehleranalyse mit frei wählbarem Zeitraum, priorisierten Ereignismustern, Detailansicht und lokalem TXT-/JSON-Bericht"),
        ("manual.coverage.item.diagnostic_package", "Diagnosepaket, Reparaturbericht, Sitzungsprotokoll und Supportpaket als bewusst gestartete lokale Exporte"),
        ("manual.coverage.item.performance", "Sioni Leistungscheck mit WinSAT-/Win32_WinSAT-Werten, Bericht, Historie und Vergleich"),
        ("manual.coverage.item.stability", "Geräte- & Treibercheck mit read-only Treiberanalyse sowie Hardware-Stabilitätscheck mit Profilen, vorsichtiger Verdachtsbewertung, Grenzen, Detailbericht und Historie"),
        ("manual.coverage.item.live_monitor", "Live-Systemmonitor mit CPU, RAM, GPU/VRAM, Datenträgeraktivität, Snapshot und CSV-Export"),
        ("manual.coverage.item.history", "Diagnose-Historie mit Details, Vergleich, JSON-/CSV-Export und Löschfunktionen"),
        ("manual.coverage.item.update_center", "Windows-Update-Bereich mit Dienststatus, Cache, Preflight-Hinweisen und Update-Reparaturpfaden"),
        ("manual.coverage.item.quick_tools", "Schnellzugriff und Systemwerkzeuge wie Task-Manager, winver, Datenträgerbereinigung, msinfo32, Systemsteuerung und weitere Windows-Werkzeuge"),
        ("manual.coverage.item.settings", "Einstellungen für Modus, Design, Sprache, Datenpfade, Protokollierung und erweiterte Wartung"),
        ("manual.coverage.item.selftest", "App-Selbsttest für Katalog, Dateien, Icons, Lokalisierung, Datenpfade und Diagnosebausteine"),
    ]
    coverage_html = (
        f"<h2>{html.escape(tr('manual.coverage.title', 'Funktionsabdeckung im Handbuch'))}</h2>"
        f"<p>{html.escape(tr('manual.coverage.intro', 'Das Handbuch beschreibt die Hauptfunktionen der App. Der vollständige Befehlskatalog wird weiter unten automatisch aus dem aktuellen Katalog erzeugt und umfasst alle enthaltenen Einträge.'))}</p>"
        "<ul>"
        + "".join(f"<li>{html.escape(tr(key, default, command_count=len(commands)))}</li>" for key, default in coverage_items)
        + "</ul>"
    )

    manual_intro_html = tr("help.manual_intro_html", r"""
      <h2>Kernfunktionen und Grundprinzipien</h2>
      <ul>
        <li><b>Defensiver Reparaturansatz:</b> Diagnose zuerst, Reparatur nur gezielt und mit sichtbarer Nutzerentscheidung.</li>
        <li><b>Sioni Leistungscheck:</b> Windows-naher PC-Leistungsindex mit Einzelwerten, Bericht und Historie.</li>
        <li><b>Geräte- & Treibercheck:</b> read-only Analyse von Gerätefehlern, deaktivierten/unbekannten Geräten und auffälligen Treiberständen.</li>
        <li><b>Hardware-Stabilitätscheck:</b> orientierende Prüfung mit ehrlicher Einordnung, Grenzen und nächstem Schritt.</li>
        <li><b>Diagnose-Historie:</b> gespeicherte Läufe können per Detailseite und Vergleich nachvollzogen werden.</li>
        <li><b>Live-Systemmonitor:</b> Beobachtung von CPU, RAM, GPU/VRAM und Datenträgeraktivität inklusive Snapshot-/CSV-Export.</li>
        <li><b>Einsteiger-/Expertenmodus:</b> sichere Standardansicht plus bewusst freischaltbarer Expertenumfang.</li>
        <li><b>Erweiterte Wartung:</b> zusätzliche Wartungsfunktionen bleiben separat geschützt und sind kein Standard-Autopilot.</li>
      </ul>
      <h2>Schnellstart für Anfänger</h2>
      <ol>
        <li>Links eine Kategorie wählen oder oben nach einem Fehlerbild suchen.</li>
        <li>In der Tabelle einen Befehl anklicken.</li>
        <li>Rechts Beschreibung, Risiko, Adminbedarf und Hinweise lesen.</li>
        <li>Bei niedriger Diagnose zuerst prüfen, dann erst Reparaturen starten.</li>
        <li>Nach Reparaturen Ausgabe sichern oder ein Diagnosepaket exportieren.</li>
      </ol>
      <h2>Sichere Standard-Reihenfolge bei allgemeinen Windows-Problemen</h2>
      <ol>
        <li><b>Diagnose:</b> Zuverlässigkeitsverlauf und Ereignisanzeige prüfen, wenn die Ursache unklar ist.</li>
        <li><b>Systemdateien:</b> <code>DISM /Online /Cleanup-Image /RestoreHealth</code> ausführen.</li>
        <li><b>Systemdateien:</b> <code>sfc /scannow</code> ausführen.</li>
        <li><b>Datenträger:</b> <code>chkdsk C: /scan</code> nur zur Online-Prüfung verwenden.</li>
        <li><b>Gezielt weiter:</b> Update-, Netzwerk-, Store- oder Boot-Schritte erst nach Fehlerbild auswählen.</li>
      </ol>
      <div class="warning"><b>Keine Blindreparaturen:</b> Befehle wie <code>chkdsk /r</code>, <code>ResetBase</code>, Bootrec oder BCDboot können echte Nebenwirkungen haben. Vor riskanten Schritten: Daten sichern, Ausgabe lesen, Ursache eingrenzen.</div>
      <h2>Ausführungsarten</h2>
      <ul>
        <li><b>App-Ausgabe:</b> Der Befehl läuft über den integrierten Prozesspfad. Ausgabe erscheint unten im Protokoll.</li>
        <li><b>Terminal/extern:</b> Windows öffnet ein Terminal oder natives Werkzeug. Das ist absichtlich so, wenn Rückfragen, längere Updates oder eigene GUI-Fenster möglich sind.</li>
        <li><b>Schnellzugriff:</b> Werkzeuge wie Taschenrechner, Editor, winver, Task-Manager, Screenshot, Regedit und Datenträgerbereinigung starten über <b>Ausführen</b> direkt. <b>winget list</b> und <b>winget upgrade</b> laufen bewusst im Terminal, damit Ausgaben und Rückfragen sauber sichtbar bleiben.</li>
        <li><b>Nur Kopieren:</b> Kritische Recovery-/Bootbefehle werden nicht im laufenden Windows gestartet.</li>
      </ul>
      <h2>Risiko-Stufen</h2>
      <ul>
        <li><b>Niedrig:</b> Diagnose, Anzeige, Cache leeren oder geringe Eingriffstiefe.</li>
        <li><b>Mittel:</b> Repariert Komponenten, Systemdateien, Netzwerkstack oder App-Pakete. Neustart oft sinnvoll.</li>
        <li><b>Hoch:</b> Kann Update-Rollback, Bootkonfiguration, Datenträgerprüfung oder Systemzurücksetzung betreffen.</li>
      </ul>
      <h2>Adminrechte</h2>
      <p>Viele Reparaturbefehle brauchen Administratorrechte. Die App zeigt oben den Status an. Wenn ein adminpflichtiger Befehl ohne erhöhte Rechte gestartet wird, fragt die App nach und kann sich per UAC-Abfrage neu starten.</p>
      <h2>Reparatur-Assistent</h2>
      <p>Der Reparatur-Assistent ist eine geführte Arbeitsansicht. Er startet keine automatische Alles-reparieren-Kette, sondern zeigt Problemprofile mit einzelnen Schritten. Jeder Schritt bleibt sichtbar, einzeln auswählbar und einzeln startbar.</p>
      <ul>
        <li><b>Erstdiagnose:</b> sichere Prüfungen wie DISM-Schnellprüfung, SFC-Prüfung, CHKDSK-Online-Scan und Systeminformationen.</li>
        <li><b>Windows instabil:</b> klassische DISM-/SFC-Reihenfolge mit Diagnose davor und Neustart danach.</li>
        <li><b>Update-Probleme:</b> Windows-Update-Suche, Update-Dienste, Cache-Reset und gezielte Update-Reparatur.</li>
        <li><b>Netzwerk-Probleme:</b> erst DNS-/IP-Daten prüfen, dann nur bei Bedarf Winsock/TCP-IP-Reset.</li>
        <li><b>Boot/Wiederherstellung:</b> riskante Bootbefehle bleiben als Kopier-/WinRE-Hinweis sichtbar und werden nicht blind im laufenden Windows ausgeführt.</li>
      </ul>
      <h2>Sioni Leistungscheck</h2>
      <p>Der Sioni Leistungscheck ist ein Windows-naher PC-Leistungsindex nach dem Vorbild des früheren Windows-Leistungsindex. Er nutzt vorhandene WinSAT-/Win32_WinSAT-Daten und zeigt CPU, Arbeitsspeicher, Grafik, 3D-Grafik, Datenträger und den Basiswert übersichtlich an.</p><p><b>Sprache und Abbruch:</b> Die WinSAT-Abfrage ist unabhängig von der App-Sprache. Zahlen werden im Zahlenformat der gewählten Sprache angezeigt. Fehlen Werte, bleibt die Fehlermeldung sichtbar; bei Bedarf bewusst eine neue Bewertung als Administrator starten. Das Schließen des Fensters beendet den eigenen laufenden Prüfprozess. Vorhandene Berichte behalten ihre ursprüngliche Sprache.</p>
      <ul>
        <li><b>Basiswert:</b> Der niedrigste Teilwert bestimmt den Sioni Leistungsindex. Dadurch wird der wahrscheinlichste Engpass schneller sichtbar.</li>
        <li><b>Farbig umrandeter Score:</b> Der Scorewert wird je nach Bewertung farbig hervorgehoben. Grün steht für sehr gut, gelb für gut, orange für alltagstauglich und rot für schwächere Bereiche.</li>
        <li><b>Vorhandene Werte auslesen:</b> Das reine Auslesen vorhandener Win32_WinSAT-Werte funktioniert normalerweise ohne Administratorrechte.</li>
        <li><b>Neue Bewertung starten:</b> Eine neue WinSAT-Bewertung über <code>winsat formal</code> benötigt Administratorrechte und läuft im Hintergrund. Die App zeigt währenddessen einen Fortschrittsbalken ohne falsche Prozentwerte.</li>
        <li><b>Einordnung:</b> Der Leistungscheck ist eine Diagnose-Light-Funktion und kein Ersatz für professionelle Benchmarks. Auf modernen Windows-Versionen können einzelne WinSAT-Werte fehlen, veraltet sein oder nicht vollständig neu berechnet werden.</li>
        <li><b>Export:</b> Die Werte können als TXT- oder JSON-Bericht gespeichert werden.</li>
      </ul>
      <h2>Windows-Fehleranalyse</h2>
      <p>Die Windows-Fehleranalyse liest die Ereignisprotokolle System, Anwendung und Setup der letzten Tage aus. Sie sucht nach typischen Mustern wie unerwarteten Neustarts, BugCheck-/Bluescreen-Hinweisen, WHEA-/Hardwaremeldungen, Datenträger-/NTFS-/Controllerhinweisen, Grafiktreiber-Resets, Dienstfehlern und Windows-Update-Problemen.</p>
      <p>Die Funktion ist read-only: Es werden keine Ereignisprotokolle gelöscht, keine Reparaturbefehle gestartet und keine Systemänderungen vorgenommen. Einzelne Ereignisse sind nicht automatisch kritisch; entscheidend sind Häufung, Zeitpunkt und das konkrete Fehlerbild.</p>
      <ul><li><b>Übersicht:</b> zeigt Gesamtstatus, Anzahl kritischer Ereignisse, Fehler, Warnungen und Hardware-/Treiberhinweise.</li><li><b>Kritische Ereignisse:</b> hebt mögliche Neustart-, Kernel-Power- oder BugCheck-Spuren hervor.</li><li><b>Hardware/Treiber:</b> bündelt Hinweise zu WHEA, Datenträgern, NTFS, Grafiktreibern und ähnlichen Quellen.</li><li><b>Update/Dienste:</b> sammelt Windows-Update-, Setup- und Service-Control-Manager-Hinweise.</li></ul>
      <p>Der Bericht wird als TXT und JSON im App-Datenordner gespeichert und kann kopiert oder weitergegeben werden. Vor dem Weitergeben sollte der Nutzer Systemnamen und Ereignisdetails prüfen.</p>

      <h2>Geräte- & Treibercheck</h2>
      <p>Der Geräte- & Treibercheck läuft im Hintergrund und liest Windows-Geräte sowie signierte Treiberinformationen aus. Er zeigt auffällige, deaktivierte oder unbekannte Geräte, alte Treiber, Treiber ohne klares Datum und unsignierte/unklare Treiber. Die Funktion ist read-only: keine Treiberinstallation, keine Deinstallation, keine Registry-Änderung, kein Netzwerkzugriff.</p>
      <ul>
        <li><b>Hintergrundlauf:</b> Die Prüfung läuft in einem eigenen Hintergrundthread; ein zusätzliches PowerShell-Fenster wird unterdrückt.</li>
        <li><b>Auswertung:</b> Übersicht, auffällige Geräte, Treiberhinweise und Rohbericht sind getrennt dargestellt.</li>
        <li><b>Berichte:</b> TXT- und JSON-Berichte werden lokal im App-Datenordner gespeichert und können kopiert oder geöffnet werden.</li>
        <li><b>Geräte-Manager:</b> Der Geräte-Manager kann manuell geöffnet werden, damit auffällige Geräte gezielt geprüft werden können.</li>
        <li><b>Grenzen:</b> Der Check ersetzt keine Herstellerdiagnose und nimmt keine automatischen Treiberänderungen vor.</li>
      </ul>

      <h2>Hardware-Stabilitätscheck</h2>
      <p>Der Hardware-Stabilitätscheck ist ein orientierender Windows-naher Stabilitätscheck. Er belastet CPU und Arbeitsspeicher moderat und beobachtet GPU-/Treiberhinweise, Systemereignisse und verfügbare Leistungsdaten. Er ist bewusst defensiv ausgelegt und soll Hinweise liefern, keine absolute Hardwarediagnose behaupten.</p>
      <ul>
        <li><b>Kurz/Standard/Erweitert:</b> Diese Profile eignen sich als schnelle bis gründlichere Orientierung. Bei Abbruch wird der Lauf nicht als vollständiger Check gewertet.</li>
        <li><b>Dauerhaft:</b> Dieses Profil ist für längere Beobachtung gedacht. Es zeigt Laufzeit und lässt sich jederzeit kontrolliert beenden; die bis dahin gesammelten Daten werden ausgewertet.</li>
        <li><b>Aktiv belastet:</b> CPU und RAM werden moderat geprüft. Die App bleibt dabei vorsichtig und ersetzt keine spezialisierten Stresstest-Programme.</li>
        <li><b>Beobachtet:</b> GPU/VRAM werden über verfügbare Windows-/Treiber-/Ereignisdaten eingeordnet. Ein fehlender GPU-Wert ist nicht automatisch ein Fehler.</li>
        <li><b>Nicht getestet:</b> Kein MemTest86-Ersatz, kein FurMark-/OCCT-/VRAM-Stresstest, keine Netzteil-, Mainboard- oder Temperaturgarantie.</li>
        <li><b>Ableitung:</b> Die Detailseite erklärt Ergebnis, Risiko/Verdacht, Messumfang, Grenzen und den nächsten sinnvollen Schritt.</li>
      </ul>
      <h2>Diagnose-Historie</h2>
      <p>Die Diagnose-Historie speichert Leistungschecks und Hardware-Stabilitätschecks lokal im App-Datenordner. Sie hilft, Veränderungen nach Treiber-, Windows- oder Hardwareänderungen nachvollziehbar zu vergleichen.</p>
      <p><b>Sprachhinweis:</b> Bereits gespeicherte Historien- und Berichtseinträge behalten ihre ursprüngliche Sprache. Neue Einträge entstehen in der aktuell gewählten App-Sprache.</p>
      <ul>
        <li><b>Übersicht:</b> Die Tabellen zeigen nur die wichtigsten Vergleichswerte. Lange Erklärungen gehören bewusst in die Detailseite.</li>
        <li><b>Details:</b> Ein Doppelklick auf eine Zeile oder der Button <b>Details</b> öffnet den vollständigen Bericht.</li>
        <li><b>Vergleich:</b> Zwei markierte Zeilen können direkt verglichen werden. Bei nur einer markierten Zeile vergleicht die App gegen den vorherigen passenden Lauf, soweit vorhanden.</li>
        <li><b>Export:</b> JSON-Bündel und CSV-Export dienen zur eigenen Ablage oder für Supportfälle. Die App sammelt dabei keine persönlichen Dokumente.</li>
        <li><b>Löschen:</b> Einzelne Zeilen oder alle Diagnosedaten können bewusst entfernt werden. Diese Aktion betrifft nur die lokal gespeicherte Diagnose-Historie.</li>
      </ul>
      <h2>Mehrsprachigkeit</h2>
      <p>Die App ist in folgenden Sprachen verfügbar: Deutsch, Englisch, Französisch, Spanisch, Italienisch und Portugiesisch.</p>
      <ul>
        <li>Deutsch ist die Standardsprache.</li>
        <li>Die Sprache kann unter <b>Einstellungen &gt; Allgemein</b> oder direkt über die Statusleiste gewählt und gespeichert werden.</li>
        <li>Neue Fenster, Hilfetexte und Berichte verwenden die gewählte Sprache.</li>
      </ul>
      <h2>Live-Systemmonitor</h2>
      <p>Der Live-Systemmonitor zeigt aktuelle Diagnosewerte für CPU gesamt, RAM belegt/gesamt, GPU/VRAM und Datenträgeraktivität. Die Werte sind Beobachtungshinweise und keine Sensor- oder Hardwaregarantie.</p>
      <ul>
        <li><b>CPU/RAM/Datenträger:</b> Werden aus Windows-Performancewerten gelesen und als aktuelle Werte, Durchschnitt und Spitze dargestellt.</li>
        <li><b>GPU/VRAM:</b> Hängt von Windows, Treiber und verfügbarer Performancecounter-/Hardwareinformation ab. Fehlende GPU-Werte werden neutral eingeordnet.</li>
        <li><b>Warnmarker:</b> Dauerhaft hohe CPU-, RAM- oder Datenträgerlast wird als Hinweis markiert; kurze Spitzen sind nicht automatisch ein Fehler.</li>
        <li><b>Snapshot und CSV:</b> Der aktuelle Zustand kann als kurzer TXT-Bericht oder als CSV-Sitzungsdaten exportiert werden.</li>
        <li><b>Schließen:</b> Das Fenster beendet nur den Live-Monitor. Die Haupt-App bleibt geöffnet.</li>
      </ul>
      <h2>Einsteiger-, Expertenmodus und Erweiterte Wartung</h2>
      <ul>
        <li><b>Einsteiger-Modus:</b> Zeigt bewusst nur sichere und verständliche Standardfunktionen. Hochriskante oder stark kontextabhängige Befehle bleiben ausgeblendet.</li>
        <li><b>Expertenmodus:</b> Zeigt den vollen Werkzeugumfang mit Risiko-, Admin- und OS-Hinweisen. Auch hier startet nichts automatisch ohne Nutzeraktion.</li>
        <li><b>Erweiterte Wartung:</b> Bleibt zusätzlich geschützt und muss im Expertenmodus separat freigeschaltet werden. Das betrifft unter anderem stärkere Wartungs- und Protokollfunktionen.</li>
      </ul>
      <h2>Windows-Versionen und Befehls-Kompatibilität</h2>
      <p>Die Tabelle in der Hauptansicht zeigt für die erkannte Windows-Version, ob ein Befehl regulär passt. Im Details-Dialog steht zusätzlich eine Matrix für Windows 11, 10, 8.1, 8 und 7.</p>
      <ul>
        <li><b>voll:</b> Der Befehl ist für diese Windows-Generation grundsätzlich passend.</li>
        <li><b>teilweise:</b> Der Befehl kann funktionieren, braucht aber Versions-/Build-, Quell- oder Kontextprüfung.</li>
        <li><b>nur WinRE/Recovery:</b> Nicht im laufenden Windows ausführen; für Wiederherstellungsumgebung gedacht.</li>
        <li><b>nicht unterstützt:</b> Für diese Windows-Generation nicht passend.</li>
      </ul>
      <h2>Windows-Update-Spezialseite</h2><p>Die Windows-Update-Spezialseite bündelt Voraussetzungen, Update-Dienste, Cache-/Ereignishinweise und geführte Reparaturschritte. Die Ergebnistabelle zeigt für jede Prüfung <b>Bereich</b>, <b>Status</b>, <b>Bewertung</b> und <b>Details</b>. Über die Schaltflächen kannst du Windows Update öffnen, nach Updates suchen, Cache-Reset oder Reparatursequenz auswählen beziehungsweise starten, den Update-Verlauf öffnen und die beteiligten Dienste prüfen. Warnungen und Hinweise sind eine Diagnosehilfe; Reparaturen bleiben eine bewusste Nutzerentscheidung.</p>
      <h2>Speicherort beim ersten Start</h2><p>Beim echten ersten Start fragt Sioni Windows Toolkit Pro vor dem Hauptfenster, wo Einstellungen, Verlauf, Logs und Berichte gespeichert werden sollen. <b>Installiert</b> ist als sichere Standardwahl vorausgewählt. <b>Portabel</b> hält die Daten unter <code>&lt;EXE&gt;\Data</code> direkt bei der Anwendung. <b>Benutzerdefiniert</b> erlaubt einen frei gewählten Datenstamm. Der Assistent zeigt zu jeder Wahl Vor- und Nachteile sowie den konkreten Zielpfad. Bestehende Installationen mit bereits vorhandenen Sioni-Daten oder gesetztem Routing werden nicht erneut gefragt.</p>
      <h2>Protokolle, Datenpfad und Diagnosepaket</h2>
      <p>Unter <b>Einstellungen → Daten / Pfade</b> stehen die Modi <b>Installiert</b>, <b>Portabel</b> und <b>Benutzerdefiniert</b> zur Verfügung. Installiert nutzt bevorzugt <code>%LOCALAPPDATA%\Sioni\Windows Toolkit Pro</code>, Portabel nutzt <code>&lt;EXE&gt;\Data</code> und Benutzerdefiniert einen frei gewählten gemeinsamen Datenstamm. Beim Wechsel können vorhandene Daten verifiziert übernommen oder am Ziel frisch angelegt werden; danach startet die App neu.</p>
      <p>Über <b>Datei → Diagnosepaket exportieren</b> erzeugt die App ein ZIP mit Logs, Systembasisdaten, Befehlskatalog und aktueller Ausgabe. Persönliche Dokumente werden nicht eingesammelt.</p>
      <p>Das separate <b>Supportpaket</b> für Foren ist ebenfalls ein bewusst gestarteter lokaler Export. Es soll Rückfragen erleichtern, lädt aber nichts automatisch hoch und ersetzt keine eigene Sichtprüfung vor dem Weitergeben.</p>
      <h2>Dank an die Community</h2>
      <p>Besonderer Dank gilt der Deskmodder-Community für hilfreiche Rückmeldungen, Tests, Hinweise und fachlichen Austausch rund um Windows-Reparatur, Diagnose und Update-Probleme. Viele praktische Impulse aus der Community haben geholfen, die App verständlicher, sicherer und praxistauglicher zu machen.</p>
      <h2>Quellenbasis und fachlicher Abgleich</h2>
      <p>Die Hilfe folgt primär der Microsoft-Dokumentation zu Windows-Befehlen, DISM/SFC, CHKDSK, powercfg, winget, cleanmgr, ms-settings-URIs, Boot-/Wiederherstellungswerkzeugen und Windows Update. Ergänzend wird die deutschsprachige Deskmodder-Wiki als Praxisquelle berücksichtigt. Bei abweichender Gewichtung gilt Microsoft-Dokumentation vor Community- oder Praxisartikeln.</p>
      <ul>
        <li><b>DISM/SFC/Windows Update:</b> Microsoft empfiehlt bei Update-Beschädigungen DISM /RestoreHealth und anschließend sfc /scannow; die App formuliert diese Reihenfolge entsprechend vorsichtig und nicht als Allheilmittel.</li>
        <li><b>CHKDSK:</b> /scan ist als Online-Prüfung beschrieben; /f und /r sind reparierende bzw. stärkere Optionen und bleiben deshalb mit höherer Vorsicht markiert.</li>
        <li><b>powercfg:</b> batteryreport, energy, sleepstudy, lastwake, waketimers, requests und devicequery wake_armed werden als Diagnose-/Berichts- und Anzeigeoptionen beschrieben, nicht als Reparatur.</li>
        <li><b>Windows Update direkt öffnen:</b> das Öffnen der Einstellungsseite basiert auf dem dokumentierten ms-settings-Schema. Der zusätzliche UsoClient-Suchanstoß ist als praxisnaher Schnellstart formuliert, nicht als garantierte öffentliche API.</li>
        <li><b>Deskmodder:</b> die Deskmodder-Wiki wird für deutschsprachige Praxisreihenfolgen, Update-Hinweise, Fehlerbilder und Windows-10/11-Kontext gegengeprüft, ersetzt aber keine offizielle Microsoft-Quelle.</li>
      </ul>
    """)
    event_analysis_manual_html = tr("help.event_analysis_beta3_html", r"""
      <h2>Windows-Fehleranalyse</h2>
      <p>Die Windows-Fehleranalyse liest die Protokolle System, Anwendung und Setup read-only aus. Der Zeitraum ist zwischen 24 Stunden und 30 Tagen wählbar.</p>
      <ul>
        <li><b>Muster statt Ereignisflut:</b> Wiederkehrende Ereignisse werden nach Quelle, Ereignis-ID und Meldungsstruktur gebündelt.</li>
        <li><b>Priorität:</b> Kritische Neustart-/BugCheck-Spuren sowie Hardware-/Datenträgerhinweise werden höher gewichtet als häufige Hintergrundereignisse.</li>
        <li><b>Häufige Windows-Hintergrundereignisse:</b> Bekannte Ereignisse wie DistributedCOM 10016 bleiben sichtbar, werden aber bewusst niedriger priorisiert.</li>
        <li><b>Details:</b> Ein Doppelklick auf ein Muster oder Ereignis öffnet die vollständige Windows-Meldung.</li>
        <li><b>Berichte:</b> TXT und JSON werden lokal gespeichert. Die Ereignisanzeige kann manuell geöffnet werden.</li>
      </ul>
      <p>Die Auswertung löscht keine Protokolle, startet keine Reparaturbefehle und beweist keinen Hardwaredefekt. Häufung, Zeitpunkt und das konkrete Fehlerbild bleiben entscheidend.</p>
    """)

    manual_tail_html = tr("help.manual_tail_html", r"""
      <h2>Glossar</h2>
      <table>
        <tr><th>Begriff</th><th>Erklärung</th></tr>
        {glossary_rows}
      </table>
      <h2>Praktische Faustregeln</h2>
      <ul>
        <li>Erst lesen, dann reparieren.</li>
        <li>Erst leichte Diagnose, dann stärkere Eingriffe.</li>
        <li>Nach Netzwerk-Resets und vielen Systemreparaturen neu starten.</li>
        <li>Bei Datenträgerverdacht zuerst Daten sichern, dann prüfen.</li>
        <li>Bei Bootproblemen nie ohne klare Partitionslage arbeiten.</li>
      </ul>
    """, glossary_rows=glossary_html)

    from .help_comfort import manual_sections
    from .localization import Translator
    comfort_html = manual_sections(translator or Translator("de"), theme)

    return f"""
    <html>
    <head>
      <style>{_manual_css(theme)}</style>
    </head>
    <body>
      <h1>{html.escape(tr("help.title", "Handbuch und Hilfe"))}</h1>
      <p class="lead">{html.escape(tr("help.version_line", "{app} · {short_name} · Version {version} · {copyright}", app=APP_NAME, short_name=APP_SHORT_NAME, version=APP_VERSION, copyright=APP_COPYRIGHT.replace("Chris Dimperl", "Inekai")))}</p>
      <div class="ok">
        <b>{html.escape(tr("help.goal_label", "Ziel der App:"))}</b> {html.escape(tr("help.goal_text", "Diese App sammelt sinnvolle Windows-Reparatur- und Diagnosebefehle, ordnet sie fachlich ein und startet sie kontrolliert. Sie ist kein Tuning-Tool und keine automatische Wunderreparatur. Sie soll helfen, mit nachvollziehbaren Schritten sauber zu diagnostizieren und gezielt zu reparieren."))}
      </div>
      <h2>{html.escape(tr("help.localization_status_title", "Mehrsprachigkeit"))}</h2>
      <div class="box">
        <p><b>{html.escape(tr("help.localization_status_badge", "Verfügbare Sprachen:"))}</b> {html.escape(tr("help.localization_status_body", "Deutsch, Englisch, Französisch, Spanisch, Italienisch und Portugiesisch."))}</p>
      </div>
      {manual_intro_html}
      {event_analysis_manual_html}
      {coverage_html}
      {comfort_html}
      <p>{html.escape(localized_runtime_note(translator))}</p>
      <h2>{html.escape(tr("manual.command_catalog_title", "Befehlskatalog nach Kategorien"))}</h2>
      <p>{html.escape(tr("manual.command_catalog_intro", "Die folgenden Tabellen werden aus dem aktuellen Befehlskatalog erzeugt und enthalten alle Befehle, die in der App vorhanden sind."))}</p>
      {''.join(category_sections)}
      {manual_tail_html}
    </body>
    </html>
    """


def command_overview_html(spec: CommandSpec, *, theme: str = "light", translator=None) -> str:
    """Put purpose, precautions, result and next step before implementation details."""
    def tr(key: str) -> str:
        return _translator_text(translator, "guide190." + key, "")

    sections = (
        (tr("overview.what"), localized_command_description(spec, translator)),
        (_translator_text(translator, "detail.heading_when_use", "Wann verwenden?"),
         localized_command_when_to_use(spec, translator) or category_guide_text(spec.category, "typical", translator)),
        (tr("overview.before"), command_guide_text(spec, "not_use", translator) or category_guide_text(spec.category, "avoid", translator)),
        (tr("overview.result"), command_guide_text(spec, "result", translator) or tr("overview.result_fallback")),
        (tr("overview.next"), command_guide_text(spec, "next", translator) or tr("overview.next_fallback")),
    )
    body = "".join(f"<h3>{html.escape(title)}</h3><p>{html.escape(text)}</p>" for title, text in sections if text)
    return f"<html><head><style>{_detail_css(theme)}</style></head><body>{body}<p>{html.escape(tr('overview.more'))}</p></body></html>"
