from __future__ import annotations

from dataclasses import dataclass, replace
import re

from .command_catalog import CommandSpec


@dataclass(frozen=True)
class OutputAnalysis:
    title: str
    level: str  # success | warning | error | info
    summary: str
    recommendation: str
    matched: tuple[str, ...] = ()


def _norm(text: str) -> str:
    return (text or "").replace("\x00", "").replace("’", "'").replace("‘", "'").lower()


def _has(text: str, *needles: str) -> bool:
    return any(" ".join(_norm(n).split()) in text for n in needles)


# Microsoft SFC result families (FR/ES/IT/PT). Selected UI language never affects parsing.
_SFC_LOCALIZED_RESULTS = {
    'violations': (
        r'windows[-\s]ressourcenschutz\s+hat\s+integrit[aä]tsverletzungen\s+gefunden',
        r'windows\s+resource\s+protection\s+found\s+integrity\s+violations',
        r'protection\s+des\s+ressources\s+windows\s+a\s+(?:trouv[eé]|d[eé]tect[eé])\s+des\s+violations\s+d.int[eé]grit[eé]',
        r'protecci[oó]n\s+de\s+recursos\s+de\s+windows\s+(?:encontr[oó]|ha\s+encontrado)\s+(?:infracciones|violaciones)\s+de\s+(?:la\s+)?integridad',
        r'protezione\s+(?:delle\s+)?risorse\s+di\s+windows\s*:?\s+(?:ha\s+trovato|(?:sono\s+state\s+)?trovate)\s+violazioni\s+di\s+integrit[aà]',
        r'prote(?:c[cç]|[cç])[aã]o\s+de\s+recursos\s+do\s+windows\s+encontrou\s+viola(?:ç[oõ]es|ç[aã]o)\s+de\s+integridade',
    ),
    'clean': ('aucune\\s+violation\\s+d.int[eé]grit[eé]', 'ninguna\\s+infracci[oó]n\\s+de\\s+(?:la\\s+)?integridad', 'non\\s+ha\\s+trovato\\s+violazioni', 'n[aã]o\\s+encontrou\\s+(?:(?:quaisquer|nenhuma)\\s+)?viola(?:ç[oõ]es|ç[aã]o)\\s+de\\s+integridade'),
    'repaired': ('fichiers\\s+endommag[eé]s\\s+et\\s+(?:a\\s+pu\\s+les\\s+r[eé]parer|les\\s+a\\s+r[eé]par[eé]s)', 'archivos\\s+da[nñ]ados\\s+y\\s+los\\s+repar[oó]', 'file\\s+danneggiati\\s+e\\s+(?:li\\s+ha\\s+(?:ripristinati|riparati)|ripristinati)', '(?:ficheiros|arquivos)\\s+(?:danificados|corrompidos)\\s+e\\s+(?:reparou-os|os\\s+reparou)'),
    'unable': ('(?:pas\\s+r[eé]ussi|pas\\s+pu).*?(?:tous\\s+les\\s+r[eé]parer|r[eé]parer\\s+certains)', 'no\\s+pudo\\s+(?:corregir|reparar)\\s+algunos', 'non\\s+[eè]\\s+stato\\s+possibile\\s+(?:correggerne|ripristinarne|ripararne)\\s+alcuni', 'n[aã]o\\s+conseguiu\\s+(?:corrigir|reparar)\\s+alguns'),
    'operation_failed': ('(?:pas\\s+r[eé]ussi|pas\\s+pu)\\s+[aà]\\s+effectuer\\s+l.op[eé]ration', 'no\\s+pudo\\s+realizar\\s+la\\s+operaci[oó]n', 'non\\s+[eè]\\s+riuscit[oa]\\s+a\\s+eseguire\\s+l.operazione', 'n[aã]o\\s+conseguiu\\s+efetuar\\s+a\\s+operaç[aã]o'),
}

def _localized_sfc_result(text: str, result: str) -> bool:
    return any(re.search(pattern, text) for pattern in _SFC_LOCALIZED_RESULTS[result])


def _tr(translator: object | None, key: str, default: str, **values: object) -> str:
    if translator is not None and hasattr(translator, "text"):
        try:
            return translator.text(key, default, **values)
        except Exception:
            pass
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def _error_code(text: str) -> str | None:
    # A zero status must not hide a later decimal or hexadecimal error.
    # Bound numeric tokens before int() to tolerate malformed/very long output.
    hex_codes: list[str] = re.findall(r"\b0x[0-9a-f]{6,8}\b", text, re.IGNORECASE)
    decimal_codes: list[str] = re.findall(r"\b(?:fehler|error)\s*:?\s*(\d{1,10})\b", text, re.IGNORECASE)
    for code in (*hex_codes, *decimal_codes):
        if int(code, 16 if code.lower().startswith("0x") else 10) != 0:
            return code
    return next(iter((*hex_codes, *decimal_codes)), None)


def _exit_code(text: str) -> int | None:
    matches = re.findall(r"\[Exitcode:\s*(-?\d+)\]", text, re.IGNORECASE)
    if not matches:
        return None
    try:
        return int(matches[-1])
    except Exception:
        return None


def _has_error_access_denied(text: str) -> bool:
    return _has(
        text,
        "zugriff verweigert",
        "access is denied",
        "access denied",
        "administratorrechte",
        "elevated permissions are required",
        "you must be an administrator",
        "requires elevation",
    )


def _has_reboot_pending_hint(text: str) -> bool:
    # Negative statements must not match their positive substring.
    normalized = " ".join(_norm(text).split())
    normalized = re.sub(
        r"\b(?:no\s+(?:(?:system\s+)?(?:restart|reboot)\s+is\s+required|pending\s+restart)"
        r"|kein(?:en)?\s+(?:(?:system)?neustart\s+ist\s+erforderlich|ausstehende[nr]?\s+neustart))\b",
        "", normalized,
    )
    return _has(
        normalized,
        "neustart ist erforderlich", "restart is required", "reboot is required",
        "pending restart", "ausstehender neustart",
    )



def _has_network_source_problem(text: str) -> bool:
    return _has(
        text,
        "0x800f081f",
        "0x800f0906",
        "0x800f0954",
        "the source files could not be downloaded",
        "quelldateien konnten nicht heruntergeladen werden",
        "windows update kann nicht kontaktiert werden",
        "cannot contact windows update",
    )



_UPDATE_RESET_WORKFLOW_IDS = frozenset({"update_reset", "update_repair_sequence"})


def _update_reset_blocked_analysis(admin_state: bool | None, matched: tuple[str, ...]) -> OutputAnalysis:
    recommendation = (
        "Dienste Windows Update, BITS, Kryptografiedienst und Windows Installer prüfen. Danach Update-Reset ggf. erneut ausführen."
        if admin_state is True
        else "App als Administrator starten und prüfen, ob Windows Update oder Sicherheitssoftware gerade Dateien sperrt."
    )
    return OutputAnalysis(
        "Windows-Update-Reset blockiert",
        "error",
        "Der Update-Reset wurde durch fehlende Rechte oder blockierte Dateien/Dienste behindert.",
        recommendation,
        matched,
    )


