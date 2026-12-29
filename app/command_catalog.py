from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal

from .app_info import DATA_DIR
from .powershell_literals import single_quoted

ShellType = Literal["cmd", "powershell", "external"]
RunMode = Literal["capture", "terminal", "direct", "copy_only"]
RiskLevel = Literal["niedrig", "mittel", "hoch"]


def _powershell_path_literal(path: object) -> str:
    """Return a safe single-quoted PowerShell path literal."""
    return single_quoted(path)


POWERCFG_REPORT_DIR = DATA_DIR / "powercfg"
DXDIAG_REPORT_DIR = DATA_DIR / "dxdiag_reports"
EVENTLOG_BACKUP_DIR = DATA_DIR / "eventlog_backup"
EVENTLOG_BACKUP_CLEAR_DIR = DATA_DIR / "eventlog_backup_clear"


@dataclass(frozen=True)
class CommandSpec:
    id: str
    category: str
    title: str
    short: str
    description: str
    commands: tuple[str, ...]
    shell: ShellType = "cmd"
    run_mode: RunMode = "capture"
    admin_required: bool = True
    risk: RiskLevel = "mittel"
    estimated_time: str = "unterschiedlich"
    when_to_use: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)


CATEGORIES: tuple[str, ...] = (
    "Systemdateien",
    "Datenträger",
    "Windows Update",
    "Netzwerk",
    "Energie & Akku",
    "Store & Apps",
    "Boot & Wiederherstellung",
    "Diagnose",
    "Stabilität & Hardware",
    "Soforthilfe",
    "Schnellzugriff & Wartung",
    "Erweiterte Wartung",
    "Systemwerkzeuge",
)


