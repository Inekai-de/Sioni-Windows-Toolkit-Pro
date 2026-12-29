from __future__ import annotations

from .recovery_log import note as _note_fallback
from dataclasses import dataclass

from .command_catalog import CommandSpec
from .output_analysis import OutputAnalysis


@dataclass(frozen=True)
class AssistantAdvice:
    level: str  # info | success | warning | error
    title: str
    message: str
    next_command_id: str | None = None
    reason: str = ""
    follow_flow_order: bool = False  # Only generic results may use the remaining flow order.


def _tr(translator: object | None, key: str, default: str, **values: object) -> str:
    if translator is not None and hasattr(translator, "text"):
        try:
            return translator.text(key, default, **values)
        except Exception:
            _note_fallback()
    try:
        return default.format(**values) if values else default
    except Exception:
        return default


def advise_next_step(
    spec: CommandSpec,
    analysis: OutputAnalysis,
    translator: object | None = None,
    *,
    admin_state: bool | None = None,
) -> AssistantAdvice:
    """Return conservative dynamic assistant advice after a command result.

    This deliberately does not execute anything automatically. It only suggests
    the next likely useful step for the assistant dialog.
    """
    cid = spec.id
    level = analysis.level
    title = (analysis.title or "").lower()
    summary = (analysis.summary or "").lower()
    rec = (analysis.recommendation or "")
    blob = f"{title}\n{summary}\n{rec}".lower()

    if admin_state is not True and level == "error" and ("administrator" in blob or "adminrechte" in blob or "zugriff" in blob):
        return AssistantAdvice(
            "error",
            _tr(translator, "advisor.admin.title", "Adminrechte zuerst klären"),
            _tr(translator, "advisor.admin.message", "Der letzte Schritt deutet auf fehlende Rechte oder blockierten Zugriff hin. Starte die App als Administrator, bevor du weitere Reparaturen versuchst."),
            None,
            _tr(translator, "advisor.admin.reason", "Fehlende Rechte würden Folgeschritte verfälschen."),
        )

    matched = set(analysis.matched)
    if matched & {"Interrupted", "Execution failed", "Repair step failed", "Service recovery incomplete", "Service state guard"}:
        return AssistantAdvice(level, _tr(translator, "feedback.check_result", "Zuerst das Ergebnis prüfen"),
            _tr(translator, "feedback.no_followup", "Der Lauf ist nicht vollständig erfolgreich. Prüfe zuerst die Meldung und das Protokoll."), None)

    if "Result unconfirmed" in matched or (cid in {"update_reset", "update_repair_sequence"} and any(mark.startswith("DISM ") for mark in matched) and level in {"warning", "error"}):
        from .output_analysis import localize_analysis_text
        return AssistantAdvice(level, localize_analysis_text(analysis.title, translator),
            localize_analysis_text(analysis.recommendation, translator), None)

    if matched & {"Neustart", "SFC repaired"} or (level == "success" and cid in {"winsock_reset", "tcpip_reset", "network_full_reset"}):
        return AssistantAdvice(
            "warning" if cid != "plain_restart" else "success",
            _tr(translator, "advisor.restart.title", "Neustart als nächster sinnvoller Schritt"),
            _tr(translator, "advisor.restart.message", "Die letzte Auswertung deutet darauf hin, dass Windows Änderungen erst nach einem Neustart vollständig übernimmt."),
            "plain_restart",
            _tr(translator, "advisor.restart.reason", "Viele Reparaturbefehle schließen erst nach einem Neustart sauber ab."),
        )

    if cid in {"dism_checkhealth", "dism_scanhealth"}:
        if "DISM repairable" in matched:
            return AssistantAdvice(
                "warning",
                _tr(translator, "advisor.dism_repair.title", "DISM-Reparatur empfohlen"),
                _tr(translator, "advisor.dism_repair.message", "Die Prüfung deutet auf Probleme im Komponentenstore hin. Als nächstes ist die DISM-Reparatur sinnvoll."),
                "dism_restorehealth",
                _tr(translator, "advisor.dism_repair.reason", "SFC braucht einen intakten Komponentenstore als Reparaturquelle."),
            )
        if "DISM clean" not in matched:
            from .output_analysis import localize_analysis_text
            return AssistantAdvice(level, localize_analysis_text(analysis.title, translator),
                localize_analysis_text(analysis.recommendation, translator), None)
        return AssistantAdvice(
            "success",
            _tr(translator, "advisor.sfc_verify.title", "SFC-Prüfung als nächster Schritt"),
            _tr(translator, "advisor.sfc_verify.message", "Die Komponentenprüfung war unauffällig oder ohne kritischen Fehler. Als nächstes kann SFC die Systemdateien prüfen."),
            "sfc_verifyonly",
            _tr(translator, "advisor.sfc_verify.reason", "SFC prüft die geschützten Windows-Systemdateien."),
        )

    if cid == "dism_restorehealth":
        if level == "success":
            return AssistantAdvice(
                "success",
                _tr(translator, "advisor.sfc_after_dism.title", "SFC nach DISM ausführen"),
                _tr(translator, "advisor.sfc_after_dism.message", "DISM wurde erfolgreich beendet. Als nächstes sollte SFC die Systemdateien prüfen und reparieren."),
                "sfc_verifyonly",
                _tr(translator, "advisor.sfc_after_dism.reason", "DISM repariert die Quelle, SFC repariert daraus konkrete Systemdateien."),
            )
        if "quelle" in blob or "0x800f" in blob or "wsus" in blob:
            return AssistantAdvice(
                "warning",
                _tr(translator, "advisor.dism_source.title", "Reparaturquelle prüfen"),
                _tr(translator, "advisor.dism_source.message", "DISM konnte benötigte Dateien vermutlich nicht sauber beziehen. Prüfe Internet, Windows Update/WSUS oder nutze eine passende Windows-ISO als Quelle."),
                None,
                _tr(translator, "advisor.dism_source.reason", "Ein erneuter DISM-Lauf ohne passende Quelle wird wahrscheinlich wieder scheitern."),
            )

    if cid in {"sfc_verifyonly", "sfc_scannow"}:
        if "SFC clean" in matched:
            return AssistantAdvice(
                "success",
                _tr(translator, "advisor.sfc_done.title", "Systemdateiprüfung abgeschlossen"),
                _tr(translator, "advisor.sfc_done.message", "SFC meldet keine offenen Systemdateifehler oder konnte gefundene Fehler reparieren."),
                None,
                _tr(translator, "advisor.sfc_done.reason", "Weitere Schritte hängen vom ursprünglichen Fehlerbild ab."),
            )
        if cid == "sfc_verifyonly" and level == "warning" and "SFC violations" in matched:
            return AssistantAdvice(
                "warning",
                _tr(translator, "sfc248.advice_title", "SFC-Systemdateireparatur empfohlen"),
                _tr(translator, "sfc248.advice_message", "Die Prüfung hat Integritätsverletzungen gefunden. Als nächsten Schritt SFC Systemdateien reparieren ausführen."),
                "sfc_scannow",
                _tr(translator, "sfc248.advice_reason", "SFC nur prüfen verändert keine Dateien. Die gefundene Beschädigung wurde daher noch nicht repariert."),
            )
        if "SFC unable" in matched:
            return AssistantAdvice(
                "warning",
                _tr(translator, "advisor.dism_before_sfc.title", "DISM vor erneutem SFC-Lauf empfohlen"),
                _tr(translator, "advisor.dism_before_sfc.message", "SFC konnte nicht alles reparieren. Repariere zuerst den Komponentenstore mit DISM und starte danach SFC erneut."),
                "dism_scanhealth",
                _tr(translator, "advisor.dism_before_sfc.reason", "Das ist die klassische Reihenfolge bei nicht vollständig reparierbaren SFC-Funden."),
            )

    if cid in {"sfc_verifyonly", "sfc_scannow"}:
        from .output_analysis import localize_analysis_text
        return AssistantAdvice(level, localize_analysis_text(analysis.title, translator),
            localize_analysis_text(analysis.recommendation, translator), None)

    if cid in {"update_reset", "update_repair_sequence"}:
        if level == "success":
            return AssistantAdvice(
                "success",
                _tr(translator, "advisor.update_restart.title", "Neustart und Update erneut testen"),
                _tr(translator, "advisor.update_restart.message", "Der Update-Reset wurde abgeschlossen. Starte Windows neu und suche danach erneut nach Updates."),
                "plain_restart",
                _tr(translator, "advisor.update_restart.reason", "Der Update-Cache wird oft erst nach Neustart sauber neu aufgebaut."),
            )
        return AssistantAdvice(
            "warning",
            _tr(translator, "advisor.update_services.title", "Update-Dienste prüfen"),
            _tr(translator, "advisor.update_services.message", "Der Update-Reset meldet Hinweise. Prüfe Windows Update, BITS, Kryptografiedienst und vorhandene .old-Ordner."),
            "services_console",
            _tr(translator, "advisor.update_services.reason", "Blockierte oder deaktivierte Dienste sind häufige Ursachen."),
        )

    if cid in {"flush_dns", "renew_ip"} and level == "success":
        return AssistantAdvice(
            "success",
            _tr(translator, "advisor.network_test.title", "Netzwerk erneut testen"),
            _tr(translator, "advisor.network_test.message", "Der einfache Netzwerkschritt wurde ausgeführt. Teste jetzt Browser/Verbindung. Wenn das Problem bleibt, ist Winsock/TCP-IP-Reset der nächste stärkere Schritt."),
            None,
            _tr(translator, "advisor.network_test.reason", "Winsock ist stärker als DNS/IP-Erneuerung und sollte gezielt eingesetzt werden."),
        )

    if cid == "winsock_reset" and level == "success":
        return AssistantAdvice(
            "success",
            _tr(translator, "advisor.winsock_restart.title", "Nach Winsock-Reset neu starten"),
            _tr(translator, "advisor.winsock_restart.message", "Der Winsock-Katalog wurde zurückgesetzt. Ein Neustart ist der nächste sinnvolle Schritt."),
            "plain_restart",
            _tr(translator, "advisor.winsock_restart.reason", "Ohne Neustart bleiben Netzwerkänderungen oft unvollständig."),
        )

    if cid == "chkdsk_scan":
        if "CHKDSK clean" in matched:
            return AssistantAdvice(
                "success",
                _tr(translator, "advisor.chkdsk_ok.title", "Datenträgerprüfung unauffällig"),
                _tr(translator, "advisor.chkdsk_ok.message", "Die Dateisystemprüfung meldet keine klaren Fehler. Weitere Datenträgerschritte sind nur bei weiterem Verdacht sinnvoll."),
                None,
                _tr(translator, "advisor.chkdsk_ok.reason", "CHKDSK-Reparaturen sollten nicht ohne Befund gestartet werden."),
            )
        if "CHKDSK issues" not in matched:
            from .output_analysis import localize_analysis_text
            return AssistantAdvice(level, localize_analysis_text(analysis.title, translator),
                localize_analysis_text(analysis.recommendation, translator), None)
        return AssistantAdvice(
            "warning",
            _tr(translator, "advisor.chkdsk_repair.title", "CHKDSK-Reparatur planen"),
            _tr(translator, "advisor.chkdsk_repair.message", "Die Prüfung meldet Hinweise. Plane als nächsten Schritt CHKDSK /f und sichere vorher wichtige Daten."),
            "chkdsk_f_terminal",
            _tr(translator, "advisor.chkdsk_repair.reason", "Dateisystemkorrekturen laufen auf C: meist erst beim Neustart."),
        )

    if level in {"warning", "error"}:
        from .output_analysis import localize_analysis_text
        return AssistantAdvice(level, localize_analysis_text(analysis.title, translator),
            localize_analysis_text(analysis.recommendation, translator), None)

    return AssistantAdvice(
        "info",
        _tr(translator, "advisor.default.title", "Assistent: Ergebnis übernommen"),
        _tr(translator, "advisor.default.message", "Die letzte Auswertung wurde im Assistenten gespeichert. Wähle den nächsten Schritt anhand der Empfehlung oder nutze 'Nächsten empfohlenen Schritt starten'."),
        None,
        _tr(translator, "advisor.default.reason", "Keine spezifischere Regel für diesen Befehl getroffen."),
        follow_flow_order=True,
    )