def _analyze_update_reset_workflow(
    spec: CommandSpec, text: str, code: int, admin_state: bool | None
) -> OutputAnalysis | None:
    """Prioritize reset-stage failures inside the combined update repair sequence.

    ``update_repair_sequence`` also contains DISM and SFC. A reset-stage
    ``Zugriff verweigert`` must therefore never be attributed to SFC merely
    because the command bundle contains ``sfc /scannow``.
    """
    if spec.id not in _UPDATE_RESET_WORKFLOW_IDS:
        return None

    if _has(
        text,
        "es wurde keine gültige antwort gegeben",
        "keine gültige antwort",
        "no valid response",
        "invalid response",
    ):
        return _update_reset_blocked_analysis(admin_state, ("Update services",))

    if _has_error_access_denied(text):
        return _update_reset_blocked_analysis(admin_state, ("Update reset access denied",))

    if code not in (0, None) and _has(
        text,
        "[update-cache-konflikt]",
        "[update-cache-zustand]",
        "[update-cache-rotation-fehler]",
    ):
        return OutputAnalysis(
            "Windows-Update-Reset mit Datei-/Ordnerhinweis",
            "warning",
            "Beim Umbenennen oder Zugriff auf Update-Cacheordner gab es Hinweise. Das kann passieren, wenn .old-Ordner schon existieren oder Pfade fehlen.",
            "SoftwareDistribution.old/catroot2.old prüfen. Danach Windows Update erneut testen oder Cacheordner manuell bereinigen.",
            ("Update cache folders",),
        )

    if code not in (0, None) and _has(
        text,
        "system kann die angegebene datei nicht finden",
        "cannot find the file specified",
        "existiert bereits",
        "already exists",
    ):
        return OutputAnalysis(
            "Windows-Update-Reset mit Datei-/Ordnerhinweis",
            "warning",
            "Beim Umbenennen oder Zugriff auf Update-Cacheordner gab es Hinweise. Das kann passieren, wenn .old-Ordner schon existieren oder Pfade fehlen.",
            "SoftwareDistribution.old/catroot2.old prüfen. Danach Windows Update erneut testen oder Cacheordner manuell bereinigen.",
            ("Update cache folders",),
        )

    if code not in (0, None) and spec.id == "update_reset":
        return OutputAnalysis(
            "Windows-Update-Reset mit Hinweisen beendet",
            "warning" if code > 0 else "error",
            "Mindestens ein Schritt im Update-Reset hat nicht sauber mit Exitcode 0 geendet.",
            "Prüfen, ob Dienste bereits gestoppt waren oder .old-Ordner existieren. Danach ggf. manuell bereinigen und erneut versuchen.",
            ("Update reset warning",),
        )
    return None


def _unconfirmed_result() -> OutputAnalysis:
    return OutputAnalysis(
        "Ergebnis nicht eindeutig bestätigt", "info",
        "Der Prozess wurde beendet, aber die Ausgabe bestätigt kein eindeutig auswertbares Ergebnis.",
        "Protokoll prüfen, bevor weitere Reparaturen gestartet werden. Exitcode 0 allein bestätigt keinen fehlerfreien Systemzustand.",
        ("Result unconfirmed",),
    )


def _analyze_dism_output(command_blob: str, text: str, code: int) -> OutputAnalysis | None:
    if _has(text, "der komponentenspeicher kann nicht repariert werden", "component store cannot be repaired", "non-repairable"):
        return OutputAnalysis(
            "DISM: Komponentenstore nicht reparierbar",
            "error",
            "DISM meldet eine nicht reparierbare Komponentenstore-Beschädigung.",
            "Inplace-Reparaturinstallation mit passender Windows-ISO prüfen oder Systemabbild/Backup verwenden. Vorher Diagnosepaket exportieren.",
            ("DISM non-repairable",),
        )

    if _has(text, "quelldateien konnten nicht gefunden werden", "source files could not be found", "0x800f081f"):
        return OutputAnalysis(
            "DISM: Quelldateien fehlen",
            "warning",
            "DISM konnte benötigte Reparaturdateien nicht finden.",
            "Internet/Windows Update prüfen oder eine passende Windows-ISO als Quelle verwenden. Danach DISM erneut ausführen.",
            ("DISM source missing",),
        )

    if _has_network_source_problem(text):
        return OutputAnalysis(
            "DISM: Quelle/Windows Update nicht erreichbar",
            "warning",
            "DISM konnte Reparaturdateien vermutlich nicht über Windows Update oder die konfigurierte Quelle beziehen.",
            "Internetverbindung, Proxy/WSUS-Richtlinien und Windows-Update-Dienste prüfen. Bei Bedarf passende ISO als Quelle verwenden.",
            ("DISM source/update",),
        )

    if _has(text, "fehler: 87", "error: 87"):
        return OutputAnalysis(
            "DISM: Option nicht erkannt",
            "error",
            "DISM meldet Fehler 87. Meist passt ein Parameter nicht zur Windows-Version oder Schreibweise.",
            "Windows-Version und Befehlskompatibilität prüfen. Unter Windows 7 sind einige /Cleanup-Image-Optionen nicht verfügbar.",
            ("DISM error 87",),
        )

    if _has(text, "0x800f0954"):
        return OutputAnalysis(
            "DISM: WSUS/Update-Quelle blockiert",
            "warning",
            "Fehler 0x800f0954 deutet häufig auf Probleme mit WSUS-/Windows-Update-Quellen hin.",
            "Windows Update/WSUS-Konfiguration prüfen oder temporär eine passende Installationsquelle/ISO verwenden.",
            ("0x800f0954",),
        )

    if _has(text, "der komponentenspeicher kann repariert werden", "component store is repairable", "beschädigung des komponentenspeichers wurde erkannt"):
        return OutputAnalysis(
            "DISM: Komponentenstore reparierbar",
            "warning",
            "DISM hat eine reparierbare Beschädigung des Komponentenstores erkannt.",
            "DISM RestoreHealth ausführen. Danach SFC /scannow starten und Windows neu starten.",
            ("DISM repairable",),
        )

    if _has(text, "es wurde keine komponentenspeicherbeschädigung erkannt", "no component store corruption detected", "no component store corruption"):
        return OutputAnalysis(
            "DISM: keine Komponentenstore-Beschädigung",
            "success",
            "DISM hat keine Beschädigung im Komponentenstore gemeldet.",
            "Bei weiter bestehenden Problemen SFC prüfen oder gezielt Update-/Treiber-/Datenträgerdiagnose starten.",
            ("DISM clean",),
        )

    if code in (0, 3010, 1641) and "/restorehealth" in command_blob and _has(text, "der wiederherstellungsvorgang wurde erfolgreich abgeschlossen", "the restore operation completed successfully", "operation completed successfully", "der vorgang wurde erfolgreich beendet", "the operation completed successfully"):
        return OutputAnalysis(
            "DISM: erfolgreich abgeschlossen",
            "success",
            "DISM meldet einen erfolgreichen Abschluss.",
            "Als nächsten Schritt SFC Systemdateien reparieren ausführen und danach Windows neu starten.",
            ("DISM success",),
        )
    return None