COMMANDS: tuple[CommandSpec, ...] = (
    CommandSpec(
        id="dism_checkhealth",
        category="Systemdateien",
        title="DISM Schnellprüfung",
        short="Prüft, ob Windows bekannte Image-Beschädigungen registriert hat.",
        description=(
            "DISM prüft hier den Windows-Komponentenstore sehr schnell. Der Befehl repariert nichts, "
            "sondern zeigt nur, ob Windows bereits eine Beschädigung erkannt hat. Sinnvoll als erste, harmlose Prüfung."
        ),
        commands=("DISM /Online /Cleanup-Image /CheckHealth",),
        risk="niedrig",
        estimated_time="wenige Sekunden",
        when_to_use="Vor SFC/DISM-Reparaturen, bei Updatefehlern oder allgemeinem Verdacht auf beschädigte Windows-Komponenten.",
    ),
    CommandSpec(
        id="dism_scanhealth",
        category="Systemdateien",
        title="DISM gründliche Prüfung",
        short="Sucht gründlicher nach Beschädigungen im Windows-Komponentenstore.",
        description=(
            "ScanHealth analysiert den Komponentenstore genauer als CheckHealth. Es wird noch nichts repariert. "
            "Der Befehl kann je nach System einige Minuten laufen."
        ),
        commands=("DISM /Online /Cleanup-Image /ScanHealth",),
        risk="niedrig",
        estimated_time="mehrere Minuten",
        when_to_use="Wenn Windows Update, SFC oder Systemfunktionen auffällig sind, aber du erst prüfen möchtest.",
    ),
    CommandSpec(
        id="dism_restorehealth",
        category="Systemdateien",
        title="DISM Komponentenstore reparieren",
        short="Repariert den Windows-Komponentenstore, aus dem SFC seine Reparaturdateien bezieht.",
        description=(
            "RestoreHealth ist einer der wichtigsten Windows-Reparaturbefehle. Er versucht, beschädigte Komponenten "
            "im Windows-Image zu reparieren. Danach sollte meistens SFC /scannow laufen."
        ),
        commands=("DISM /Online /Cleanup-Image /RestoreHealth",),
        risk="mittel",
        estimated_time="5 bis 30 Minuten",
        when_to_use="Bei beschädigten Systemdateien, Updatefehlern, merkwürdigem Windows-Verhalten oder fehlgeschlagenem SFC.",
    ),
    CommandSpec(
        id="sfc_verifyonly",
        category="Systemdateien",
        title="SFC nur prüfen",
        short="Prüft geschützte Windows-Systemdateien, ohne etwas zu reparieren.",
        description=(
            "SFC /verifyonly ist die vorsichtige Variante. Der Befehl meldet beschädigte Systemdateien, nimmt aber keine Änderungen vor."
        ),
        commands=("sfc /verifyonly",),
        risk="niedrig",
        estimated_time="5 bis 20 Minuten",
        when_to_use="Wenn du zuerst wissen willst, ob Windows-Systemdateien beschädigt sind.",
    ),
    CommandSpec(
        id="sfc_scannow",
        category="Systemdateien",
        title="SFC Systemdateien reparieren",
        short="Prüft und repariert geschützte Windows-Systemdateien.",
        description=(
            "SFC /scannow überprüft geschützte Systemdateien und ersetzt beschädigte Dateien nach Möglichkeit durch korrekte Kopien. "
            "Am besten nach DISM /RestoreHealth ausführen."
        ),
        commands=("sfc /scannow",),
        risk="mittel",
        estimated_time="5 bis 30 Minuten",
        when_to_use="Bei Windows-Abstürzen, fehlenden Systemdateien, kaputten Windows-Funktionen oder nach DISM-Reparatur.",
    ),
    CommandSpec(
        id="standard_repair_sequence",
        category="Systemdateien",
        title="Standard-Reparatursequenz",
        short="Führt DISM RestoreHealth und danach SFC /scannow aus.",
        description=(
            "Das ist die klassische Reparaturkette für allgemeine Windows-Probleme. Zuerst repariert DISM den Komponentenstore, "
            "danach repariert SFC die geschützten Systemdateien."
        ),
        commands=("DISM /Online /Cleanup-Image /RestoreHealth", "sfc /scannow"),
        risk="mittel",
        estimated_time="10 bis 60 Minuten",
        when_to_use="Als erste große Reparatur bei instabilem Windows, Updateproblemen oder Systemdateifehlern.",
        notes=("Nach Abschluss ist ein Neustart sinnvoll.",),
    ),
    CommandSpec(
        id="component_analyze",
        category="Systemdateien",
        title="Komponentenstore analysieren",
        short="Zeigt, ob eine Bereinigung des Windows-Komponentenstores sinnvoll ist.",
        description=(
            "Analysiert WinSxS bzw. den Komponentenstore. Das hilft bei Speicherplatz- und Update-Wartungsfragen."
        ),
        commands=("DISM /Online /Cleanup-Image /AnalyzeComponentStore",),
        risk="niedrig",
        estimated_time="1 bis 5 Minuten",
        when_to_use="Wenn Windows sehr lange aktualisiert wurde oder du wissen willst, ob Komponentenbereinigung empfohlen wird.",
    ),
    CommandSpec(
        id="component_cleanup",
        category="Systemdateien",
        title="Komponentenstore bereinigen",
        short="Räumt ersetzte Windows-Komponenten auf.",
        description=(
            "StartComponentCleanup entfernt alte, ersetzte Update-Komponenten. Das kann Speicherplatz freigeben und die Wartung bereinigen."
        ),
        commands=("DISM /Online /Cleanup-Image /StartComponentCleanup",),
        risk="mittel",
        estimated_time="mehrere Minuten",
        when_to_use="Wenn die Analyse eine Bereinigung empfiehlt oder Windows-Update-Reste bereinigt werden sollen.",
    ),
    CommandSpec(
        id="chkdsk_scan",
        category="Datenträger",
        title="CHKDSK Online-Scan",
        short="Prüft das Dateisystem von Laufwerk C: online ohne Neustart.",
        description=(
            "CHKDSK /scan prüft das Dateisystem im laufenden Windows. Der Befehl repariert nicht alles sofort, "
            "liefert aber eine gute erste Einschätzung, ob Dateisystemfehler vorliegen."
        ),
        commands=("chkdsk C:",),
        risk="niedrig",
        estimated_time="wenige Minuten",
        when_to_use="Bei Explorer-Hängern, merkwürdigen Dateifehlern, Abstürzen beim Zugriff auf Dateien oder nach harten Neustarts.",
    ),
    CommandSpec(
        id="chkdsk_f_terminal",
        category="Datenträger",
        title="CHKDSK Reparatur planen",
        short="Startet CHKDSK /f in einem eigenen Terminal, damit Rückfragen sichtbar bleiben.",
        description=(
            "CHKDSK /f repariert logische Dateisystemfehler. Auf dem Systemlaufwerk fragt Windows meist, ob die Prüfung beim nächsten Neustart geplant werden soll. "
            "Darum startet die App diesen Befehl in einem eigenen Terminal statt blind im Hintergrund."
        ),
        commands=("chkdsk C: /f",),
        run_mode="terminal",
        risk="mittel",
        estimated_time="nach Neustart unterschiedlich",
        when_to_use="Wenn chkdsk /scan Fehler meldet oder Windows Dateisystemprobleme zeigt.",
        notes=("Bei Rückfrage im Terminal mit J/Y bestätigen, wenn die Reparatur beim Neustart geplant werden soll.",),
    ),
    CommandSpec(
        id="chkdsk_r_terminal",
        category="Datenträger",
        title="CHKDSK Oberflächenprüfung",
        short="Prüft zusätzlich auf fehlerhafte Sektoren; sehr langsam, vor allem bei HDDs.",
        description=(
            "CHKDSK /r enthält /f und sucht zusätzlich nach fehlerhaften Sektoren. Das ist deutlich invasiver und kann sehr lange laufen. "
            "Bei SSDs ist dieser Befehl nicht die erste Wahl."
        ),
        commands=("chkdsk C: /r",),
        run_mode="terminal",
        risk="hoch",
        estimated_time="Stunden möglich",
        when_to_use="Nur bei konkretem Verdacht auf Datenträgerfehler oder wenn chkdsk /scan entsprechende Probleme meldet.",
        notes=("Vorher Backup wichtiger Daten machen.", "Bei SSDs zuerst Herstellerdiagnose oder SMART-Werte prüfen."),
    ),
    CommandSpec(
        id="windows_update_interactive_scan",
        category="Windows Update",
        title="Windows Update suchen und öffnen",
        short="Öffnet die Windows-Update-Seite und versucht zusätzlich, die Update-Suche anzustoßen.",
        description=(
            "Dieser Eintrag öffnet die Windows-Update-Seite über das dokumentierte ms-settings-Schema. "
            "Zusätzlich wird ein praxisnaher UsoClient-Aufruf verwendet, um eine Suche anzustoßen. "
            "Windows entscheidet selbst, ob die Suche sofort sichtbar startet, bereits läuft oder erst später Ergebnisse anzeigt."
        ),
        commands=(
            "echo Windows Updates werden gesucht. Bitte warten ...",
            "%SystemRoot%\\System32\\UsoClient.exe StartInteractiveScan",
            "explorer.exe ms-settings:windowsupdate",
        ),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden bis einige Minuten",
        when_to_use="Wenn du die Windows-Update-Seite direkt öffnen und eine Suche bewusst anstoßen möchtest.",
        notes=(
            "Das Öffnen der Einstellungsseite basiert auf dem dokumentierten ms-settings-Schema.",
            "UsoClient ist praxisnah, aber nicht als stabile öffentliche Schnittstelle für Drittprogramme umfassend dokumentiert.",
            "Windows entscheidet selbst, ob sofort Updates gefunden, vorbereitet oder erst später angezeigt werden.",
        ),
    ),
    CommandSpec(
        id="update_reset",
        category="Windows Update",
        title="Reset Update-Komponenten",
        short="Stoppt Update-Dienste, benennt Cacheordner um und startet Dienste neu.",
        description=(
            "Dieser Ablauf setzt die lokalen Windows-Update-Caches zurück. SoftwareDistribution und catroot2 werden nicht gelöscht, "
            "sondern umbenannt. Windows legt sie anschließend neu an."
        ),
        commands=(
            "net stop wuauserv",
            "net stop bits",
            "net stop cryptsvc",
            "net stop msiserver",
            "ren C:\\Windows\\SoftwareDistribution SoftwareDistribution.old",
            "ren C:\\Windows\\System32\\catroot2 catroot2.old",
            "net start msiserver",
            "net start cryptsvc",
            "net start bits",
            "net start wuauserv",
        ),
        risk="mittel",
        estimated_time="wenige Minuten",
        when_to_use="Bei hängenden Updates, wiederkehrenden Updatefehlern oder beschädigtem Updatecache.",
        notes=("Wenn .old-Ordner schon existieren, kann das Umbenennen fehlschlagen. Dann alte .old-Ordner vorher prüfen/entfernen.",),
    ),
    CommandSpec(
        id="update_repair_sequence",
        category="Windows Update",
        title="Update-Reparatursequenz",
        short="Setzt Windows Update zurück und führt danach DISM/SFC aus.",
        description=(
            "Kombinierter Ablauf für hartnäckige Windows-Update-Probleme. Erst werden Update-Dienste und Cacheordner zurückgesetzt, "
            "dann reparieren DISM und SFC die Systembasis."
        ),
        commands=(
            "net stop wuauserv",
            "net stop bits",
            "net stop cryptsvc",
            "net stop msiserver",
            "ren C:\\Windows\\SoftwareDistribution SoftwareDistribution.old",
            "ren C:\\Windows\\System32\\catroot2 catroot2.old",
            "net start msiserver",
            "net start cryptsvc",
            "net start bits",
            "net start wuauserv",
            "DISM /Online /Cleanup-Image /RestoreHealth",
            "sfc /scannow",
        ),
        risk="hoch",
        estimated_time="20 bis 90 Minuten",
        when_to_use="Bei Updateproblemen, die durch normale Toolkit Pro nicht verschwinden.",
        notes=("Nach Abschluss neu starten und Windows Update erneut suchen lassen.",),
    ),
    CommandSpec(
        id="flush_dns",
        category="Netzwerk",
        title="DNS-Cache leeren",
        short="Leert den lokalen DNS-Auflösungscache.",
        description=(
            "ipconfig /flushdns löscht zwischengespeicherte DNS-Einträge. Hilft bei falschen/alten Namensauflösungen."
        ),
        commands=("ipconfig /flushdns",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn Webseiten falsch aufgelöst werden oder DNS-Änderungen nicht greifen.",
    ),
    CommandSpec(
        id="renew_ip",
        category="Netzwerk",
        title="IP-Adresse erneuern",
        short="Gibt die aktuelle IP frei und fordert eine neue per DHCP an.",
        description=(
            "ipconfig /release und /renew erneuern die DHCP-Konfiguration. Währenddessen kann die Verbindung kurz unterbrochen werden."
        ),
        commands=("ipconfig /release", "ipconfig /renew"),
        risk="mittel",
        estimated_time="wenige Sekunden bis Minuten",
        when_to_use="Bei DHCP-Problemen, falscher IP-Adresse oder nach Router-/Netzwerkänderungen.",
    ),
    CommandSpec(
        id="winsock_reset",
        category="Netzwerk",
        title="Winsock zurücksetzen",
        short="Setzt den Winsock-Katalog zurück.",
        description=(
            "Winsock ist eine zentrale Windows-Netzwerkschicht. Ein Reset kann Probleme durch beschädigte Netzwerkfilter, VPN-/Security-Tools oder alte Provider-Einträge beheben."
        ),
        commands=("netsh winsock reset",),
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Bei kaputter Internetverbindung, Socketfehlern, Problemen nach VPN-/Security-Software oder merkwürdigem Netzwerkverhalten.",
        notes=("Danach ist ein Neustart nötig.",),
    ),
    CommandSpec(
        id="tcpip_reset",
        category="Netzwerk",
        title="TCP/IP zurücksetzen",
        short="Setzt zentrale TCP/IP-Einstellungen zurück.",
        description=(
            "netsh int ip reset setzt Windows-TCP/IP-Parameter zurück. Das ist stärker als DNS leeren und kann Adapter-/Stack-Probleme beheben."
        ),
        commands=("netsh int ip reset",),
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Bei hartnäckigen Netzwerkproblemen, fehlerhaften Adaptereinstellungen oder nach beschädigter Netzwerkkonfiguration.",
        notes=("Danach ist ein Neustart nötig.",),
    ),
    CommandSpec(
        id="network_full_reset",
        category="Netzwerk",
        title="Netzwerk Standard-Reparatur",
        short="Leert DNS, setzt Winsock und TCP/IP zurück.",
        description=(
            "Kombinierter Netzwerk-Reset für viele typische Verbindungsprobleme. Danach sollte Windows neu gestartet werden."
        ),
        commands=("ipconfig /flushdns", "netsh winsock reset", "netsh int ip reset"),
        risk="mittel",
        estimated_time="wenige Minuten",
        when_to_use="Wenn DNS, Browser, Windows Update oder Apps keine stabile Verbindung bekommen.",
        notes=("Nach Abschluss neu starten.",),
    ),
    CommandSpec(
        id="winhttp_proxy_reset",
        category="Netzwerk",
        title="WinHTTP Proxy zurücksetzen",
        short="Entfernt eine gesetzte WinHTTP-Proxykonfiguration.",
        description=(
            "Viele Windows-Dienste nutzen WinHTTP statt Browser-Proxy. Ein falscher Proxy kann Windows Update, Store oder Aktivierung stören."
        ),
        commands=("netsh winhttp reset proxy",),
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei Update-/Store-/Dienstproblemen nach VPN, Proxy, Security-Suite oder Netzwerkexperimenten.",
    ),
    CommandSpec(
        id="store_wsreset",
        category="Store & Apps",
        title="Microsoft Store Cache zurücksetzen",
        short="Leert den Store-Cache mit wsreset.exe.",
        description=(
            "wsreset.exe setzt den Cache des Microsoft Store zurück. Dabei werden keine installierten Apps gelöscht."
        ),
        commands=("wsreset.exe",),
        shell="external",
        admin_required=False,
        run_mode="terminal",
        risk="niedrig",
        estimated_time="wenige Minuten",
        when_to_use="Wenn der Microsoft Store nicht lädt, Downloads hängen oder Store-Fehler auftreten.",
    ),
    CommandSpec(
        id="store_reset_package",
        category="Store & Apps",
        title="Store-App per PowerShell zurücksetzen",
        short="Setzt das Microsoft-Store-App-Paket zurück.",
        description=(
            "Reset-AppxPackage setzt das Store-Paket zurück. Das ist stärker als wsreset, aber noch gezielt auf den Store begrenzt."
        ),
        commands=("$ErrorActionPreference='Stop'; $p=Get-AppxPackage Microsoft.WindowsStore; if (!$p) { throw 'Store not found' }; $p | Reset-AppxPackage",),
        shell="powershell",
        risk="mittel",
        estimated_time="wenige Minuten",
        when_to_use="Wenn wsreset.exe nicht reicht oder der Store weiterhin beschädigt wirkt.",
    ),
    CommandSpec(
        id="apps_register_all",
        category="Store & Apps",
        title="Windows-Apps neu registrieren",
        short="Versucht, AppX-Pakete neu zu registrieren; nur gezielt verwenden.",
        description=(
            "Dieser PowerShell-Befehl versucht, vorhandene AppX-Manifestdateien neu zu registrieren. Das kann bei beschädigten Store-/App-Registrierungen helfen, "
            "ist aber deutlich breiter als ein Store-Reset und kein offizieller Universalschritt für jedes App-Problem."
        ),
        commands=("$ErrorActionPreference='Stop'; Get-AppxPackage -AllUsers | Foreach {Add-AppxPackage -DisableDevelopmentMode -Register \"$($_.InstallLocation)\\AppXManifest.xml\"}",),
        shell="powershell",
        risk="hoch",
        estimated_time="mehrere Minuten",
        when_to_use="Nur bei hartnäckig beschädigten Windows-Apps, Startmenü- oder Store-Problemen, wenn leichtere Schritte nicht reichen.",
        notes=("Kann viele Meldungen ausgeben, von denen nicht jede kritisch ist.", "Bei paketbezogenen Installationsproblemen gelten Microsofts MSIX-/AppX-Hinweise und Fehlermeldungen vorrangig."),
    ),
    CommandSpec(
        id="bootrec_classic",
        category="Boot & Wiederherstellung",
        title="Bootrec klassische Reparaturbefehle",
        short="Befehle für die Windows-Wiederherstellungsumgebung.",
        description=(
            "bootrec wird typischerweise aus der Windows-Wiederherstellungsumgebung verwendet, nicht aus einer normalen Desktop-Sitzung. "
            "Die App führt diesen Block nicht blind aus; er ist zum Kopieren und Dokumentieren gedacht."
        ),
        commands=("bootrec /fixmbr", "bootrec /fixboot", "bootrec /scanos", "bootrec /rebuildbcd"),
        run_mode="copy_only",
        risk="hoch",
        estimated_time="unterschiedlich",
        when_to_use="Wenn Windows nicht mehr startet oder der Bootloader beschädigt ist.",
        notes=("Nicht blind auf Dual-Boot-, BitLocker- oder Spezialpartitionierungs-Systemen verwenden.",),
    ),
    CommandSpec(
        id="bcdboot_uefi",
        category="Boot & Wiederherstellung",
        title="BCDboot UEFI-Startdateien reparieren",
        short="Richtet Windows-Startdateien für UEFI neu ein.",
        description=(
            "bcdboot kann Startdateien neu schreiben. Das ist bei UEFI-Systemen oft passender als alte MBR-Reparaturansätze, "
            "muss aber zur tatsächlichen Partitionierung passen."
        ),
        commands=("bcdboot C:\\Windows /l de-de /f UEFI",),
        run_mode="copy_only",
        risk="hoch",
        estimated_time="kurz, aber kritisch",
        when_to_use="Bei beschädigtem EFI/BCD-Startmanager, meist aus WinRE oder einem Rettungsmedium.",
        notes=("Bei expliziter EFI-Partition vorher Laufwerksbuchstaben korrekt zuweisen, z. B. S:.",),
    ),
    CommandSpec(
        id="advanced_startup",
        category="Boot & Wiederherstellung",
        title="Erweiterte Startoptionen öffnen",
        short="Startet Windows direkt in die erweiterten Wiederherstellungsoptionen.",
        description=(
            "Dieser Befehl startet Windows neu und öffnet die erweiterten Startoptionen. Dort erreichst du Starthilfe, Eingabeaufforderung, Systemwiederherstellung und weitere Reparaturpfade."
        ),
        commands=("shutdown /r /o /t 0",),
        run_mode="terminal",
        risk="mittel",
        estimated_time="Neustart sofort",
        when_to_use="Wenn Boot-Reparaturen, abgesicherter Modus oder Wiederherstellungsoptionen benötigt werden.",
        notes=("Alle offenen Arbeiten vorher speichern.",),
    ),
    CommandSpec(
        id="rstrui",
        category="Boot & Wiederherstellung",
        title="Systemwiederherstellung starten",
        short="Öffnet die klassische Windows-Systemwiederherstellung.",
        description=(
            "rstrui.exe öffnet die Systemwiederherstellung, sofern Wiederherstellungspunkte vorhanden sind. Das kann nach Treiber-/Updateproblemen helfen."
        ),
        commands=("rstrui.exe",),
        shell="external",
        admin_required=False,
        run_mode="terminal",
        risk="mittel",
        estimated_time="Benutzergeführt",
        when_to_use="Nach problematischen Treiberinstallationen, Updates oder Softwareänderungen.",
    ),

    CommandSpec(
        id="windows_repair_install",
        category="Boot & Wiederherstellung",
        title='Windows 11: Jetzt neu installieren (Hilfe)',
        short='Öffnet eine Anleitung zur Reparatur-Neuinstallation über Windows Update.',
        description='Diese Hilfe führt zu Einstellungen → System → Wiederherstellung. Unter „Probleme mithilfe von Windows Update beheben“ kann Windows 11 die vorhandene Version erneut installieren und Systemdateien sowie Komponenten reparieren. Apps, persönliche Dateien und Einstellungen bleiben dabei erhalten. Das Tool öffnet nur die Einstellungsseite; die Neuinstallation bestätigst du selbst in Windows.',
        when_to_use='Wenn Windows noch startet, aber gezielte Reparaturen wie DISM und SFC das Problem nicht lösen.',
        commands=("ms-settings:recovery",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="Benutzergeführt",
        notes=('https://support.microsoft.com/en-us/windows/deployment/install-upgrade/fix-issues-by-reinstalling-the-current-version-of-windows',),
    ),

    CommandSpec(
        id="system_protection",
        category="Boot & Wiederherstellung",
        title="Computerschutz öffnen",
        short="Öffnet den Windows-Dialog Computerschutz für Systemschutz und Wiederherstellungspunkte.",
        description=(
            "systempropertiesprotection.exe öffnet den klassischen Windows-Bereich Computerschutz. Dort können Systemschutz, "
            "Speicherplatz, manuelle Wiederherstellungspunkte und Systemwiederherstellung geprüft oder verwaltet werden."
        ),
        commands=("systempropertiesprotection.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn Systemschutz geprüft, aktiviert oder ein Wiederherstellungspunkt manuell erstellt werden soll.",
        notes=(
            "Der Dialog selbst ändert noch nichts automatisch.",
            "Deskmodder nennt als klassischen Alternativaufruf auch sysdm.cpl ,4.",
            "Änderungen im geöffneten Windows-Dialog bewusst prüfen.",
        ),
    ),

    CommandSpec(
        id="powercfg_batteryreport",
        category="Energie & Akku",
        title="Battery Report erstellen",
        short="Erstellt einen ausführlichen Akku-Zustandsbericht als HTML-Datei.",
        description=(
            "powercfg /batteryreport erzeugt einen HTML-Bericht mit Akku-Kapazität, Ladezyklen, Nutzungsverlauf und geschätzter Laufzeit. "
            "Das ist besonders nützlich bei Laptops, Tablets und Geräten mit eingebautem Akku."
        ),
        commands=(f'if not exist "{POWERCFG_REPORT_DIR}" mkdir "{POWERCFG_REPORT_DIR}" & powercfg /batteryreport /output "{POWERCFG_REPORT_DIR / "battery-report.html"}" /duration 14',),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei kurzer Akkulaufzeit, Verdacht auf Akkuverschleiß, Gebrauchtgeräte-Prüfung oder zur Dokumentation des Akkuzustands.",
        notes=(f"Der Bericht wird unter {POWERCFG_REPORT_DIR / 'battery-report.html'} gespeichert.",),
    ),
    CommandSpec(
        id="powercfg_energy",
        category="Energie & Akku",
        title="Energy Report erstellen",
        short="Analysiert Energieprobleme etwa 60 Sekunden lang und erstellt einen HTML-Bericht.",
        description=(
            "powercfg /energy überwacht das System für eine kurze Zeit und meldet Energie-/Treiber-/Geräteprobleme, "
            "die Standby, Akkulaufzeit oder Energieverbrauch beeinflussen können."
        ),
        commands=(f'if not exist "{POWERCFG_REPORT_DIR}" mkdir "{POWERCFG_REPORT_DIR}" & powercfg /energy /duration 60 /output "{POWERCFG_REPORT_DIR / "energy-report.html"}"',),
        risk="niedrig",
        estimated_time="ca. 60 Sekunden",
        when_to_use="Bei hoher Akkubelastung, Lüfterlauf, Standby-Problemen, Energieverbrauch oder wenn ein Gerät den Energiesparmodus verhindert.",
        notes=("Während der Analyse das Gerät möglichst normal ruhen lassen.", "Der Bericht wird als energy-report.html im powercfg-Ordner gespeichert."),
    ),
    CommandSpec(
        id="powercfg_sleepstudy",
        category="Energie & Akku",
        title="Sleep Study erstellen",
        short="Erstellt einen Modern-Standby-/Schlafmodus-Bericht, sofern vom Gerät unterstützt.",
        description=(
            "powercfg /sleepstudy zeigt bei unterstützten Geräten, was während Modern Standby passiert: Energieverbrauch, Aktivitätsphasen, "
            "Treiber- oder Geräteaktivität und mögliche Akkuentladung im Standby."
        ),
        commands=(f'if not exist "{POWERCFG_REPORT_DIR}" mkdir "{POWERCFG_REPORT_DIR}" & powercfg /sleepstudy /output "{POWERCFG_REPORT_DIR / "sleepstudy-report.html"}"',),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden bis wenige Minuten",
        when_to_use="Wenn der Laptop im Standby Akku verliert, warm wird oder unerwartet aufwacht.",
        notes=("Nicht jedes Gerät unterstützt Sleep Study vollständig.",),
    ),
    CommandSpec(
        id="powercfg_sleepstates",
        category="Energie & Akku",
        title="Verfügbare Energiesparzustände anzeigen",
        short="Zeigt, welche Schlaf-/Standby-/Ruhezustände das Gerät unterstützt.",
        description=(
            "powercfg /a listet verfügbare und nicht verfügbare Schlafzustände. Das erklärt oft, warum S3, Ruhezustand oder Modern Standby verfügbar oder blockiert sind."
        ),
        commands=("powercfg /a",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei Standby-Problemen, fehlendem Ruhezustand, Modern-Standby-Fragen oder Laptop-Energieanalyse.",
    ),
    CommandSpec(
        id="powercfg_lastwake",
        category="Energie & Akku",
        title="Letzten Aufwecker anzeigen",
        short="Zeigt, welches Gerät oder Ereignis den PC zuletzt aufgeweckt hat.",
        description=(
            "powercfg /lastwake hilft bei unerwartetem Aufwachen aus Standby oder Ruhezustand. Die Ausgabe ist nicht immer vollständig, aber oft ein guter erster Hinweis."
        ),
        commands=("powercfg /lastwake",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn Laptop oder PC nachts aufwacht oder im Standby unerwartet aktiv wird.",
    ),
    CommandSpec(
        id="powercfg_waketimers",
        category="Energie & Akku",
        title="Aktive Wecktimer anzeigen",
        short="Listet geplante Timer, die Windows aus dem Energiesparmodus wecken können.",
        description=(
            "powercfg /waketimers zeigt geplante Aufgaben oder Timer, die das Gerät wecken dürfen. Häufig relevant bei Update-, Wartungs- oder Backup-Jobs."
        ),
        commands=("powercfg /waketimers",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn Windows unerwartet aus dem Standby aufwacht oder geplante Wartung vermutet wird.",
    ),
    CommandSpec(
        id="powercfg_requests",
        category="Energie & Akku",
        title="Energieanforderungen anzeigen",
        short="Zeigt Prozesse, Treiber oder Geräte, die Standby/Energiesparen verhindern.",
        description=(
            "powercfg /requests listet aktive Anforderungen, die Bildschirmabschaltung, Standby oder Energiesparen blockieren können. "
            "Das ist einer der wichtigsten Befehle bei Schlafmodus-Problemen."
        ),
        commands=("powercfg /requests",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn der PC nicht schlafen geht, der Bildschirm aktiv bleibt oder ein Prozess Energiezustände blockiert.",
    ),
    CommandSpec(
        id="powercfg_wake_armed",
        category="Energie & Akku",
        title="Geräte mit Aufweckberechtigung anzeigen",
        short="Listet Geräte, die den PC aus dem Energiesparmodus wecken dürfen.",
        description=(
            "powercfg /devicequery wake_armed zeigt Geräte mit aktiver Aufweckberechtigung, z. B. Maus, Tastatur, Netzwerkadapter oder USB-Geräte."
        ),
        commands=("powercfg /devicequery wake_armed",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn Maus, Netzwerkadapter oder USB-Geräte den PC unerwartet aufwecken.",
    ),
    CommandSpec(
        id="powercfg_current_scheme",
        category="Energie & Akku",
        title="Aktiven Energiesparplan anzeigen",
        short="Zeigt Details zum aktuell aktiven Energieplan.",
        description=(
            "powercfg /query SCHEME_CURRENT gibt viele Detailwerte des aktiven Energieplans aus. Das ist technisch, aber nützlich bei Spezialdiagnosen."
        ),
        commands=("powercfg /query SCHEME_CURRENT",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei Analyse von Energieprofilen, Displaytimeout, Standby-Zeiten oder Hersteller-Energieeinstellungen.",
    ),

    CommandSpec(
        id="reliability_monitor",
        category="Stabilität & Hardware",
        title="Zuverlässigkeitsverlauf öffnen",
        short="Zeigt Abstürze, Updatefehler und App-Probleme in einer Zeitachse.",
        description=(
            "perfmon /rel ist einer der nützlichsten Windows-Diagnosepunkte. Du siehst dort, wann Programme abgestürzt sind, Updates fehlgeschlagen sind oder Windows Fehler protokolliert hat."
        ),
        commands=("perfmon /rel",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Bei unklaren Abstürzen, App-Problemen oder wiederkehrenden Windows-Fehlern.",
    ),
    CommandSpec(
        id="eventviewer",
        category="Diagnose",
        title="Ereignisanzeige öffnen",
        short="Öffnet die Windows-Ereignisanzeige.",
        description=(
            "Die Ereignisanzeige enthält System-, Anwendungs-, Sicherheits- und Dienstprotokolle. Für tiefere Diagnose unverzichtbar."
        ),
        commands=("eventvwr.msc",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn du Fehlercodes, Abstürze, Treiberprobleme oder Dienstfehler genauer sehen willst.",
    ),
    CommandSpec(
        id="systeminfo",
        category="Diagnose",
        title="Systeminformationen ausgeben",
        short="Gibt Windows-Version, Build, Hotfixes und Systemdaten aus.",
        description=(
            "systeminfo erzeugt eine textbasierte Übersicht über Windows-Version, Build, BIOS, Speicher, Hotfixes und Systemlaufzeit."
        ),
        commands=("systeminfo",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Für Support, Dokumentation oder schnelle Systemübersicht.",
    ),
    CommandSpec(
        id="driverquery",
        category="Stabilität & Hardware",
        title="Treiberliste ausgeben",
        short="Listet installierte Treiber mit Details.",
        description=(
            "driverquery /v zeigt geladene und installierte Treiber ausführlicher an. Hilft bei Treiberdiagnose und Vergleich von Systemständen."
        ),
        commands=("driverquery /v",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei Treiberproblemen, Bluescreens oder Gerätefehlern als erster Überblick.",
    ),
    CommandSpec(
        id="memory_diagnostic",
        category="Stabilität & Hardware",
        title="Windows-Speicherdiagnose starten",
        short="Öffnet die Windows-RAM-Diagnose.",
        description=(
            "mdsched.exe startet die Windows-Speicherdiagnose. Der eigentliche Test läuft nach einem Neustart."
        ),
        commands=("mdsched.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="mittel",
        estimated_time="Neustart/Testlauf",
        when_to_use="Bei Bluescreens, Speicherfehlern, zufälligen Abstürzen oder Datenkorruption.",
        notes=("Alle offenen Arbeiten vorher speichern, wenn du den Neustart sofort auslöst.",),
    ),

    CommandSpec(
        id="dxdiag",
        category="Stabilität & Hardware",
        title="DirectX-Diagnose öffnen",
        short="Öffnet dxdiag für Grafik-, Sound- und DirectX-Basisdaten.",
        description=(
            "dxdiag.exe öffnet das Windows-DirectX-Diagnoseprogramm. Es zeigt System-, Anzeige-, Sound- und Eingabedaten "
            "und ist hilfreich bei Grafik-, Treiber-, Spiel-, Video- oder Audio-Problemen."
        ),
        commands=("dxdiag.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Bei Grafik-, DirectX-, Audio-, Video-, Spiel- oder Treiberproblemen.",
        notes=(
            "Der Dialog sammelt System- und Treiberinformationen.",
            "Beim Weitergeben der gespeicherten dxdiag-Ausgabe persönliche Systemdetails prüfen.",
        ),
    ),
    CommandSpec(
        id="performance_monitor",
        category="Stabilität & Hardware",
        title="Leistungsüberwachung öffnen",
        short="Öffnet die Windows-Leistungsüberwachung.",
        description=(
            "perfmon.exe öffnet die Windows-Leistungsüberwachung. Dort können Leistungsindikatoren für CPU, RAM, Datenträger, "
            "Netzwerk und Prozesse beobachtet werden. Das bleibt bewusst ein sicherer Diagnose-Einstieg, kein aktiver Netzwerk-Eingriff."
        ),
        commands=("perfmon.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn Systemlast, Engpässe oder ungewöhnliche Leistungswerte genauer beobachtet werden sollen.",
        notes=(
            "Noch kein Stresstest.",
            "Für spätere 1.5-Runden als Grundlage für echte Stabilitäts- und Belastungsdiagnosen vorgesehen.",
        ),
    ),

    CommandSpec(
        id="resource_monitor",
        category="Stabilität & Hardware",
        title="Ressourcenmonitor öffnen",
        short="Öffnet den Windows-Ressourcenmonitor für CPU, RAM, Datenträger und Netzwerk.",
        description=(
            "resmon.exe öffnet den Windows-Ressourcenmonitor. Dort lassen sich CPU-, Arbeitsspeicher-, Datenträger- "
            "und Netzwerkaktivität detaillierter beobachten als im normalen Task-Manager."
        ),
        commands=("resmon.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Bei hoher Last, hängenden Prozessen, Datenträgeraktivität, RAM-Druck oder Netzwerkauffälligkeiten.",
        notes=(
            "Reiner Diagnoseöffner.",
            "Kein Stresstest und keine Reparaturautomatik.",
        ),
    ),
    CommandSpec(
        id="system_diagnostics_report",
        category="Stabilität & Hardware",
        title="Windows-Systemdiagnosebericht starten",
        short="Startet den Windows-Systemdiagnosebericht über perfmon /report.",
        description=(
            "perfmon /report startet einen Windows-Systemdiagnosebericht. Windows sammelt kurz Leistungs- und Systemdaten "
            "und zeigt danach einen Bericht mit Warnungen, Basisdaten und möglichen Auffälligkeiten."
        ),
        commands=("perfmon /report",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="etwa 60 Sekunden",
        when_to_use="Wenn ein kurzer Windows-naher Gesundheits- und Leistungsbericht gewünscht ist.",
        notes=(
            "Der Bericht kann je nach System etwas dauern.",
            "Falls Windows erhöhte Rechte verlangt, die App als Administrator starten.",
            "Kein Belastungstest.",
        ),
    ),
    CommandSpec(
        id="dxdiag_report",
        category="Stabilität & Hardware",
        title="DirectX-Diagnosebericht speichern",
        short="Speichert einen dxdiag-Bericht als TXT-Datei im Sioni-Diagnoseordner.",
        description=(
            "Dieser Eintrag erstellt per dxdiag.exe einen Textbericht mit DirectX-, Anzeige-, Sound-, Eingabe- und Treiberinformationen "
            "und legt ihn im App-Datenordner unter dxdiag_reports ab."
        ),
        commands=(f"$stamp=Get-Date -Format 'yyyyMMdd_HHmmss'; $dir={_powershell_path_literal(DXDIAG_REPORT_DIR)}; New-Item -ItemType Directory -Force -Path $dir | Out-Null; $file=Join-Path $dir ('dxdiag_' + $stamp + '.txt'); Start-Process -FilePath dxdiag.exe -ArgumentList '/t', $file -Wait; Write-Host ('DirectX-Diagnosebericht: ' + $file); Start-Process explorer.exe $dir",),
        shell="powershell",
        admin_required=False,
        run_mode="terminal",
        risk="niedrig",
        estimated_time="einige Sekunden bis Minuten",
        when_to_use="Wenn Grafik-, Audio-, Spiel-, Video- oder DirectX-Probleme dokumentiert werden sollen.",
        notes=(
            "Beim Weitergeben des Berichts persönliche Systemdetails prüfen.",
            "Der Befehl öffnet nach Abschluss den Berichtordner.",
        ),
    ),

    CommandSpec(
        id="device_driver_check",
        category="Stabilität & Hardware",
        title="Geräte- & Treibercheck",
        short="Prüft Gerätefehler, deaktivierte Geräte, unbekannte Geräte und auffällige Treiberstände.",
        description=(
            "Öffnet ein eigenes Sioni-Fenster für eine read-only Geräte- und Treiberanalyse. "
            "Der Check liest Windows-Geräteinformationen und signierte Treiberdaten aus, erstellt eine verständliche Zusammenfassung "
            "und speichert TXT-/JSON-Berichte im App-Datenordner."
        ),
        commands=("In-App-Modul: Geräte- & Treibercheck",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="einige Sekunden bis etwa 1 Minute",
        when_to_use="Bei unbekannten Geräten, Treiberproblemen, Grafik-/Audio-/Netzwerkfehlern oder nach Windows-/Treiberupdates.",
        notes=(
            "Read-only: Es werden keine Treiber installiert, entfernt oder geändert.",
            "Der Bericht enthält Geräte-, Treiber- und Systemdetails; vor dem Weitergeben prüfen.",
            "Alte Treiber sind nicht automatisch falsch. Entscheidend sind Gerät, Fehlerbild und Herstellerstand.",
        ),
    ),


    CommandSpec(
        id="event_log_analysis",
        category="Stabilität & Hardware",
        title="Windows-Fehleranalyse",
        short="Wertet kritische Windows-Ereignisse, Hardware-/Treiberhinweise und Update-/Dienstfehler verständlich aus.",
        description=(
            "Öffnet ein eigenes Sioni-Fenster für eine read-only Ereignisprotokoll-Analyse. "
            "Die Funktion liest System-, Anwendungs- und Setup-Protokolle der letzten Tage aus, erkennt typische Muster wie Kernel-Power, BugCheck, WHEA, Datenträger-, Grafiktreiber-, Dienst- und Updatehinweise "
            "und erzeugt daraus eine vorsichtige, verständliche Zusammenfassung mit TXT-/JSON-Bericht."
        ),
        commands=("In-App-Modul: Windows-Fehleranalyse",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="einige Sekunden bis etwa 1 Minute",
        when_to_use="Bei unerwarteten Neustarts, Bluescreens, Treiberabstürzen, Datenträgerhinweisen, Updateproblemen oder schwer erklärbarer Instabilität.",
        notes=(
            "Read-only: Es werden keine Ereignisprotokolle gelöscht und keine Reparaturbefehle ausgeführt.",
            "Einzelne Ereignisse sind nicht automatisch kritisch. Entscheidend sind Muster, Häufung und zeitlicher Zusammenhang.",
            "Der Bericht enthält System- und Ereignisdetails; vor dem Weitergeben prüfen.",
        ),
    ),

    CommandSpec(
        id="hardware_suspicion_preview",
        category="Stabilität & Hardware",
        title="Hardware-Stabilitätscheck",
        short="Öffnet das In-App-Modul mit transparenter CPU-, RAM- und GPU/VRAM-Verdachtsbewertung.",
        description=(
            "Öffnet ein eigenes Sioni-Fenster für einen kontrollierten Hardware-Stabilitätscheck. "
            "Das Modul führt eine kurze CPU-Last, einen begrenzten RAM-Prüfmuster-Test und eine GPU-/Treiberhinweis-Auswertung aus "
            "und erzeugt daraus eine vorsichtige, begründete Verdachtsbewertung mit Empfehlungen."
        ),
        commands=("In-App-Modul: Hardware-Stabilitätscheck",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="mittel",
        estimated_time="etwa 1 bis 3 Minuten",
        when_to_use="Wenn Abstürze, Bluescreens, Grafiktreiber-Resets, zufällige Neustarts oder unerklärliche Instabilität grob eingegrenzt werden sollen.",
        notes=(
            "Preview: liefert Verdachtsrichtungen, keine absolute Defekt-Diagnose.",
            "Läuft als eigenes Fenster mit Testdauer-Auswahl, Fortschritt, Abbruch, Live-Monitor, Badges, Gesamtbewertung, Begründungen und Berichtsexport.",
            "Noch kein vollständiger Memtest-Ersatz.",
            "Noch kein echter VRAM/GDDR6-Stresstest.",
            "Während des Tests andere Arbeiten speichern und starke Hintergrundlast vermeiden. Für eine erste Analyse reicht Kurz; bei schwer greifbaren Fehlern Standard oder Erweitert verwenden.",
        ),
    ),

    CommandSpec(
        id="ipconfig_all",
        category="Netzwerk",
        title="Netzwerkdetails ausgeben",
        short="Zeigt Adapter, IP-Adressen, Gateway, DNS und DHCP-Informationen.",
        description=(
            "ipconfig /all ist eine reine Diagnoseausgabe. Sie zeigt die komplette lokale Netzwerkbasis und ist oft der schnellste Weg, "
            "falsche DNS-Server, fehlendes Gateway oder DHCP-Probleme zu erkennen."
        ),
        commands=("ipconfig /all",),
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn Netzwerkdaten für Support, Fehlersuche oder Dokumentation gebraucht werden.",
    ),
    CommandSpec(
        id="component_cleanup_resetbase",
        category="Windows Update",
        title="Komponentenstore bereinigen: ResetBase",
        short="Entfernt alte Komponentenstände endgültiger; Updates lassen sich danach nicht mehr einzeln zurückrollen.",
        description=(
            "DISM /ResetBase ist eine starke Bereinigung des Komponentenstores. Der Befehl kann Speicher freigeben, nimmt dir aber die Möglichkeit, "
            "ältere installierte Updates einzeln zu deinstallieren. Darum ist er bewusst als hohes Risiko markiert."
        ),
        commands=("DISM /Online /Cleanup-Image /StartComponentCleanup /ResetBase",),
        risk="hoch",
        estimated_time="mehrere Minuten bis länger",
        when_to_use="Nur auf stabilen Systemen, wenn Speicherbereinigung wirklich gewünscht ist und Update-Rollback nicht mehr benötigt wird.",
        notes=("Vorher Backup oder Wiederherstellungspunkt sinnvoll.", "Nicht als Standard-Reparatur verwenden."),
    ),
    CommandSpec(
        id="system_reset",
        category="Boot & Wiederherstellung",
        title="Windows-Zurücksetzen öffnen",
        short="Öffnet den Windows-Dialog zum Zurücksetzen/Reparieren des PCs.",
        description=(
            "systemreset öffnet die Windows-Funktion zum Zurücksetzen des PCs. Das ist keine kleine Reparatur, sondern ein größerer Wiederherstellungspfad."
        ),
        commands=("systemreset",),
        shell="external",
        admin_required=False,
        run_mode="terminal",
        risk="hoch",
        estimated_time="Benutzergeführt",
        when_to_use="Erst wenn DISM, SFC, Update-Reparatur und gezielte Diagnose nicht mehr reichen.",
        notes=("Vorher vollständiges Backup erstellen.", "Optionen im Windows-Dialog genau prüfen."),
    ),
    CommandSpec(
        id="plain_restart",
        category="Boot & Wiederherstellung",
        title="Windows sofort neu starten",
        short="Startet Windows sofort neu.",
        description=(
            "Ein sauberer Neustart ist nach vielen Reparaturen notwendig, besonders nach Winsock-/TCP-IP-Reset, SFC-Reparaturen oder geplanten CHKDSK-Läufen."
        ),
        commands=("shutdown /r /t 0",),
        shell="external",
        admin_required=False,
        run_mode="terminal",
        risk="mittel",
        estimated_time="sofort",
        when_to_use="Nach abgeschlossenen Reparaturbefehlen, wenn Windows einen Neustart benötigt.",
        notes=("Alle offenen Arbeiten vorher speichern.",),
    ),

    CommandSpec(
        id="quick_safe_mode",
        category="Soforthilfe",
        title="Abgesicherten Modus starten",
        short="Zeigt die Anleitung und startet nach Bestätigung zu den Windows-Startoptionen neu.",
        description=(
            "Windows startet zunächst in die erweiterten Startoptionen. Wähle dort Problembehandlung → "
            "Erweiterte Optionen → Starteinstellungen → Neu starten und anschließend 4/F4 oder 5/F5. "
            "Dieser Helfer setzt keinen dauerhaften abgesicherten Start und erzwingt kein Schließen von Programmen."
        ),
        commands=("shutdown /r /o /t 0",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="mittel",
        estimated_time="Benutzergeführt",
        when_to_use="Wenn du Windows-Probleme mit nur den grundlegenden Treibern und Diensten eingrenzen möchtest.",
        notes=("Vorher Arbeiten speichern, Kontokennwort und gegebenenfalls BitLocker-Wiederherstellungsschlüssel bereithalten.",),
    ),

    CommandSpec(
        id="quick_graphics_reset",
        category="Soforthilfe",
        title="Grafiktreiber neu initialisieren",
        short="Löst die Windows-Systemfunktion Win+Ctrl+Shift+B aus, ohne den PC neu zu starten.",
        description=(
            "Diese Soforthilfe löst denselben Windows-Systemhotkey Win+Ctrl+Shift+B aus, den man auch von Hand drücken kann. "
            "Windows stößt damit die Grafik-/Displaywiederherstellung an. Der Bildschirm kann kurz flackern oder schwarz werden. "
            "Es wird kein Herstellerwerkzeug gestartet und kein Treiber installiert oder entfernt."
        ),
        commands=("Win + Ctrl + Shift + B (Windows-Systemhotkey)",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei schwarzem oder flackerndem Bild, einer festhängenden Darstellung oder wenn die Grafik nach Standby/Treiberproblemen nicht sauber reagiert.",
        notes=(
            "Kein Treiberupdate und keine Neuinstallation; es wird nur die Windows-Grafik-/Displaywiederherstellung angestoßen.",
            "Offene Programme bleiben normalerweise bestehen, der Bildschirm kann aber kurz schwarz werden oder flackern.",
        ),
    ),
    CommandSpec(
        id="quick_audio_restart",
        category="Soforthilfe",
        title="Windows-Audio neu starten",
        short="Startet den Windows-Audiodienst kontrolliert neu.",
        description=(
            "Startet den Windows-Dienst Audiosrv neu, ohne Windows komplett neu zu booten. Das kann helfen, wenn die Tonausgabe "
            "plötzlich fehlt, Geräte nicht sauber wechseln oder die Windows-Audioschicht hängt."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; $svc=Get-Service -Name 'Audiosrv'; "
            "if ($svc.Status -eq 'Running') { Restart-Service -Name 'Audiosrv' -Force } else { Start-Service -Name 'Audiosrv' }; "
            "Get-Service -Name 'Audiosrv' | Select-Object Name,Status",
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Wenn Windows plötzlich keinen Ton mehr ausgibt, Audioausgänge hängen oder ein Gerätewechsel nicht sauber übernommen wird.",
        notes=(
            "Die Tonausgabe wird kurz unterbrochen.",
            "Wenn der Dienst sofort wieder ausfällt, Treiber, Geräte-Manager und Ereignisanzeige prüfen.",
        ),
    ),
    CommandSpec(
        id="quick_print_spooler_restart",
        category="Soforthilfe",
        title="Druckdienst neu starten",
        short="Startet die Windows-Druckwarteschlange neu, ohne Druckaufträge zu löschen.",
        description=(
            "Startet den Dienst Spooler kontrolliert neu. Das hilft oft, wenn Drucker als offline erscheinen oder die Warteschlange nicht mehr reagiert. "
            "Vorhandene Druckaufträge werden bei dieser Soforthilfe bewusst nicht gelöscht."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; $svc=Get-Service -Name 'Spooler'; "
            "if ($svc.Status -eq 'Running') { Restart-Service -Name 'Spooler' -Force } else { Start-Service -Name 'Spooler' }; "
            "Get-Service -Name 'Spooler' | Select-Object Name,Status",
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Wenn Druckaufträge hängen, ein Drucker nicht reagiert oder die Windows-Druckwarteschlange feststeckt.",
        notes=(
            "Diese Aktion löscht keine Druckaufträge.",
            "Bei einem beschädigten einzelnen Druckjob kann danach eine gezielte Bereinigung der Warteschlange nötig sein.",
        ),
    ),
    CommandSpec(
        id="quick_time_resync",
        category="Soforthilfe",
        title="Windows-Zeit neu synchronisieren",
        short="Startet bei Bedarf den Windows-Zeitdienst und stößt eine neue Zeitsynchronisierung an.",
        description=(
            "Prüft den Windows-Zeitdienst W32Time, startet ihn bei Bedarf und führt anschließend w32tm /resync aus. "
            "Das ändert keinen Zeitserver und keine Domänenrichtlinie, sondern stößt nur eine erneute Synchronisierung an."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; $svc=Get-Service -Name 'W32Time'; "
            "if ($svc.Status -ne 'Running') { Start-Service -Name 'W32Time' }; "
            '& "$env:SystemRoot\\System32\\w32tm.exe" /resync; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }',
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei falscher Uhrzeit, Problemen mit Zertifikaten/Anmeldung oder wenn die Windows-Zeit sichtbar hinterherläuft.",
        notes=(
            "Die konfigurierte Zeitquelle wird nicht verändert.",
            "In Firmennetzen kann eine Richtlinie die zulässige Zeitquelle vorgeben.",
        ),
    ),
    CommandSpec(
        id="quick_hardware_rescan",
        category="Soforthilfe",
        title="Hardwareänderungen neu erkennen",
        short="Lässt Windows mit PnPUtil erneut nach Geräteänderungen suchen.",
        description=(
            "pnputil /scan-devices stößt eine erneute Plug-and-Play-Erkennung an. Das kann helfen, wenn neu angeschlossene oder wieder aktivierte Geräte "
            "nicht sofort auftauchen. Es werden dabei keine Treiberpakete gelöscht oder automatisch ersetzt."
        ),
        commands=("pnputil /scan-devices",),
        shell="cmd",
        run_mode="capture",
        admin_required=True,
        risk="niedrig",
        estimated_time="Sekunden bis wenige Minuten",
        when_to_use="Wenn ein neu angeschlossenes Gerät, Monitor, USB-Gerät oder andere Hardware nach einer Änderung nicht sauber erkannt wird.",
        notes=(
            "Es wird nur nach Hardwareänderungen gesucht; keine Treiber werden deinstalliert.",
            "Bei weiter fehlenden Geräten anschließend Geräte-Manager und Geräte- & Treibercheck verwenden.",
        ),
    ),
    CommandSpec(
        id="quick_clipboard_clear",
        category="Soforthilfe",
        title="Aktuelle Zwischenablage leeren",
        short="Leert den aktuell kopierten Inhalt der Windows-Zwischenablage.",
        description=(
            "Leert den aktuell aktiven Inhalt der Windows-Zwischenablage direkt über Qt. Das kann bei festhängendem Copy/Paste oder bewusstem Entfernen "
            "des gerade kopierten Inhalts helfen. Der Windows-Zwischenablageverlauf unter Win+V wird dabei nicht gelöscht."
        ),
        commands=("Aktuelle Windows-Zwischenablage leeren",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn Copy/Paste mit einem festhängenden Inhalt Probleme macht oder der aktuell kopierte Inhalt bewusst entfernt werden soll.",
        notes=(
            "Der Verlauf unter Win+V bleibt erhalten.",
            "Nach dem Leeren kann der zuvor kopierte Inhalt nicht mehr normal mit Strg+V eingefügt werden.",
        ),
    ),

    CommandSpec(
        id="quick_network_adapters_restart",
        category="Soforthilfe",
        title="Aktive Netzwerkadapter neu starten",
        short="Startet aktive physische Netzwerkadapter kontrolliert neu; die Verbindung wird kurz unterbrochen.",
        description=(
            "Ermittelt aktive physische Netzwerkadapter über Get-NetAdapter und startet genau diese mit Restart-NetAdapter neu. "
            "Windows deaktiviert und reaktiviert die Adapter dabei kurz. VPN- und andere rein virtuelle Adapter werden nicht absichtlich ausgewählt."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; $adapters=@(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' }); "
            "if ($adapters.Count -eq 0) { Write-Error 'Kein aktiver physischer Netzwerkadapter gefunden.'; exit 2 }; "
            "$names=@($adapters | Select-Object -ExpandProperty Name); "
            "Write-Host ('Netzwerkadapter werden neu gestartet: ' + ($names -join ', ')); "
            "$adapters | Restart-NetAdapter -Confirm:$false -ErrorAction Stop; Start-Sleep -Seconds 2; "
            "$up=@(Get-NetAdapter -Physical | Where-Object { $names -contains $_.Name -and $_.Status -eq 'Up' }); if ($up.Count -ne $names.Count) { throw 'Adapter status' }; $up | Select-Object Name,InterfaceDescription,Status",
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Wenn Ethernet oder WLAN trotz grundsätzlich korrekter Konfiguration hängt und ein kompletter Windows-Neustart vermieden werden soll.",
        notes=(
            "Die Netzwerkverbindung wird während des Neustarts kurz unterbrochen.",
            "Nicht während Downloads, Remote-Sitzungen, VPN-Arbeiten oder laufenden Netzwerkübertragungen starten.",
            "Es werden keine Adaptereinstellungen, IP-Konfigurationen oder Treiberpakete gelöscht.",
        ),
    ),
    CommandSpec(
        id="quick_search_service_restart",
        category="Soforthilfe",
        title="Windows-Suchdienst neu starten",
        short="Startet den Windows-Suchdienst WSearch neu, ohne den Suchindex zu löschen.",
        description=(
            "Startet den Dienst Windows Search (WSearch) neu beziehungsweise startet ihn, wenn er gestoppt ist. "
            "Der vorhandene Suchindex wird dabei nicht gelöscht oder neu aufgebaut."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; $svc=Get-Service -Name 'WSearch'; "
            "if ($svc.Status -eq 'Running') { Restart-Service -Name 'WSearch' -Force -ErrorAction Stop } "
            "else { Start-Service -Name 'WSearch' -ErrorAction Stop }; "
            "Get-Service -Name 'WSearch' | Select-Object Name,Status",
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn die Windows-Suche oder Indizierung hängt, Ergebnisse nicht aktualisiert werden oder der Suchdienst nicht sauber reagiert.",
        notes=(
            "Der Suchindex wird nicht gelöscht.",
            "Wenn die Suche danach weiter fehlerhaft ist, Indizierungsoptionen und Windows-Ereignisse gezielt prüfen.",
        ),
    ),
    CommandSpec(
        id="quick_update_services_restart",
        category="Soforthilfe",
        title="Windows Update und BITS neu starten",
        short="Startet Windows Update und den intelligenten Hintergrundübertragungsdienst neu, ohne Update-Caches zu verändern.",
        description=(
            "Startet nur die Dienste Windows Update (wuauserv) und BITS neu beziehungsweise startet sie, wenn sie gestoppt sind. "
            "SoftwareDistribution, catroot2 und andere Update-Daten werden dabei nicht umbenannt, gelöscht oder zurückgesetzt."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; $names=@('BITS','wuauserv'); "
            "foreach ($name in $names) { $svc=Get-Service -Name $name -ErrorAction Stop; "
            "if ($svc.Status -eq 'Running') { Restart-Service -Name $name -Force -ErrorAction Stop } "
            "else { Start-Service -Name $name -ErrorAction Stop } }; "
            "Get-Service -Name $names | Select-Object Name,Status",
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Wenn Windows Update oder Downloads über BITS hängen, aber ein vollständiger Update-Reset noch nicht nötig ist.",
        notes=(
            "Laufende Update- oder BITS-Übertragungen werden kurz unterbrochen.",
            "Nicht während einer aktiven Updateinstallation ausführen.",
            "Diese Soforthilfe verändert keine Update-Cacheordner.",
        ),
    ),
    CommandSpec(
        id="quick_wlan_report",
        category="Soforthilfe",
        title="WLAN-Fehlerbericht erstellen",
        short="Erstellt den Windows-Drahtlosnetzwerkbericht und öffnet den aktuellen HTML-Bericht.",
        description=(
            "Führt den Windows-Befehl netsh wlan show wlanreport aus. Windows erstellt daraus einen HTML-Bericht mit WLAN-Ereignissen, "
            "Verbindungssitzungen und Adapterinformationen der letzten Tage. Wenn der Standardbericht vorhanden ist, wird er anschließend geöffnet."
        ),
        commands=(
            "$ErrorActionPreference='Stop'; & \"$env:SystemRoot\\System32\\netsh.exe\" wlan show wlanreport; "
            "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; "
            "$report=Join-Path $env:ProgramData 'Microsoft\\Windows\\WlanReport\\wlan-report-latest.html'; "
            "if (Test-Path -LiteralPath $report) { Write-Host ('WLAN-Bericht: ' + $report); Start-Process -FilePath $report } "
            "else { Write-Warning ('WLAN-Bericht wurde erzeugt, Standarddatei aber nicht gefunden: ' + $report) }",
        ),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei instabilem WLAN, wiederkehrenden Verbindungsabbrüchen, Authentifizierungsproblemen oder zur nachvollziehbaren WLAN-Diagnose.",
        notes=(
            "Der Bericht ist Diagnose; WLAN-Profile und Einstellungen werden nicht verändert.",
            "Der Bericht kann Netzwerk-, Adapter- und Verbindungsdetails enthalten; vor dem Weitergeben prüfen.",
        ),
    ),


    CommandSpec(
        id="quick_display_mode",
        category="Soforthilfe",
        title="Bildschirmmodus auswählen",
        short="Öffnet die Windows-Auswahl für PC-Bildschirm, Duplizieren, Erweitern oder zweiten Bildschirm.",
        description=(
            "Öffnet DisplaySwitch.exe und damit die eingebaute Windows-Auswahl für den Projektions-/Mehrbildschirmmodus. "
            "Es wird kein Modus automatisch erzwungen; die Auswahl bleibt beim Benutzer."
        ),
        commands=("DisplaySwitch.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn ein zweiter Monitor, Fernseher oder Projektor falsch angesteuert wird oder der gewünschte Mehrbildschirmmodus schnell gewählt werden soll.",
        notes=("Die Anzeige kann beim Umschalten kurz flackern.", "Es werden keine Treiber oder dauerhaften Anzeigeprofile verändert."),
    ),
    CommandSpec(
        id="quick_wlan_status",
        category="Soforthilfe",
        title="WLAN-Status anzeigen",
        short="Zeigt aktuelle WLAN-Verbindung, Signal, Kanal und Übertragungsraten an.",
        description=(
            "Zeigt mit netsh wlan show interfaces den aktuellen WLAN-Status an, darunter SSID, Signalstärke, Kanal, Funktyp sowie Sende- und Empfangsrate. "
            "Die Abfrage verändert keine WLAN-Einstellungen."
        ),
        commands=("netsh wlan show interfaces",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei schwachem WLAN, unerwartet niedriger Datenrate, falschem Access Point oder zur schnellen Kontrolle der aktiven Funkverbindung.",
        notes=("Reine Diagnose; Profile und Verbindungseinstellungen bleiben unverändert.",),
    ),
    CommandSpec(
        id="quick_wlan_driver_info",
        category="Soforthilfe",
        title="WLAN-Treiberinformationen anzeigen",
        short="Zeigt WLAN-Treiber, unterstützte Funktypen und Adapterfähigkeiten an.",
        description=(
            "Zeigt mit netsh wlan show drivers Informationen zum WLAN-Treiber und zu unterstützten Funkstandards/Funktionen. "
            "Das ist eine reine Diagnose und installiert oder aktualisiert keinen Treiber."
        ),
        commands=("netsh wlan show drivers",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn geprüft werden soll, welche WLAN-Standards und Funktionen der installierte Adaptertreiber tatsächlich unterstützt.",
        notes=("Keine Treiberänderung; reine Anzeige.",),
    ),
    CommandSpec(
        id="quick_dns_register",
        category="Soforthilfe",
        title="DNS-Registrierung erneuern",
        short="Stößt die dynamische DNS-Registrierung des Computers neu an.",
        description=(
            "Führt ipconfig /registerdns aus. Windows stößt damit die dynamische Registrierung der konfigurierten DNS-Namen erneut an. "
            "IP-Adressen, DNS-Server und Adaptereinstellungen werden dabei nicht zurückgesetzt."
        ),
        commands=("ipconfig /registerdns",),
        shell="cmd",
        run_mode="capture",
        admin_required=True,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn ein Rechner nach Netzwerk-/Namensänderungen im lokalen oder Domänen-DNS nicht korrekt aufgelöst wird.",
        notes=("Kein DNS-Flush und kein DHCP-Renew; nur erneute DNS-Registrierung.",),
    ),
    CommandSpec(
        id="quick_winhttp_proxy_show",
        category="Soforthilfe",
        title="WinHTTP-Proxy anzeigen",
        short="Zeigt die aktuelle WinHTTP-Proxykonfiguration ohne Änderungen an.",
        description=(
            "Zeigt mit netsh winhttp show proxy die systemweite WinHTTP-Proxykonfiguration. Das hilft bei Update-, Dienst- und Verbindungsproblemen, "
            "ohne den Proxy zurückzusetzen oder zu verändern."
        ),
        commands=("netsh winhttp show proxy",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn Browser funktionieren, Windows-Dienste oder Update-Komponenten aber unerwartete Proxy-/Verbindungsprobleme zeigen.",
        notes=("Reine Anzeige; für einen bewussten Reset gibt es bereits den separaten WinHTTP-Proxy-Reset.",),
    ),
    CommandSpec(
        id="quick_route_table",
        category="Soforthilfe",
        title="Routingtabelle anzeigen",
        short="Zeigt die aktuelle IPv4-/IPv6-Routingtabelle des Rechners an.",
        description=(
            "Führt route print aus und zeigt die aktiven Routen und Schnittstellen. Das ist besonders hilfreich bei VPN-, Gateway- und Mehradapterproblemen. "
            "Es werden keine Routen hinzugefügt oder gelöscht."
        ),
        commands=("route print",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei falschem Gateway, VPN-Routing, mehreren Netzwerkadaptern oder wenn Datenverkehr über die falsche Schnittstelle läuft.",
        notes=("Reine Diagnose; Routingtabelle wird nicht verändert.",),
    ),
    CommandSpec(
        id="quick_arp_table",
        category="Soforthilfe",
        title="ARP-Tabelle anzeigen",
        short="Zeigt bekannte lokale IPv4-Nachbarn und deren MAC-Adressen an.",
        description=(
            "Führt arp -a aus und zeigt den aktuellen ARP-Cache. Damit lassen sich lokale IPv4-Nachbarn und die zugeordneten MAC-Adressen nachvollziehen. "
            "Der ARP-Cache wird nicht geleert oder verändert."
        ),
        commands=("arp -a",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Bei lokalen Erreichbarkeitsproblemen, doppelten IP-Adressen oder zur schnellen Kontrolle bekannter Geräte im lokalen IPv4-Netz.",
        notes=("Reine Anzeige; keine ARP-Einträge werden gelöscht.",),
    ),
    CommandSpec(
        id="quick_net_connections",
        category="Soforthilfe",
        title="Netzwerkverbindungen und Ports anzeigen",
        short="Zeigt aktive TCP/UDP-Endpunkte sowie die zugehörigen Prozess-IDs an.",
        description=(
            "Führt netstat -ano aus. Angezeigt werden aktive Verbindungen, lauschende Ports und die zugehörigen Prozess-IDs. "
            "Es werden keine Verbindungen getrennt und keine Prozesse beendet."
        ),
        commands=("netstat -ano",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden",
        when_to_use="Wenn geprüft werden soll, welche Ports offen sind, welche Verbindungen bestehen oder welche PID hinter einer Verbindung steckt.",
        notes=("Reine Diagnose; zur Zuordnung einer PID kann anschließend der Task-Manager verwendet werden.",),
    ),
    CommandSpec(
        id="quick_sound_panel",
        category="Soforthilfe",
        title="Klassische Sound-Einstellungen öffnen",
        short="Öffnet direkt die klassische Windows-Verwaltung für Wiedergabe- und Aufnahmegeräte.",
        description=(
            "Öffnet mmsys.cpl über die Windows-Systemsteuerung. Dort lassen sich Wiedergabe-, Aufnahme-, Sound- und Kommunikationsgeräte direkt prüfen. "
            "Sioni ändert dabei selbst keine Audioeinstellung."
        ),
        commands=("control.exe mmsys.cpl",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn Ausgabegerät, Mikrofon, Standardgerät oder klassische Audioeigenschaften schnell kontrolliert werden sollen.",
        notes=("Änderungen erfolgen nur, wenn sie anschließend bewusst im Windows-Dialog vorgenommen werden.",),
    ),
    CommandSpec(
        id="quick_network_panel",
        category="Soforthilfe",
        title="Netzwerkadapter öffnen",
        short="Öffnet direkt die klassische Windows-Ansicht der Netzwerkverbindungen.",
        description=(
            "Öffnet ncpa.cpl und damit die klassische Liste der Windows-Netzwerkadapter. Sioni nimmt beim Öffnen keine Änderung vor; "
            "Adapter können dort anschließend bewusst geprüft oder verwaltet werden."
        ),
        commands=("control.exe ncpa.cpl",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn Adapterstatus, Eigenschaften, IPv4/IPv6-Bindungen oder mehrere Netzwerkverbindungen schnell kontrolliert werden sollen.",
        notes=("Reiner Schnellzugriff; Änderungen erfolgen nur nach bewusster Bedienung des Windows-Dialogs.",),
    ),

    CommandSpec(
        id="quick_calc",
        category="Schnellzugriff & Wartung",
        title="Taschenrechner öffnen",
        short="Öffnet den Windows-Taschenrechner.",
        description="calc.exe startet den Windows-Taschenrechner. Das ist kein Reparaturbefehl, aber ein praktischer Schnellzugriff aus der Werkzeugzentrale.",
        commands=("calc.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn du schnell den Windows-Taschenrechner brauchst, ohne ihn im Startmenü zu suchen.",
    ),
    CommandSpec(
        id="quick_notepad",
        category="Schnellzugriff & Wartung",
        title="Editor öffnen",
        short="Öffnet den Windows-Editor.",
        description="notepad.exe öffnet den Windows-Editor. Praktisch für schnelle Notizen, Logauszüge oder Befehle, die man vor dem Ausführen prüfen möchte.",
        commands=("notepad.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Für schnelle Notizen, Logauszüge oder zum Zwischenspeichern von Befehlen.",
    ),
    CommandSpec(
        id="quick_winver",
        category="Schnellzugriff & Wartung",
        title="Windows-Version anzeigen",
        short="Öffnet den klassischen Windows-Versionsdialog.",
        description="winver.exe zeigt die installierte Windows-Version und Build-Informationen in einem kompakten Dialog an.",
        commands=("winver.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn du schnell prüfen möchtest, welche Windows-Version bzw. welcher Build installiert ist.",
    ),
    CommandSpec(
        id="quick_taskmgr",
        category="Schnellzugriff & Wartung",
        title="Task-Manager öffnen",
        short="Öffnet den Windows Task-Manager.",
        description="taskmgr.exe öffnet den Task-Manager für Prozesse, Autostart, Dienste, Leistung und laufende Apps. Hinweis: Der oft vertippte Name taskmg.exe ist falsch; korrekt ist taskmgr.exe.",
        commands=("taskmgr.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Bei hängenden Programmen, hoher CPU-/RAM-Auslastung oder zur schnellen Prozessprüfung.",
    ),
    CommandSpec(
        id="quick_regedit",
        category="Schnellzugriff & Wartung",
        title="Registrierungs-Editor öffnen",
        short="Öffnet regedit.exe.",
        description="Der Registrierungs-Editor ist ein mächtiges Windows-Werkzeug. Er wird nur geöffnet; Änderungen daran können Windows beschädigen und sollten bewusst erfolgen.",
        commands=("regedit.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="mittel",
        estimated_time="sofort",
        when_to_use="Nur wenn du gezielt Registry-Werte prüfen oder dokumentiert ändern musst.",
        notes=("Keine Registry-Werte auf Verdacht ändern.", "Vor Änderungen Export/Backup des betroffenen Schlüssels erstellen."),
    ),
    CommandSpec(
        id="quick_restart_explorer",
        category="Schnellzugriff & Wartung",
        title="Explorer neu starten",
        short="Beendet explorer.exe und startet ihn direkt neu.",
        description="Dieser Befehl startet die Windows-Shell/Explorer neu. Das kann helfen, wenn Taskleiste, Startmenü, Desktop oder Explorer hängen, ohne den ganzen PC neu zu starten.",
        commands=("taskkill /f /im explorer.exe & start explorer.exe",),
        shell="cmd",
        run_mode="capture",
        admin_required=False,
        risk="mittel",
        estimated_time="Sekunden",
        when_to_use="Wenn Taskleiste, Desktop, Startmenü oder Explorer hängen bzw. nicht sauber aktualisieren.",
        notes=("Offene Explorer-Fenster können geschlossen werden.", "Nicht mit einem kompletten Windows-Neustart verwechseln."),
    ),
    CommandSpec(
        id="quick_shutdown_force",
        category="Schnellzugriff & Wartung",
        title="Windows sofort herunterfahren erzwingen",
        short="Fährt Windows sofort herunter und erzwingt das Schließen laufender Programme.",
        description="shutdown -s -f -t 0 fährt Windows sofort herunter. Durch /f werden Programme zwangsweise geschlossen. Das ist bewusst als hohes Risiko markiert.",
        commands=("shutdown -s -f -t 0",),
        shell="external",
        run_mode="terminal",
        admin_required=False,
        risk="hoch",
        estimated_time="sofort",
        when_to_use="Nur wenn ein sofortiges Herunterfahren wirklich gewünscht ist.",
        notes=("Ungespeicherte Daten können verloren gehen.", "Vorher alle offenen Arbeiten speichern."),
    ),
    CommandSpec(
        id="quick_restart_force",
        category="Schnellzugriff & Wartung",
        title="Windows sofort neu starten erzwingen",
        short="Startet Windows sofort neu und erzwingt das Schließen laufender Programme.",
        description="shutdown -r -f -t 0 startet Windows sofort neu. Durch /f werden Programme zwangsweise geschlossen. Das ist nützlich nach bestimmten Reparaturen, aber riskant für ungespeicherte Arbeit.",
        commands=("shutdown -r -f -t 0",),
        shell="external",
        run_mode="terminal",
        admin_required=False,
        risk="hoch",
        estimated_time="sofort",
        when_to_use="Nach Reparaturen oder wenn ein sofortiger Neustart wirklich beabsichtigt ist.",
        notes=("Ungespeicherte Daten können verloren gehen.", "Vorher alle offenen Arbeiten speichern."),
    ),
    CommandSpec(
        id="quick_cleanmgr",
        category="Schnellzugriff & Wartung",
        title="Datenträgerbereinigung öffnen",
        short="Öffnet cleanmgr.exe für die klassische Windows-Datenträgerbereinigung.",
        description=(
            "cleanmgr.exe startet die klassische Windows-Datenträgerbereinigung. "
            "Damit lassen sich temporäre Dateien, Papierkorb, alte Update-/Setup-Reste und weitere bereinigbare Windows-Dateien gezielt prüfen und entfernen."
        ),
        commands=("cleanmgr.exe",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="mittel",
        estimated_time="Sekunden bis Minuten",
        when_to_use="Wenn Windows-Laufwerke aufgeräumt oder temporäre Systemdateien kontrolliert bereinigt werden sollen.",
        notes=("Im Windows-Dialog genau prüfen, welche Dateikategorien gelöscht werden.", "Nicht blind alles markieren, wenn Downloads, Papierkorb oder alte Installationsdateien noch benötigt werden."),
    ),

    CommandSpec(
        id="screenshot_10s",
        category="Schnellzugriff & Wartung",
        title="Screenshot mit 10 Sekunden Verzögerung",
        short="Startet das Windows-Snipping-Tool mit 10 Sekunden Verzögerung.",
        description="Öffnet den Windows-Screenshotmodus mit einer Verzögerung von 10 Sekunden. Praktisch, wenn ein Menü, Dialog oder Fenster erst vorbereitet werden muss.",
        commands=("ms-screenclip:?delayInSeconds=10",),
        shell="external",
        run_mode="direct",
        admin_required=False,
        risk="niedrig",
        estimated_time="10 Sekunden",
        when_to_use="Wenn du für Support, Forum oder Dokumentation einen Screenshot vorbereiten möchtest.",
        notes=("Nach dem Countdown kann der gewünschte Bereich markiert werden.", "Der Screenshot liegt anschließend wie gewohnt in der Zwischenablage bzw. im Snipping-Workflow."),
    ),

    CommandSpec(
        id="winget_list",
        category="Schnellzugriff & Wartung",
        title="Installierte Programme per winget anzeigen",
        short="Listet installierte Programme, die winget erkennen kann.",
        description="winget list zeigt Programme und Pakete, die der Windows Package Manager erkennt. Praktisch für Übersicht, Updates und Support.",
        commands=("winget list",),
        shell="cmd",
        run_mode="terminal",
        admin_required=False,
        risk="niedrig",
        estimated_time="Sekunden bis Minuten",
        when_to_use="Wenn du installierte Programme auflisten oder prüfen möchtest, ob winget funktioniert.",
        notes=("winget ist nicht auf jedem älteren Windows automatisch vorhanden.",),
    ),
    CommandSpec(
        id="winget_upgrade_all",
        category="Schnellzugriff & Wartung",
        title="Alle winget-Updates starten",
        short="Startet Updates für alle über winget aktualisierbaren Programme.",
        description="winget upgrade --all aktualisiert erkannte Programme über den Windows Package Manager. Das kann lange dauern und Programme verändern, deshalb läuft es im Terminal.",
        commands=("winget upgrade --all",),
        shell="cmd",
        run_mode="terminal",
        admin_required=False,
        risk="mittel",
        estimated_time="mehrere Minuten bis länger",
        when_to_use="Wenn du installierte Programme gesammelt aktualisieren möchtest und mögliche Rückfragen im Terminal sehen willst.",
        notes=("Während des Updates können Installerfenster oder Rückfragen erscheinen.", "Nicht unbeaufsichtigt auf produktiven Systemen ausführen."),
    ),

    CommandSpec(
        id="cleanmgr_sageset",
        category="Erweiterte Wartung",
        title="Datenträgerbereinigung konfigurieren",
        short="Öffnet die erweiterte Cleanmgr-Auswahl für ein Sioni-Profil.",
        description=(
            "cleanmgr /sageset:1313 öffnet die klassische Datenträgerbereinigung mit erweiterten Auswahloptionen und speichert die Auswahl "
            "als Profilnummer 1313. Dadurch wird noch keine Bereinigung ausgeführt."
        ),
        commands=("cleanmgr /sageset:1313",),
        shell="cmd",
        run_mode="terminal",
        admin_required=False,
        risk="mittel",
        estimated_time="Benutzergeführt",
        when_to_use="Wenn eine wiederverwendbare erweiterte Bereinigungsauswahl vorbereitet werden soll.",
        notes=(
            "Dieser Schritt konfiguriert nur die Auswahl.",
            "Ausgeführt wird die Bereinigung erst mit dem Eintrag Erweiterte Datenträgerbereinigung ausführen.",
            "Profilnummer 1313 wird bewusst statt 65535 verwendet.",
        ),
    ),
    CommandSpec(
        id="cleanmgr_sagerun",
        category="Erweiterte Wartung",
        title="Datenträgerbereinigung ausführen",
        short="Startet die zuvor konfigurierte Cleanmgr-Auswahl.",
        description=(
            "cleanmgr /sagerun:1313 führt die zuvor mit /sageset:1313 gespeicherte Bereinigungsauswahl aus. "
            "Das kann temporäre Dateien und ausgewählte Windows-Bereinigungsbereiche entfernen."
        ),
        commands=("cleanmgr /sagerun:1313",),
        shell="cmd",
        run_mode="terminal",
        admin_required=False,
        risk="mittel",
        estimated_time="mehrere Minuten",
        when_to_use="Wenn die erweiterte Datenträgerbereinigung bewusst nach vorheriger Konfiguration gestartet werden soll.",
        notes=(
            "Vorher erst Erweiterte Datenträgerbereinigung konfigurieren ausführen.",
            "Nicht während großer Updates oder Installationen starten.",
            "Je nach Auswahl können Dateien endgültig entfernt werden.",
        ),
    ),
    CommandSpec(
        id="optimize_volume_analyze",
        category="Erweiterte Wartung",
        title="Laufwerke analysieren",
        short="Analysiert Windows-Volumes über Optimize-Volume ohne Optimierung.",
        description=(
            "Optimize-Volume -Analyze prüft Volumes und meldet, ob eine Optimierung sinnvoll erscheint. "
            "Dieser Eintrag führt noch keine Defragmentierung oder ReTrim-Optimierung aus."
        ),
        commands=("$ErrorActionPreference='Stop'; Get-Volume | Where-Object DriveLetter | ForEach-Object { Optimize-Volume -DriveLetter $_.DriveLetter -Analyze -Verbose }",),
        shell="powershell",
        run_mode="terminal",
        admin_required=True,
        risk="niedrig",
        estimated_time="Sekunden bis Minuten",
        when_to_use="Vor einer Laufwerksoptimierung oder zur Diagnose, ob Windows Optimierungsbedarf meldet.",
        notes=(
            "Analyse zuerst ausführen, Optimierung erst danach bewusst starten.",
            "Kann je nach Laufwerk und Berechtigung erhöhte Rechte benötigen.",
        ),
    ),
    CommandSpec(
        id="optimize_volume_auto",
        category="Erweiterte Wartung",
        title="Laufwerke Windows-gerecht optimieren",
        short="Optimiert Volumes über Optimize-Volume passend zum Laufwerkstyp.",
        description=(
            "Optimize-Volume optimiert erkannte Volumes über Windows-Bordmittel. Windows behandelt SSDs und HDDs unterschiedlich; "
            "SSDs werden nicht wie klassische Festplatten stumpf defragmentiert."
        ),
        commands=("$ErrorActionPreference='Stop'; Get-Volume | Where-Object DriveLetter | ForEach-Object { Optimize-Volume -DriveLetter $_.DriveLetter -Verbose }",),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="mittel",
        estimated_time="mehrere Minuten bis länger",
        when_to_use="Nach Bereinigung und Analyse, wenn Windows eine Optimierung sinnvoll erscheinen lässt.",
        notes=(
            "Nicht unnötig oft ausführen.",
            "Auf produktiven Systemen vorher offene Arbeiten speichern.",
            "Das ist bewusst Expertenmodus und nicht Teil normaler Standardreparaturen.",
        ),
    ),

    CommandSpec(
        id="eventlogs_backup",
        category="Erweiterte Wartung",
        title="Ereignisprotokolle sichern",
        short="Exportiert Windows-Ereignisprotokolle als EVTX-Dateien in einen Sioni-Backupordner.",
        description=(
            "Dieser Eintrag exportiert die vorhandenen Windows-Ereignisprotokolle mit wevtutil epl in einen Zeitstempelordner unter "
            "dem App-Datenordner unter eventlog_backup. Die Protokolle werden dabei nicht gelöscht."
        ),
        commands=(f"$stamp=Get-Date -Format 'yyyyMMdd_HHmmss'; $base={_powershell_path_literal(EVENTLOG_BACKUP_DIR)}; $dir=Join-Path $base $stamp; New-Item -ItemType Directory -Force -Path $dir | Out-Null; foreach($name in (wevtutil el)){{ $safe=$name -replace '[^a-zA-Z0-9_.-]', '_'; $target=Join-Path $dir ($safe + '.evtx'); try {{ wevtutil epl $name $target /ow:true; Write-Host ('OK: ' + $name) }} catch {{ Write-Host ('FEHLER: ' + $name + ' - ' + $_.Exception.Message) }} }}; Write-Host ('Exportordner: ' + $dir); Start-Process explorer.exe $dir",),
        shell="powershell",
        run_mode="terminal",
        admin_required=True,
        risk="mittel",
        estimated_time="mehrere Minuten",
        when_to_use="Vor dem Leeren von Ereignisprotokollen, vor größeren Wartungsaktionen oder wenn Protokolle für Support/Sicherheitsanalyse gesichert werden sollen.",
        notes=(
            "Dieser Eintrag löscht keine Ereignisprotokolle.",
            "Der Export kann je nach Anzahl und Größe der Protokolle dauern.",
            "Einzelne Protokolle können wegen Berechtigungen oder Zugriffszustand fehlschlagen; die Ausgabe nennt solche Fälle.",
            "Der Eintrag nutzt den nativen PowerShell-Runner der App, damit PowerShell-Variablen nicht durch cmd.exe beschädigt werden.",
        ),
    ),

    CommandSpec(
        id="eventlogs_clear_after_backup",
        category="Erweiterte Wartung",
        title="Ereignisprotokolle sichern und leeren",
        short="Exportiert Ereignisprotokolle und leert danach nur erfolgreich gesicherte Logs.",
        description=(
            "Dieser Experteneintrag exportiert Windows-Ereignisprotokolle zuerst als EVTX-Dateien in einen Zeitstempelordner. "
            "Nur Protokolle, deren Export erfolgreich war, werden anschließend mit wevtutil cl geleert."
        ),
        commands=(f"$stamp=Get-Date -Format 'yyyyMMdd_HHmmss'; $base={_powershell_path_literal(EVENTLOG_BACKUP_CLEAR_DIR)}; $dir=Join-Path $base $stamp; New-Item -ItemType Directory -Force -Path $dir | Out-Null; $exported=@(); foreach($name in (wevtutil el)){{ $safe=$name -replace '[^a-zA-Z0-9_.-]', '_'; $target=Join-Path $dir ($safe + '.evtx'); try {{ wevtutil epl $name $target /ow:false; if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $target -PathType Leaf) -or (Get-Item -LiteralPath $target).Length -le 0) {{ throw 'EVTX backup failed' }}; wevtutil gli $target /lf:true | Out-Null; if ($LASTEXITCODE -ne 0) {{ throw 'EVTX validation failed' }}; $exported += $name; Write-Host ('BACKUP OK: ' + $name) }} catch {{ throw ('BACKUP FEHLER: ' + $name + ' - ' + $_.Exception.Message) }} }}; Write-Host ('Gesicherte Protokolle: ' + $exported.Count); Write-Host 'Es werden nur erfolgreich exportierte Protokolle geleert.'; foreach($name in $exported){{ try {{ wevtutil cl $name; if ($LASTEXITCODE -ne 0) {{ throw 'Windows error' }}; Write-Host ('GELEERT: ' + $name) }} catch {{ throw ('LEEREN FEHLER: ' + $name + ' - ' + $_.Exception.Message) }} }}; Write-Host ('Exportordner: ' + $dir); Start-Process explorer.exe $dir",),
        shell="powershell",
        run_mode="capture",
        admin_required=True,
        risk="hoch",
        estimated_time="mehrere Minuten",
        when_to_use="Nur wenn Ereignisprotokolle bewusst bereinigt werden sollen und vorher ein lokales Backup erforderlich ist.",
        notes=(
            "Dieser Eintrag löscht Ereignisprotokolle nach erfolgreichem Export.",
            "Die App verlangt vor dem Start die Bestätigungsphrase PROTOKOLLE LEEREN.",
            "Nach dem Leeren fehlen alte Protokolldaten für Fehleranalyse, Support und Sicherheitsanalyse.",
            "Nicht als normale Wartung verwenden.",
        ),
    ),

    CommandSpec(
        id="windows_tools_folder",
        category="Systemwerkzeuge",
        title="Windows-Tools öffnen",
        short="Öffnet die klassische Windows-Werkzeugsammlung aus der Systemsteuerung.",
        description=(
            "Öffnet die Systemsteuerungsseite für Windows-Tools beziehungsweise Verwaltungstools. "
            "Dort liegen klassische Windows-Werkzeuge wie Ereignisanzeige, Aufgabenplanung, Dienste, Systeminformationen und weitere administrative Hilfsprogramme."
        ),
        commands=("control admintools",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn du schnell zur klassischen Sammlung der Windows-Verwaltungs- und Systemwerkzeuge möchtest.",
        notes=(
            "Unter Windows 11 heißt der Bereich Windows-Tools, unter Windows 10 oft Verwaltungstools.",
            "Der konkrete Inhalt kann je nach Windows-Version und Edition leicht variieren.",
        ),
    ),
    CommandSpec(
        id="control_panel_home",
        category="Systemwerkzeuge",
        title="Systemsteuerung öffnen",
        short="Öffnet die klassische Windows-Systemsteuerung.",
        description=(
            "Öffnet die klassische Systemsteuerung. Praktisch, wenn du nicht über die Windows-Einstellungen, "
            "sondern direkt zu den klassischen Verwaltungs- und Systembereichen möchtest."
        ),
        commands=("control",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn du schnell zur klassischen Systemsteuerung möchtest.",
    ),
    CommandSpec(
        id="system_information",
        category="Stabilität & Hardware",
        title="Systeminformationen öffnen",
        short="Öffnet msinfo32 mit detaillierten Systeminformationen.",
        description=(
            "Öffnet die Windows-Systeminformationen. Dort findest du Details zu Windows-Version, BIOS/UEFI, "
            "Hardware, Komponenten, Treibern und Systemumgebung."
        ),
        commands=("msinfo32.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Für Support, Diagnose, Hardware-/Treiberübersicht oder genaue Systemdaten.",
    ),
    CommandSpec(
        id="programs_features",
        category="Systemwerkzeuge",
        title="Programme und Features öffnen",
        short="Öffnet die klassische Ansicht zum Deinstallieren oder Ändern installierter Programme.",
        description=(
            "Öffnet die klassische Programme-und-Features-Seite. Hilfreich, wenn Programme sauber deinstalliert, "
            "Windows-Features geprüft oder klassische Softwareeinträge kontrolliert werden sollen."
        ),
        commands=("control appwiz.cpl",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn installierte Programme, klassische Windows-Features oder Deinstallationen geprüft werden sollen.",
        notes=("Vor Deinstallationen prüfen, ob die Software noch gebraucht wird.",),
    ),
    CommandSpec(
        id="system_properties_advanced",
        category="Systemwerkzeuge",
        title="Erweiterte Systemeinstellungen öffnen",
        short="Öffnet die klassischen erweiterten Systemeigenschaften.",
        description=(
            "Öffnet die erweiterten Systemeinstellungen. Dort liegen unter anderem Leistungsoptionen, Benutzerprofile, "
            "Starten und Wiederherstellen sowie Umgebungsvariablen."
        ),
        commands=("SystemPropertiesAdvanced.exe",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Für Umgebungsvariablen, Leistungsoptionen, Start-/Wiederherstellungsoptionen oder klassische Systemeigenschaften.",
        notes=("Änderungen an Umgebungsvariablen und Startoptionen nur bewusst durchführen.",),
    ),
    CommandSpec(
        id="device_manager",
        category="Stabilität & Hardware",
        title="Geräte-Manager öffnen",
        short="Öffnet die zentrale Ansicht für Hardware und Treiber.",
        description=(
            "Der Geräte-Manager zeigt erkannte Hardware, Treiberstatus, Fehlercodes und deaktivierte Geräte. Sehr nützlich bei USB-, Kamera-, Grafik-, Audio- und Netzwerkproblemen."
        ),
        commands=("devmgmt.msc",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Bei Treiberproblemen, unbekannten Geräten oder Hardwarefehlern.",
    ),
    CommandSpec(
        id="disk_management",
        category="Systemwerkzeuge",
        title="Datenträgerverwaltung öffnen",
        short="Öffnet die Windows-Verwaltung für Laufwerke, Partitionen und Laufwerksbuchstaben.",
        description=(
            "Die Datenträgerverwaltung hilft bei fehlenden Laufwerken, neuen Datenträgern, Laufwerksbuchstaben und Partitionsstatus."
        ),
        commands=("diskmgmt.msc",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="mittel",
        estimated_time="sofort",
        when_to_use="Wenn Laufwerke nicht sichtbar sind, Buchstaben fehlen oder Partitionen geprüft werden müssen.",
        notes=("Keine Partition löschen oder formatieren, solange Daten gebraucht werden.",),
    ),
    CommandSpec(
        id="services_console",
        category="Systemwerkzeuge",
        title="Diensteverwaltung öffnen",
        short="Öffnet services.msc für Windows-Dienste.",
        description=(
            "Die Diensteverwaltung zeigt Hintergrunddienste, Starttypen und Status. Für Update-, Netzwerk-, Drucker- und Sicherheitsdienst-Probleme hilfreich."
        ),
        commands=("services.msc",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="mittel",
        estimated_time="sofort",
        when_to_use="Wenn ein Windows-Dienst nicht startet oder ein Dienststatus geprüft werden soll.",
        notes=("Starttypen nicht blind ändern. Viele Dienste hängen voneinander ab.",),
    ),
    CommandSpec(
        id="task_scheduler",
        category="Systemwerkzeuge",
        title="Aufgabenplanung öffnen",
        short="Öffnet die Windows-Aufgabenplanung.",
        description=(
            "Die Aufgabenplanung zeigt geplante System-, Update-, Hersteller- und App-Aufgaben. Gut für Autostart-, Wartungs- und Update-Diagnose."
        ),
        commands=("taskschd.msc",),
        shell="external",
        admin_required=False,
        run_mode="direct",
        risk="niedrig",
        estimated_time="sofort",
        when_to_use="Wenn automatische Starts, Update-Jobs oder wiederkehrende Aufgaben untersucht werden sollen.",
    ),
)


def commands_for_category(category: str) -> list[CommandSpec]:
    return [cmd for cmd in COMMANDS if cmd.category == category]


def find_command(command_id: str) -> CommandSpec | None:
    for cmd in COMMANDS:
        if cmd.id == command_id:
            return cmd
    return None