def _analyze_command_output(
    spec: CommandSpec, output: str, exit_code: int, *, admin_state: bool | None = None
) -> OutputAnalysis:
    """Interpret common Windows repair command output conservatively.

    Recognition is intentionally pattern-based. Unknown messages are not
    over-interpreted; the app gives a safe generic status instead.
    """
    line_text = _norm(output)
    text = " ".join(line_text.split())
    command_blob = "\n".join(spec.commands).lower()
    code = exit_code if exit_code is not None else (_exit_code(output) or 0)
    err = _error_code(output)

    if spec.id in ("update_reset", "update_repair_sequence"):
        if "[service-recovery-incomplete]" in text or "[service-journal-error]" in text:
            return OutputAnalysis(
                "Dienstwiederherstellung nicht vollständig bestätigt", "error",
                "Mindestens ein Dienstzustand oder das Wiederherstellungsprotokoll konnte nicht bestätigt werden. Ein erfolgreicher DISM-/SFC-Schritt hebt diesen Fehler nicht auf.",
                "Dienstwiederherstellungsprotokoll und betroffene Dienste prüfen. Keine erneute Reparatur starten, bevor der Zustand geklärt ist.", ("Service recovery incomplete",),
            )
        if "[service-snapshot-failed]" in text or "[update-cache-service-blocked]" in text:
            return OutputAnalysis(
                "Update-Reparatur aus Sicherheitsgründen begrenzt", "error",
                "Die Dienstzustände konnten nicht sicher erfasst werden oder die erforderlichen Dienste waren vor dem Cachezugriff nicht gestoppt.",
                "Den konkreten Diensthinweis im Protokoll prüfen. Die betroffenen Cacheordner wurden nicht verändert.", ("Service state guard",),
            )

    update_reset_analysis = _analyze_update_reset_workflow(spec, text, code, admin_state)
    if update_reset_analysis is not None:
        return update_reset_analysis

    # A later clean SFC result must never hide an earlier failed repair step.
    combined_repair = "dism" in command_blob and "sfc" in command_blob
    error_number = int(err, 16 if err.lower().startswith("0x") else 10) if err else 0
    if combined_repair and (code not in (0, 3010, 1641) or error_number != 0):
        return OutputAnalysis(
            "Vorgang nicht vollständig erfolgreich", "error",
            "Mindestens ein Schritt meldet einen Fehler. Eine spätere Erfolgsmeldung hebt diesen Fehler nicht auf.",
            "Protokoll speichern und die erste Fehlermeldung prüfen. Erst danach einen passenden weiteren Schritt wählen.",
            ("Repair step failed",),
        )

    if combined_repair:
        dism_result = _analyze_dism_output(command_blob, text, code)
        if dism_result is not None and dism_result.level in {"warning", "error"}:
            return dism_result

    # Check failures before a success from any other network substep.
    if any(token in command_blob for token in ("ipconfig", "netsh")) and _has_error_access_denied(text):
        return OutputAnalysis(
            "Netzwerkbefehl durch Zugriffsfehler blockiert", "error",
            "Die Ausgabe meldet einen verweigerten Zugriff. Ein erfolgreicher Teilschritt bestätigt nicht den gesamten Netzwerkbefehl.",
            "Protokoll und betroffenen Teilschritt prüfen. Administratorrechte, Richtlinien und blockierten Zugriff klären, bevor der Befehl erneut gestartet wird.",
            ("Network access denied",),
        )

    # Reset tools may print successful substeps and still report a failure with
    # process status zero. Names such as "Winsock" alone are not success evidence.
    if "netsh" in command_blob and (
        error_number != 0
        or _has(text, "unable to reset", "could not reset", "the following command was not found",
                "der folgende befehl wurde nicht gefunden")
        or re.search(r"(?:resetting|zurücksetzen)[^.\n]*?(?:failed|fehlgeschlagen)", line_text)
    ):
        return OutputAnalysis(
            "Vorgang nicht vollständig erfolgreich", "error",
            "Mindestens ein Schritt meldet einen Fehler. Eine spätere Erfolgsmeldung hebt diesen Fehler nicht auf.",
            "Protokoll speichern und die erste Fehlermeldung prüfen. Erst danach einen passenden weiteren Schritt wählen.",
            ("Execution failed",),
        )

    # SFC and powercfg have their own access-error messages below. All other
    # diagnostics must check denied access before interpreting any findings.
    if "sfc" not in command_blob and "powercfg" not in command_blob and _has_error_access_denied(text):
        return OutputAnalysis(
            "Administratorrechte fehlen", "error",
            "Die Ausgabe deutet auf fehlende Administratorrechte oder eine blockierte Erhöhung hin.",
            "App über 'Als Admin neu starten' starten und den Befehl erneut ausführen. Wenn das schon der Fall ist: Sicherheitssoftware/Richtlinien prüfen.",
            ("Adminrechte",),
        )

    # SFC
    if "sfc" in command_blob:
        if _has_error_access_denied(text):
            return OutputAnalysis(
                "Administratorrechte fehlen",
                "error",
                "SFC wurde wahrscheinlich ohne ausreichende Rechte oder durch eine Richtlinie blockiert.",
                "App über 'Als Admin neu starten' starten und SFC erneut ausführen.",
                ("Adminrechte",),
            )
        if _has(text, "windows-ressourcenschutz konnte den reparaturdienst nicht starten", "could not start the repair service"):
            return OutputAnalysis(
                "SFC: Reparaturdienst startet nicht",
                "error",
                "SFC konnte den Windows-Reparaturdienst nicht starten.",
                "Dienst 'Windows Modules Installer' bzw. TrustedInstaller prüfen und danach SFC erneut als Administrator starten.",
                ("TrustedInstaller",),
            )
        if _has(text, "windows-ressourcenschutz konnte den angeforderten vorgang nicht ausführen", "could not perform the requested operation") or _localized_sfc_result(text, "operation_failed"):
            return OutputAnalysis(
                "SFC: Vorgang konnte nicht ausgeführt werden",
                "error",
                "SFC konnte die Prüfung nicht sauber durchführen.",
                "Ausstehenden Neustart erledigen und ggf. im abgesicherten Modus oder in WinRE erneut prüfen.",
                ("SFC operation failed",),
            )

        if _has(text, "konnte einige der dateien nicht reparieren", "was unable to fix some", "unable to fix some") or _localized_sfc_result(text, "unable"):
            return OutputAnalysis(
                "SFC: nicht alles reparierbar",
                "warning",
                "SFC hat beschädigte Dateien gefunden, konnte aber nicht alles reparieren.",
                "DISM Komponentenstore reparieren ausführen, Windows neu starten und danach SFC erneut starten. CBS.log kann weitere Details enthalten.",
                ("SFC unable", "CBS.log"),
            )
        if _has(text, "windows-ressourcenschutz hat keine integritätsverletzungen gefunden", "did not find any integrity violations", "keine integritätsverletzungen gefunden") or _localized_sfc_result(text, "clean"):
            if combined_repair and dism_result is None:
                return _unconfirmed_result()
            return OutputAnalysis(
                "SFC: keine Systemdateifehler gefunden",
                "success",
                "Der Windows-Ressourcenschutz hat keine Integritätsverletzungen gemeldet.",
                "Kein weiterer SFC-Lauf nötig. Wenn das Problem weiterhin besteht, eher Treiber, Updates, Datenträger, Ereignisanzeige oder den Reparatur-Assistenten prüfen.",
                ("SFC clean",),
            )
        if _has(text, "beschädigte dateien gefunden und erfolgreich repariert", "found corrupt files and successfully repaired") or _localized_sfc_result(text, "repaired"):
            if combined_repair and dism_result is None:
                return _unconfirmed_result()
            return OutputAnalysis(
                "SFC: beschädigte Dateien repariert",
                "success",
                "SFC hat beschädigte Systemdateien gefunden und repariert.",
                "Windows neu starten und danach SFC optional erneut ausführen, um zu prüfen, ob alles sauber ist.",
                ("SFC repaired",),
            )
        if spec.id == "sfc_verifyonly" and _localized_sfc_result(text, "violations"):
            return OutputAnalysis(
                "SFC: Integritätsverletzungen gefunden",
                "warning",
                "Die Prüfung hat beschädigte Systemdateien gefunden. SFC nur prüfen hat keine Reparatur durchgeführt.",
                "Als nächsten Schritt SFC Systemdateien reparieren ausführen und danach das Ergebnis prüfen.",
                ("SFC violations",),
            )
        if _has(text, "details finden sie in der datei cbs.log", "details are included in the cbs.log"):
            return OutputAnalysis(
                "SFC: CBS.log enthält Details",
                "info",
                "SFC verweist auf die CBS.log-Datei. Dort stehen Detailinformationen zu geprüften oder reparierten Dateien.",
                "Wenn SFC Fehler meldet: DISM RestoreHealth starten, neu starten und SFC wiederholen. Für Detailanalyse CBS.log prüfen.",
                ("CBS.log",),
            )
        if combined_repair and code in (0, 3010, 1641):
            # Reaching this point means SFC supplied no recognized final result.
            # A preceding DISM success cannot confirm the entire repair chain.
            return _unconfirmed_result()
    # DISM
    if "dism" in command_blob:
        dism_result = _analyze_dism_output(command_blob, text, code)
        if dism_result is not None:
            if error_number != 0 and (dism_result.level == "success" or "DISM repairable" in dism_result.matched):
                return OutputAnalysis(
                    "Vorgang nicht vollständig erfolgreich", "error",
                    "Mindestens ein Schritt meldet einen Fehler. Eine spätere Erfolgsmeldung hebt diesen Fehler nicht auf.",
                    "Protokoll speichern und die erste Fehlermeldung prüfen. Erst danach einen passenden weiteren Schritt wählen.",
                    ("Execution failed",),
                )
            return dism_result

    # POWERCFG / Energie & Akku
    if "powercfg" in command_blob:
        if _has_error_access_denied(text):
            return OutputAnalysis(
                "Powercfg: Rechteproblem",
                "warning",
                "Der powercfg-Befehl wurde vermutlich durch fehlende Rechte oder Richtlinien eingeschränkt.",
                "App als Administrator starten oder den Befehl in einem administrativen Terminal wiederholen.",
                ("powercfg admin",),
            )
        report_command = any(option in command_blob for option in ("/batteryreport", "/energy", "/sleepstudy"))
        if report_command and (code == 0) and (
            _has(text, "not supported", "nicht unterstützt", "could not", "cannot", "konnte nicht", "failed", "fehlgeschlagen")
            or not _has(text, "saved", "gespeichert", "erstellt", "written", "geschrieben")
        ):
            return _unconfirmed_result()
        if _has(text, "battery life report saved", "battery-report.html", "akkulebensdauerbericht", "battery report"):
            return OutputAnalysis(
                "Battery Report erstellt",
                "success",
                "Der Akku-/Batteriebericht wurde erstellt.",
                "Bericht im powercfg-Ordner des aktuellen App-Datenpfads öffnen und Design Capacity mit Full Charge Capacity vergleichen.",
                ("batteryreport",),
            )
        if _has(text, "energy report saved", "energy-report.html", "energiebericht"):
            return OutputAnalysis(
                "Energy Report erstellt",
                "success",
                "Der Energiebericht wurde erstellt.",
                "Bericht öffnen und besonders Fehler/Warnungen zu Treibern, USB-Geräten, Energieanforderungen und Standby prüfen.",
                ("energyreport",),
            )
        if _has(text, "sleepstudy-report.html", "sleep study", "sleepstudy"):
            return OutputAnalysis(
                "Sleep Study erstellt",
                "success",
                "Der Sleep-Study-Bericht wurde erstellt oder die Sleep-Study-Ausgabe liegt vor.",
                "Bei Standby-Akkuverlust die aktiven Phasen und verursachenden Komponenten im Bericht prüfen.",
                ("sleepstudy",),
            )
        if _has(text, "not supported", "nicht unterstützt", "standby (s0", "standby (s3", "ruhezustand"):
            return OutputAnalysis(
                "Energiezustände ausgegeben",
                "info",
                "powercfg hat Informationen zu unterstützten bzw. nicht unterstützten Energiesparzuständen ausgegeben.",
                "Bei Standby-Problemen prüfen, ob Modern Standby, S3 oder Ruhezustand verfügbar bzw. durch Firmware/Treiber blockiert ist.",
                ("powercfg states",),
            )
        request_rows = [line.strip() for line in line_text.splitlines() if line.strip()
                        and not re.fullmatch(r"\s*(?:>\s*powercfg /requests|\[exitcode:\s*0\])\s*", line)]
        request_headers = {"display:", "system:", "awaymode:", "execution:", "perfboost:", "activelockscreen:"}
        empty_requests = (
            "/requests" in command_blob and bool(request_rows) and len(request_rows) % 2 == 0
            and all(request_rows[i] in request_headers
                    and request_rows[i + 1].rstrip(".") in {"none", "keine"}
                    for i in range(0, len(request_rows), 2))
        )
        empty_timers = "/waketimers" in command_blob and _has(text, "there are no active wake timers", "es sind keine aktiven reaktivierungszeitgeber", "keine aktiven wecktimer")
        if empty_requests or empty_timers:
            return OutputAnalysis(
                "Keine aktiven Energieblocker erkannt",
                "success",
                "Die powercfg-Ausgabe meldet keine auffälligen aktiven Anforderungen oder Timer.",
                "Wenn das Problem weiter besteht, Sleep Study, Ereignisanzeige oder Hersteller-/Treiberdiagnose prüfen.",
                ("powercfg none",),
            )
        if code == 0:
            return OutputAnalysis(
                "Powercfg-Ausgabe erstellt",
                "success",
                "Der powercfg-Befehl wurde ohne Prozessfehler beendet.",
                "Ausgabe bzw. HTML-Bericht prüfen. Bei Akku-/Standby-Problemen Battery Report, Energy Report und Sleep Study gemeinsam betrachten.",
                ("powercfg",),
            )

    # CHKDSK
    if "chkdsk" in command_blob:
        issue_text = re.sub(r"\b(?:no\s+errors\s+found|keine\s+fehler\s+gefunden|keine\s+beschädigten\s+cluster)\b", "", text)
        corrected = _has(text, "windows has made corrections", "windows hat korrekturen am dateisystem vorgenommen")
        bad_sectors = re.search(r"(?m)^\s*[1-9][\d., ]*\s+kb (?:in bad sectors|in fehlerhaften sektoren)", line_text)
        if corrected and not bad_sectors and _has(text, "no further action is required", "keine weiteren aktionen erforderlich"):
            return OutputAnalysis(
                "CHKDSK: Fehler gefunden oder korrigiert", "warning",
                "CHKDSK hat Hinweise auf Dateisystemprobleme, defekte Sektoren oder Korrekturen gemeldet.",
                "Wichtige Daten sichern. Danach neu starten und bei wiederholten Fehlern Datenträgerzustand/SMART prüfen.",
                ("CHKDSK corrected",),
            )
        if _has(issue_text, "windows has made corrections", "korrekturen vorgenommen", "korrekturen am dateisystem", "fehler in der masterdateitabelle", "errors found", "fehler gefunden", "beschädigte cluster", "windows found problems with the file system") or bad_sectors:
            return OutputAnalysis(
                "CHKDSK: Fehler gefunden oder korrigiert",
                "warning",
                "CHKDSK hat Hinweise auf Dateisystemprobleme, defekte Sektoren oder Korrekturen gemeldet.",
                "Wichtige Daten sichern. Danach neu starten und bei wiederholten Fehlern Datenträgerzustand/SMART prüfen.",
                ("CHKDSK issues",),
            )
        if _has(text, "windows hat das dateisystem überprüft und keine probleme festgestellt", "found no problems", "no further action is required", "keine weiteren aktionen erforderlich"):
            return OutputAnalysis(
                "CHKDSK: keine Dateisystemprobleme erkannt",
                "success",
                "Die Dateisystemprüfung meldet keine relevanten Fehler.",
                "Bei weiter bestehenden Problemen SMART-/Herstellerdiagnose, Ereignisanzeige oder Treiber prüfen.",
                ("CHKDSK clean",),
            )
        if _has(text, "volume is in use", "laufwerk wird verwendet", "beim nächsten neustart", "would you like to schedule", "möchten sie dieses volume überprüfen"):
            return OutputAnalysis(
                "CHKDSK: Prüfung beim Neustart erforderlich",
                "info",
                "Das Systemlaufwerk kann im laufenden Windows nicht vollständig repariert werden.",
                "Prüfung im Terminal bestätigen und Windows neu starten.",
                ("CHKDSK reboot",),
            )

    # Network
    if "ipconfig /flushdns" in command_blob:
        if _has(text, "dns-auflösungscache wurde geleert", "successfully flushed the dns resolver cache") or code == 0:
            return OutputAnalysis("DNS-Cache geleert", "success", "Der lokale DNS-Cache wurde geleert.", "Browser/Anwendung erneut testen. Falls das Problem bleibt: IP erneuern oder Netzwerk-Reset prüfen.", ("DNS flushed",))
    if "ipconfig /renew" in command_blob:
        if _has(text, "unable to contact your dhcp server", "dhcp-server kann nicht kontaktiert werden", "zeitüberschreitung", "timed out"):
            return OutputAnalysis("DHCP-Problem erkannt", "warning", "Die IP-Erneuerung konnte den DHCP-Server nicht erreichen oder ist abgelaufen.", "Router/DHCP prüfen, Netzwerkadapter neu verbinden, danach ggf. Winsock/TCP-IP-Reset ausführen.", ("DHCP",))
    if "ipconfig /release" in command_blob:
        if _has(text, "no operation can be performed", "kein vorgang kann", "media disconnected", "medium getrennt"):
            return OutputAnalysis("IP-Freigabe mit Hinweis", "warning", "Die IP-Freigabe konnte für mindestens einen Adapter nicht ausgeführt werden oder ein Adapter ist getrennt.", "Nur den aktiven Netzwerkadapter prüfen. Danach IP erneuern oder Netzwerkverbindung neu verbinden.", ("IP release warning",))
        if code == 0 and "ipconfig /renew" not in command_blob:
            return OutputAnalysis("IP-Adresse freigegeben", "success", "Die aktuelle IP-Konfiguration wurde freigegeben oder der Befehl lief ohne Prozessfehler durch.", "Danach IP-Adresse erneuern oder Netzwerkverbindung erneut testen.", ("IP release",))
    if "ipconfig /renew" in command_blob:
        if code == 0:
            return OutputAnalysis("IP-Adresse erneuert", "success", "Die IP-Konfiguration wurde erneuert oder der Befehl lief ohne Prozessfehler durch.", "Internet-/Netzwerkzugriff erneut testen.", ("IP renew",))
    if "winsock reset" in command_blob:
        if _has(text, "winsock", "zurückgesetzt", "successfully reset") or code == 0:
            return OutputAnalysis("Winsock zurückgesetzt", "success", "Der Winsock-Katalog wurde zurückgesetzt.", "Windows neu starten, damit die Änderung vollständig wirkt.", ("Winsock reset",))
    if "netsh int ip reset" in command_blob:
        if _has_error_access_denied(text):
            return OutputAnalysis("TCP/IP-Reset teilweise blockiert", "warning", "Der TCP/IP-Reset enthält Hinweise auf Zugriff verweigert oder blockierte Teilbereiche.", "Als Administrator ausführen. Wenn bereits Admin: Sicherheitssoftware/Richtlinien prüfen und nach Neustart erneut testen.", ("TCPIP access denied",))
        if _has(text, "zurücksetzen", "resetting", "ok!") or code == 0:
            return OutputAnalysis("TCP/IP-Reset ausgeführt", "success", "Der TCP/IP-Stack wurde zurückgesetzt oder der Befehl lief ohne Fehler durch.", "Windows neu starten und Netzwerkverbindung erneut prüfen.", ("TCPIP reset",))

    # Update service reset / service commands
    if "softwaredistribution" in command_blob or "wuauserv" in command_blob:
        if _has_error_access_denied(text):
            recommendation = (
                "Dienste Windows Update, BITS, Kryptografiedienst und Windows Installer prüfen. Danach Update-Reset ggf. erneut ausführen."
                if admin_state is True
                else "App als Administrator starten und prüfen, ob Windows Update oder Sicherheitssoftware gerade Dateien sperrt."
            )
            return OutputAnalysis(
                "Windows-Update-Reset blockiert",
                "error",
                "Der Update-Reset wurde durch fehlende Rechte oder blockierte Dateien/Dienste behindert.",
                recommendation,
                ("Update reset access denied",),
            )
        if _has(text, "dienstname ist ungültig", "service name is invalid", "dienst wurde nicht gestartet", "service has not been started"):
            return OutputAnalysis(
                "Windows-Update-Reset mit Diensthinweisen",
                "warning",
                "Mindestens ein Update-Dienst war nicht verfügbar, nicht gestartet oder anders konfiguriert.",
                "Dienste Windows Update, BITS, Kryptografiedienst und Windows Installer prüfen. Danach Update-Reset ggf. erneut ausführen.",
                ("Update services",),
            )
        if _has(text, "system kann die angegebene datei nicht finden", "cannot find the file specified", "existiert bereits", "already exists"):
            return OutputAnalysis(
                "Windows-Update-Reset mit Datei-/Ordnerhinweis",
                "warning",
                "Beim Umbenennen oder Zugriff auf Update-Cacheordner gab es Hinweise. Das kann passieren, wenn .old-Ordner schon existieren oder Pfade fehlen.",
                "SoftwareDistribution.old/catroot2.old prüfen. Danach Windows Update erneut testen oder Cacheordner manuell bereinigen.",
                ("Update cache folders",),
            )
        if code == 0:
            return OutputAnalysis(
                "Windows-Update-Reset ausgeführt",
                "success",
                "Der Update-Reset-Ablauf wurde ohne Prozessfehler beendet.",
                "Windows neu starten und danach Windows Update erneut suchen lassen. Falls Fehler bleiben: DISM/SFC prüfen.",
                ("Update reset",),
            )
        return OutputAnalysis(
            "Windows-Update-Reset mit Hinweisen beendet",
            "warning",
            "Mindestens ein Schritt im Update-Reset hat nicht sauber mit Exitcode 0 geendet.",
            "Prüfen, ob Dienste bereits gestoppt waren oder .old-Ordner existieren. Danach ggf. manuell bereinigen und erneut versuchen.",
            ("Update reset warning",),
        )

    # Generic hints after command-specific patterns.
    if _has_error_access_denied(text):
        return OutputAnalysis(
            "Administratorrechte fehlen",
            "error",
            "Die Ausgabe deutet auf fehlende Administratorrechte oder eine blockierte Erhöhung hin.",
            "App über 'Als Admin neu starten' starten und den Befehl erneut ausführen. Wenn das schon der Fall ist: Sicherheitssoftware/Richtlinien prüfen.",
            ("Adminrechte",),
        )

    if _has_reboot_pending_hint(text):
        return OutputAnalysis(
            "Neustart erforderlich",
            "warning",
            "Die Ausgabe deutet darauf hin, dass Windows einen Neustart erwartet oder ein Reparaturschritt erst nach dem Neustart abgeschlossen wird.",
            "Windows neu starten und danach denselben oder den nächsten empfohlenen Schritt erneut prüfen.",
            ("Neustart",),
        )

    if code not in (0, None) and err:
        return OutputAnalysis(
            "Fehlercode erkannt",
            "error",
            f"Der Befehl wurde mit Fehlercode {err} bzw. Exitcode {code} beendet.",
            "Fehlercode im Protokoll prüfen. Bei DISM/SFC zuerst Windows Update, Internetverbindung, ausstehenden Neustart und danach DISM RestoreHealth/SFC erneut prüfen.",
            (err,),
        )

    if code == 0 and ("sfc" in command_blob or any(option in command_blob for option in ("/checkhealth", "/scanhealth", "/restorehealth"))):
        return _unconfirmed_result()

    if code == 0:
        return OutputAnalysis(
            "Befehl ohne erkannten Fehler beendet",
            "success",
            "Der Prozess wurde mit Exitcode 0 beendet. Für diesen Befehl liegt keine speziellere Auswertung vor.",
            "Protokoll bei Bedarf prüfen. Wenn das ursprüngliche Problem bleibt, passenden Assistenten oder nächste Diagnosekategorie verwenden.",
            ("Exitcode 0",),
        )

    return OutputAnalysis(
        "Befehl mit Hinweis beendet",
        "warning" if code > 0 else "error",
        f"Der Prozess wurde mit Exitcode {code} beendet. Die Ausgabe wurde nicht eindeutig klassifiziert.",
        "Protokoll prüfen und bei wiederholtem Fehler Diagnosepaket exportieren.",
        (f"Exitcode {code}",),
    )



def restart_state(spec, analysis, output: str, code: int) -> str:
    """Evidence from this run only, not a global Windows restart assessment."""
    if code not in (0, 3010, 1641) or analysis.level == "error":
        return "unknown"
    if code in (3010, 1641) or "Neustart" in analysis.matched:
        return "required"
    if re.search(r"(?im)^\s*(?:a (?:system )?(?:restart|reboot) is required|"
                 r"(?:ein )?(?:system)?neustart ist erforderlich|"
                 r"you must restart|sie müssen .*neu starten)", output):
        return "required"
    if analysis.level == "success" and spec.id in {"winsock_reset", "tcpip_reset", "network_full_reset"}:
        return "required"
    if "SFC repaired" in analysis.matched or (analysis.level == "success" and spec.id in {"update_reset", "update_repair_sequence"}):
        return "recommended"
    return "not_reported"



def analyze_command_output(
    spec: CommandSpec, output: str, exit_code: int, *, admin_state: bool | None = None
) -> OutputAnalysis:
    analysis = _analyze_command_output(spec, output, exit_code, admin_state=admin_state)
    # Recovery failures remain the most important finding, even after cancellation.
    if set(analysis.matched) & {"Service recovery incomplete", "Service state guard"}:
        return analysis
    if exit_code < 0 and analysis.level == "error" and not any(mark.startswith("Exitcode ") for mark in analysis.matched):
        return replace(analysis, matched=tuple(dict.fromkeys((*analysis.matched, "Interrupted"))))
    if exit_code < 0:
        return OutputAnalysis(
            "Vorgang nicht abgeschlossen", "error",
            "Der Lauf wurde abgebrochen oder der Prozess ist fehlgeschlagen. Ein vollständiges Ergebnis liegt nicht vor.",
            "Prüfe das Protokoll. Bereits ausgeführte Änderungen werden durch einen Abbruch nicht rückgängig gemacht.",
            ("Interrupted",),
        )
    if exit_code not in (0, 3010, 1641) and (
        analysis.level == "success"
        or set(analysis.matched) & {"SFC violations", "Neustart"}
        or (spec.id in {"dism_checkhealth", "dism_scanhealth"} and "DISM repairable" in analysis.matched)
    ):
        return OutputAnalysis(
            "Vorgang nicht vollständig erfolgreich", "error",
            "Mindestens ein Schritt meldet einen Fehler. Eine spätere Erfolgsmeldung hebt diesen Fehler nicht auf.",
            "Protokoll speichern und die erste Fehlermeldung prüfen. Erst danach einen passenden weiteren Schritt wählen.",
            ("Execution failed",),
        )
    if exit_code not in (0, 3010, 1641) and not _has_error_access_denied(" ".join(_norm(output).split())) and (
        spec.id.startswith(('update_', 'dism_')) or spec.id == 'windows_update_interactive_scan'
    ):
        from .update_issue_help import REPORTED_CODES, extract_codes
        codes = tuple(code for code in extract_codes(output) if code in REPORTED_CODES)
        if codes:
            return OutputAnalysis(
                'Updatefehler verstehen', 'error',
                'Ein gemeldeter Update-Installationscode wurde erkannt. Der Code allein beweist keine bestimmte Ursache.',
                'Windows-Update-Spezialseite → Updatefehler verstehen öffnen. Updateverlauf und Microsoft-Hinweise prüfen, bevor weitere Reparaturen gestartet werden.',
                codes,
            )
    if restart_state(spec, analysis, output, exit_code) == "required":
        # Keep the recorded result, feedback and assistant on the same next step.
        analysis = replace(
            analysis,
            recommendation="Windows neu starten und danach denselben oder den nächsten empfohlenen Schritt erneut prüfen.",
            matched=tuple(dict.fromkeys((*analysis.matched, "Neustart"))),
        )
    return analysis


_OUTPUT_ANALYSIS_TEXT_KEYS = {
    "Administratorrechte fehlen": "output.analysis.phrase.001",
    "SFC wurde wahrscheinlich ohne ausreichende Rechte oder durch eine Richtlinie blockiert.": "output.analysis.phrase.002",
    "App über 'Als Admin neu starten' starten und SFC erneut ausführen.": "output.analysis.phrase.003",
    "SFC: keine Systemdateifehler gefunden": "output.analysis.phrase.004",
    "Der Windows-Ressourcenschutz hat keine Integritätsverletzungen gemeldet.": "output.analysis.phrase.005",
    "Kein weiterer SFC-Lauf nötig. Wenn das Problem weiterhin besteht, eher Treiber, Updates, Datenträger, Ereignisanzeige oder den Reparatur-Assistenten prüfen.": "output.analysis.phrase.006",
    "SFC: beschädigte Dateien repariert": "output.analysis.phrase.007",
    "SFC hat beschädigte Systemdateien gefunden und repariert.": "output.analysis.phrase.008",
    "Windows neu starten und danach SFC optional erneut ausführen, um zu prüfen, ob alles sauber ist.": "output.analysis.phrase.009",
    "SFC: nicht alles reparierbar": "output.analysis.phrase.010",
    "SFC hat beschädigte Dateien gefunden, konnte aber nicht alles reparieren.": "output.analysis.phrase.011",
    "DISM Komponentenstore reparieren ausführen, Windows neu starten und danach SFC erneut starten. CBS.log kann weitere Details enthalten.": "output.analysis.phrase.012",
    "SFC: CBS.log enthält Details": "output.analysis.phrase.013",
    "SFC verweist auf die CBS.log-Datei. Dort stehen Detailinformationen zu geprüften oder reparierten Dateien.": "output.analysis.phrase.014",
    "Wenn SFC Fehler meldet: DISM RestoreHealth starten, neu starten und SFC wiederholen. Für Detailanalyse CBS.log prüfen.": "output.analysis.phrase.015",
    "SFC: Reparaturdienst startet nicht": "output.analysis.phrase.016",
    "SFC konnte den Windows-Reparaturdienst nicht starten.": "output.analysis.phrase.017",
    "Dienst 'Windows Modules Installer' bzw. TrustedInstaller prüfen und danach SFC erneut als Administrator starten.": "output.analysis.phrase.018",
    "SFC: Vorgang konnte nicht ausgeführt werden": "output.analysis.phrase.019",
    "SFC konnte die Prüfung nicht sauber durchführen.": "output.analysis.phrase.020",
    "Ausstehenden Neustart erledigen und ggf. im abgesicherten Modus oder in WinRE erneut prüfen.": "output.analysis.phrase.021",
    "DISM: erfolgreich abgeschlossen": "output.analysis.phrase.022",
    "DISM meldet einen erfolgreichen Abschluss.": "output.analysis.phrase.023",
    "Als nächsten Schritt SFC Systemdateien reparieren ausführen und danach Windows neu starten.": "output.analysis.phrase.024",
    "DISM: keine Komponentenstore-Beschädigung": "output.analysis.phrase.025",
    "DISM hat keine Beschädigung im Komponentenstore gemeldet.": "output.analysis.phrase.026",
    "Bei weiter bestehenden Problemen SFC prüfen oder gezielt Update-/Treiber-/Datenträgerdiagnose starten.": "output.analysis.phrase.027",
    "DISM: Komponentenstore reparierbar": "output.analysis.phrase.028",
    "DISM hat eine reparierbare Beschädigung des Komponentenstores erkannt.": "output.analysis.phrase.029",
    "DISM RestoreHealth ausführen. Danach SFC /scannow starten und Windows neu starten.": "output.analysis.phrase.030",
    "DISM: Komponentenstore nicht reparierbar": "output.analysis.phrase.031",
    "DISM meldet eine nicht reparierbare Komponentenstore-Beschädigung.": "output.analysis.phrase.032",
    "Inplace-Reparaturinstallation mit passender Windows-ISO prüfen oder Systemabbild/Backup verwenden. Vorher Diagnosepaket exportieren.": "output.analysis.phrase.033",
    "DISM: Quelldateien fehlen": "output.analysis.phrase.034",
    "DISM konnte benötigte Reparaturdateien nicht finden.": "output.analysis.phrase.035",
    "Internet/Windows Update prüfen oder eine passende Windows-ISO als Quelle verwenden. Danach DISM erneut ausführen.": "output.analysis.phrase.036",
    "DISM: Quelle/Windows Update nicht erreichbar": "output.analysis.phrase.037",
    "DISM konnte Reparaturdateien vermutlich nicht über Windows Update oder die konfigurierte Quelle beziehen.": "output.analysis.phrase.038",
    "Internetverbindung, Proxy/WSUS-Richtlinien und Windows-Update-Dienste prüfen. Bei Bedarf passende ISO als Quelle verwenden.": "output.analysis.phrase.039",
    "DISM: Option nicht erkannt": "output.analysis.phrase.040",
    "DISM meldet Fehler 87. Meist passt ein Parameter nicht zur Windows-Version oder Schreibweise.": "output.analysis.phrase.041",
    "Windows-Version und Befehlskompatibilität prüfen. Unter Windows 7 sind einige /Cleanup-Image-Optionen nicht verfügbar.": "output.analysis.phrase.042",
    "DISM: WSUS/Update-Quelle blockiert": "output.analysis.phrase.043",
    "Fehler 0x800f0954 deutet häufig auf Probleme mit WSUS-/Windows-Update-Quellen hin.": "output.analysis.phrase.044",
    "Windows Update/WSUS-Konfiguration prüfen oder temporär eine passende Installationsquelle/ISO verwenden.": "output.analysis.phrase.045",
    "Powercfg: Rechteproblem": "output.analysis.phrase.046",
    "Der powercfg-Befehl wurde vermutlich durch fehlende Rechte oder Richtlinien eingeschränkt.": "output.analysis.phrase.047",
    "App als Administrator starten oder den Befehl in einem administrativen Terminal wiederholen.": "output.analysis.phrase.048",
    "Battery Report erstellt": "output.analysis.phrase.049",
    "Der Akku-/Batteriebericht wurde erstellt.": "output.analysis.phrase.050",
    "Bericht im powercfg-Ordner des aktuellen App-Datenpfads öffnen und Design Capacity mit Full Charge Capacity vergleichen.": "output.analysis.phrase.051",
    "Energy Report erstellt": "output.analysis.phrase.052",
    "Der Energiebericht wurde erstellt.": "output.analysis.phrase.053",
    "Bericht öffnen und besonders Fehler/Warnungen zu Treibern, USB-Geräten, Energieanforderungen und Standby prüfen.": "output.analysis.phrase.054",
    "Sleep Study erstellt": "output.analysis.phrase.055",
    "Der Sleep-Study-Bericht wurde erstellt oder die Sleep-Study-Ausgabe liegt vor.": "output.analysis.phrase.056",
    "Bei Standby-Akkuverlust die aktiven Phasen und verursachenden Komponenten im Bericht prüfen.": "output.analysis.phrase.057",
    "Energiezustände ausgegeben": "output.analysis.phrase.058",
    "powercfg hat Informationen zu unterstützten bzw. nicht unterstützten Energiesparzuständen ausgegeben.": "output.analysis.phrase.059",
    "Bei Standby-Problemen prüfen, ob Modern Standby, S3 oder Ruhezustand verfügbar bzw. durch Firmware/Treiber blockiert ist.": "output.analysis.phrase.060",
    "Keine aktiven Energieblocker erkannt": "output.analysis.phrase.061",
    "Die powercfg-Ausgabe meldet keine auffälligen aktiven Anforderungen oder Timer.": "output.analysis.phrase.062",
    "Wenn das Problem weiter besteht, Sleep Study, Ereignisanzeige oder Hersteller-/Treiberdiagnose prüfen.": "output.analysis.phrase.063",
    "Powercfg-Ausgabe erstellt": "output.analysis.phrase.064",
    "Der powercfg-Befehl wurde ohne Prozessfehler beendet.": "output.analysis.phrase.065",
    "Ausgabe bzw. HTML-Bericht prüfen. Bei Akku-/Standby-Problemen Battery Report, Energy Report und Sleep Study gemeinsam betrachten.": "output.analysis.phrase.066",
    "CHKDSK: keine Dateisystemprobleme erkannt": "output.analysis.phrase.067",
    "Die Dateisystemprüfung meldet keine relevanten Fehler.": "output.analysis.phrase.068",
    "Bei weiter bestehenden Problemen SMART-/Herstellerdiagnose, Ereignisanzeige oder Treiber prüfen.": "output.analysis.phrase.069",
    "CHKDSK: Fehler gefunden oder korrigiert": "output.analysis.phrase.070",
    "CHKDSK hat Hinweise auf Dateisystemprobleme, defekte Sektoren oder Korrekturen gemeldet.": "output.analysis.phrase.071",
    "Wichtige Daten sichern. Danach neu starten und bei wiederholten Fehlern Datenträgerzustand/SMART prüfen.": "output.analysis.phrase.072",
    "CHKDSK: Prüfung beim Neustart erforderlich": "output.analysis.phrase.073",
    "Das Systemlaufwerk kann im laufenden Windows nicht vollständig repariert werden.": "output.analysis.phrase.074",
    "Prüfung im Terminal bestätigen und Windows neu starten.": "output.analysis.phrase.075",
    "DNS-Cache geleert": "output.analysis.phrase.076",
    "Der lokale DNS-Cache wurde geleert.": "output.analysis.phrase.077",
    "Browser/Anwendung erneut testen. Falls das Problem bleibt: IP erneuern oder Netzwerk-Reset prüfen.": "output.analysis.phrase.078",
    "IP-Freigabe mit Hinweis": "output.analysis.phrase.079",
    "Die IP-Freigabe konnte für mindestens einen Adapter nicht ausgeführt werden oder ein Adapter ist getrennt.": "output.analysis.phrase.080",
    "Nur den aktiven Netzwerkadapter prüfen. Danach IP erneuern oder Netzwerkverbindung neu verbinden.": "output.analysis.phrase.081",
    "IP-Adresse freigegeben": "output.analysis.phrase.082",
    "Die aktuelle IP-Konfiguration wurde freigegeben oder der Befehl lief ohne Prozessfehler durch.": "output.analysis.phrase.083",
    "Danach IP-Adresse erneuern oder Netzwerkverbindung erneut testen.": "output.analysis.phrase.084",
    "DHCP-Problem erkannt": "output.analysis.phrase.085",
    "Die IP-Erneuerung konnte den DHCP-Server nicht erreichen oder ist abgelaufen.": "output.analysis.phrase.086",
    "Router/DHCP prüfen, Netzwerkadapter neu verbinden, danach ggf. Winsock/TCP-IP-Reset ausführen.": "output.analysis.phrase.087",
    "IP-Adresse erneuert": "output.analysis.phrase.088",
    "Die IP-Konfiguration wurde erneuert oder der Befehl lief ohne Prozessfehler durch.": "output.analysis.phrase.089",
    "Internet-/Netzwerkzugriff erneut testen.": "output.analysis.phrase.090",
    "Winsock zurückgesetzt": "output.analysis.phrase.091",
    "Der Winsock-Katalog wurde zurückgesetzt.": "output.analysis.phrase.092",
    "Windows neu starten, damit die Änderung vollständig wirkt.": "output.analysis.phrase.093",
    "TCP/IP-Reset teilweise blockiert": "output.analysis.phrase.094",
    "Der TCP/IP-Reset enthält Hinweise auf Zugriff verweigert oder blockierte Teilbereiche.": "output.analysis.phrase.095",
    "Als Administrator ausführen. Wenn bereits Admin: Sicherheitssoftware/Richtlinien prüfen und nach Neustart erneut testen.": "output.analysis.phrase.096",
    "TCP/IP-Reset ausgeführt": "output.analysis.phrase.097",
    "Der TCP/IP-Stack wurde zurückgesetzt oder der Befehl lief ohne Fehler durch.": "output.analysis.phrase.098",
    "Windows neu starten und Netzwerkverbindung erneut prüfen.": "output.analysis.phrase.099",
    "Windows-Update-Reset blockiert": "output.analysis.phrase.100",
    "Der Update-Reset wurde durch fehlende Rechte oder blockierte Dateien/Dienste behindert.": "output.analysis.phrase.101",
    "App als Administrator starten und prüfen, ob Windows Update oder Sicherheitssoftware gerade Dateien sperrt.": "output.analysis.phrase.102",
    "Windows-Update-Reset mit Diensthinweisen": "output.analysis.phrase.103",
    "Mindestens ein Update-Dienst war nicht verfügbar, nicht gestartet oder anders konfiguriert.": "output.analysis.phrase.104",
    "Dienste Windows Update, BITS, Kryptografiedienst und Windows Installer prüfen. Danach Update-Reset ggf. erneut ausführen.": "output.analysis.phrase.105",
    "Windows-Update-Reset mit Datei-/Ordnerhinweis": "output.analysis.phrase.106",
    "Beim Umbenennen oder Zugriff auf Update-Cacheordner gab es Hinweise. Das kann passieren, wenn .old-Ordner schon existieren oder Pfade fehlen.": "output.analysis.phrase.107",
    "SoftwareDistribution.old/catroot2.old prüfen. Danach Windows Update erneut testen oder Cacheordner manuell bereinigen.": "output.analysis.phrase.108",
    "Windows-Update-Reset ausgeführt": "output.analysis.phrase.109",
    "Der Update-Reset-Ablauf wurde ohne Prozessfehler beendet.": "output.analysis.phrase.110",
    "Windows neu starten und danach Windows Update erneut suchen lassen. Falls Fehler bleiben: DISM/SFC prüfen.": "output.analysis.phrase.111",
    "Windows-Update-Reset mit Hinweisen beendet": "output.analysis.phrase.112",
    "Mindestens ein Schritt im Update-Reset hat nicht sauber mit Exitcode 0 geendet.": "output.analysis.phrase.113",
    "Prüfen, ob Dienste bereits gestoppt waren oder .old-Ordner existieren. Danach ggf. manuell bereinigen und erneut versuchen.": "output.analysis.phrase.114",
    "Die Ausgabe deutet auf fehlende Administratorrechte oder eine blockierte Erhöhung hin.": "output.analysis.phrase.115",
    "App über 'Als Admin neu starten' starten und den Befehl erneut ausführen. Wenn das schon der Fall ist: Sicherheitssoftware/Richtlinien prüfen.": "output.analysis.phrase.116",
    "Neustart erforderlich": "output.analysis.phrase.117",
    "Die Ausgabe deutet darauf hin, dass Windows einen Neustart erwartet oder ein Reparaturschritt erst nach dem Neustart abgeschlossen wird.": "output.analysis.phrase.118",
    "Windows neu starten und danach denselben oder den nächsten empfohlenen Schritt erneut prüfen.": "output.analysis.phrase.119",
    "Fehlercode erkannt": "output.analysis.phrase.120",
    "Fehlercode im Protokoll prüfen. Bei DISM/SFC zuerst Windows Update, Internetverbindung, ausstehenden Neustart und danach DISM RestoreHealth/SFC erneut prüfen.": "output.analysis.phrase.121",
    "Befehl ohne erkannten Fehler beendet": "output.analysis.phrase.122",
    "Der Prozess wurde mit Exitcode 0 beendet. Für diesen Befehl liegt keine speziellere Auswertung vor.": "output.analysis.phrase.123",
    "Protokoll bei Bedarf prüfen. Wenn das ursprüngliche Problem bleibt, passenden Assistenten oder nächste Diagnosekategorie verwenden.": "output.analysis.phrase.124",
    "Befehl mit Hinweis beendet": "output.analysis.phrase.125",
    "Protokoll prüfen und bei wiederholtem Fehler Diagnosepaket exportieren.": "output.analysis.phrase.126",
}

_OUTPUT_ANALYSIS_TEXT_KEYS.update({'Dienstwiederherstellung nicht vollständig bestätigt': 'output.analysis.service_incomplete_title', 'Mindestens ein Dienstzustand oder das Wiederherstellungsprotokoll konnte nicht bestätigt werden. Ein erfolgreicher DISM-/SFC-Schritt hebt diesen Fehler nicht auf.': 'output.analysis.service_incomplete_summary', 'Dienstwiederherstellungsprotokoll und betroffene Dienste prüfen. Keine erneute Reparatur starten, bevor der Zustand geklärt ist.': 'output.analysis.service_incomplete_next', 'Update-Reparatur aus Sicherheitsgründen begrenzt': 'output.analysis.service_guard_title', 'Die Dienstzustände konnten nicht sicher erfasst werden oder die erforderlichen Dienste waren vor dem Cachezugriff nicht gestoppt.': 'output.analysis.service_guard_summary', 'Den konkreten Diensthinweis im Protokoll prüfen. Die betroffenen Cacheordner wurden nicht verändert.': 'output.analysis.service_guard_next'})

_OUTPUT_ANALYSIS_TEXT_KEYS.update({
    'Updatefehler verstehen': 'update245.title',
    'Ein gemeldeter Update-Installationscode wurde erkannt. Der Code allein beweist keine bestimmte Ursache.': 'update245.output_body',
    'Windows-Update-Spezialseite → Updatefehler verstehen öffnen. Updateverlauf und Microsoft-Hinweise prüfen, bevor weitere Reparaturen gestartet werden.': 'update245.output_next',
})

_OUTPUT_ANALYSIS_MATCHED_KEYS = {
    "Adminrechte": "output.analysis.match.admin_rights",
    "Neustart": "output.analysis.match.restart",
}


def _localize_analysis_text(value: str, translator: object | None = None) -> str:
    text = str(value or "")
    key = _OUTPUT_ANALYSIS_TEXT_KEYS.get(text)
    if key:
        return _tr(translator, key, text)

    match = re.fullmatch(r"Der Befehl wurde mit Fehlercode (.+?) bzw\. Exitcode (-?\d+) beendet\.", text)
    if match:
        return _tr(
            translator,
            "output.analysis.dynamic.error_code_summary",
            "Der Befehl wurde mit Fehlercode {err} bzw. Exitcode {code} beendet.",
            err=match.group(1),
            code=match.group(2),
        )

    match = re.fullmatch(r"Der Prozess wurde mit Exitcode (-?\d+) beendet\. Die Ausgabe wurde nicht eindeutig klassifiziert\.", text)
    if match:
        return _tr(
            translator,
            "output.analysis.dynamic.exit_code_summary",
            "Der Prozess wurde mit Exitcode {code} beendet. Die Ausgabe wurde nicht eindeutig klassifiziert.",
            code=match.group(1),
        )

    return text


def _localize_matched_value(value: str, translator: object | None = None) -> str:
    text = str(value or "")
    key = _OUTPUT_ANALYSIS_MATCHED_KEYS.get(text)
    return _tr(translator, key, text) if key else text


def localize_analysis_text(value: str, translator: object | None = None) -> str:
    return _localize_analysis_text(value, translator)


def analysis_to_text(analysis: OutputAnalysis, translator: object | None = None) -> str:
    localized_title = _localize_analysis_text(analysis.title, translator)
    localized_summary = _localize_analysis_text(analysis.summary, translator)
    localized_recommendation = _localize_analysis_text(analysis.recommendation, translator)
    localized_matches = [_localize_matched_value(value, translator) for value in analysis.matched]

    lines = [
        "",
        _tr(translator, "output.analysis.title", "AUSWERTUNG"),
        "-" * 80,
        _tr(translator, "output.analysis.status", "Status: {value}", value=localized_title),
        _tr(translator, "output.analysis.evaluation", "Bewertung: {value}", value=localized_summary),
        _tr(translator, "output.analysis.recommendation", "Empfehlung: {value}", value=localized_recommendation),
    ]
    if localized_matches:
        lines.append(_tr(translator, "output.analysis.detected", "Erkannt: {value}", value=", ".join(localized_matches)))
    return "\n".join(lines)

_OUTPUT_ANALYSIS_TEXT_KEYS.update({'Vorgang nicht vollständig erfolgreich': 'output.analysis.190.failed_title', 'Mindestens ein Schritt meldet einen Fehler. Eine spätere Erfolgsmeldung hebt diesen Fehler nicht auf.': 'output.analysis.190.failed_body', 'Protokoll speichern und die erste Fehlermeldung prüfen. Erst danach einen passenden weiteren Schritt wählen.': 'output.analysis.190.failed_next'})

_OUTPUT_ANALYSIS_TEXT_KEYS.update({'Vorgang nicht abgeschlossen': 'output.analysis.203.incomplete_title', 'Der Lauf wurde abgebrochen oder der Prozess ist fehlgeschlagen. Ein vollständiges Ergebnis liegt nicht vor.': 'output.analysis.203.incomplete_body', 'Prüfe das Protokoll. Bereits ausgeführte Änderungen werden durch einen Abbruch nicht rückgängig gemacht.': 'output.analysis.203.incomplete_next'})

_OUTPUT_ANALYSIS_TEXT_KEYS.update({
    "SFC: Integritätsverletzungen gefunden": "sfc248.found_title",
    "Die Prüfung hat beschädigte Systemdateien gefunden. SFC nur prüfen hat keine Reparatur durchgeführt.": "sfc248.found_summary",
    "Als nächsten Schritt SFC Systemdateien reparieren ausführen und danach das Ergebnis prüfen.": "sfc248.found_next",
})

_OUTPUT_ANALYSIS_MATCHED_KEYS["SFC violations"] = "sfc248.found_title"

_OUTPUT_ANALYSIS_TEXT_KEYS.update({
    "Ergebnis nicht eindeutig bestätigt": "review249.unconfirmed_title",
    "Der Prozess wurde beendet, aber die Ausgabe bestätigt kein eindeutig auswertbares Ergebnis.": "review249.unconfirmed_summary",
    "Protokoll prüfen, bevor weitere Reparaturen gestartet werden. Exitcode 0 allein bestätigt keinen fehlerfreien Systemzustand.": "review249.unconfirmed_next",
})

_OUTPUT_ANALYSIS_TEXT_KEYS.update({
    "Netzwerkbefehl durch Zugriffsfehler blockiert": "review249.network_title",
    "Die Ausgabe meldet einen verweigerten Zugriff. Ein erfolgreicher Teilschritt bestätigt nicht den gesamten Netzwerkbefehl.": "review249.network_summary",
    "Protokoll und betroffenen Teilschritt prüfen. Administratorrechte, Richtlinien und blockierten Zugriff klären, bevor der Befehl erneut gestartet wird.": "review249.network_next",
})
_OUTPUT_ANALYSIS_MATCHED_KEYS["Result unconfirmed"] = "review249.unconfirmed_title"
_OUTPUT_ANALYSIS_MATCHED_KEYS["Network access denied"] = "review249.network_title"
