"""Presentation of captured results; never starts a command or changes Windows."""
from __future__ import annotations

import html

from .output_analysis import localize_analysis_text, restart_state


RESTART_TEXT = {
    "required": "Für diesen Vorgang erforderlich. Speichere deine Arbeit und starte Windows neu.",
    "recommended": "Nach der Reparatur empfohlen. Speichere vorher deine Arbeit.",
    "not_reported": "Dieser Lauf meldet keinen erforderlichen Neustart. Andere Windows-Vorgänge sind damit nicht geprüft.",
    "unknown": "Aus diesem unvollständigen oder fehlerhaften Lauf nicht zuverlässig bestimmbar.",
}


def result_text(spec, analysis, output: str, code: int, translator, title: str) -> str:
    tr = translator.text
    restart = restart_state(spec, analysis, output, code)
    return "\n".join((
        tr("feedback.result", "Ergebnis – {title}", title=title),
        localize_analysis_text(analysis.summary, translator),
        tr("feedback.restart", "Neustart: {text}", text=tr("feedback.restart." + restart, RESTART_TEXT[restart])),
        tr("feedback.next", "Nächster Schritt: {text}", text=localize_analysis_text(analysis.recommendation, translator)),
    ))


GUIDANCE = {
    "dism_checkhealth": ("check", "Dieser kurze Check liest bereits bekannte Schäden an Windows-Reparaturdateien. Wenn das Problem bleibt, folgt ScanHealth für eine gründliche Prüfung."),
    "dism_scanhealth": ("scan", "Prüft die Windows-Reparaturdateien gründlich, ohne sie zu reparieren. Nur bei gemeldeten reparierbaren Schäden ist RestoreHealth der nächste Schritt."),
    "dism_restorehealth": ("restore", "Repariert die Windows-Reparaturdateien. Nach erfolgreichem Abschluss kann SFC /scannow damit beschädigte Systemdateien ersetzen. Bei einem Fehler zuerst dessen Ursache klären."),
    "sfc_verifyonly": ("verify", "Prüft geschützte Systemdateien, ohne sie zu ändern. Meldet die Prüfung Schäden, kann SFC /scannow reparieren. Ein unauffälliges Ergebnis erfordert keinen Reparaturlauf."),
    "sfc_scannow": ("sfc", "Prüft und repariert geschützte Systemdateien. Kann SFC nicht alles reparieren, zuerst DISM RestoreHealth ausführen. Nach jedem Lauf das Ergebnis prüfen."),
    "ipconfig_all": ("ip", "Zeigt die Netzwerkeinstellungen. Prüfe zuerst den tatsächlich verwendeten Adapter und die Verbindung zum Router. Erst danach einen passenden Reparaturschritt wählen."),
    "flush_dns": ("dns", "Leert gespeicherte Namensauflösungen. Teste danach die betroffene Webseite erneut. Wenn sie wieder funktioniert, sind weitere Resets unnötig."),
    "renew_ip": ("renew", "Fordert die automatisch zugewiesene IP-Adresse neu an. Die Verbindung kann kurz ausfallen. Teste sie danach erneut; bei einer festen IP-Adresse passt dieser Schritt nicht."),
    "winsock_reset": ("reset", "Ein weitergehender Netzwerk-Reset. Nur bei weiter bestehenden passenden Problemen einsetzen. Danach Windows neu starten und die Verbindung erneut testen."),
    "tcpip_reset": ("tcp", "Setzt Netzwerkeinstellungen zurück und kann eigene Konfigurationen verändern. Vorher feste IP-Adressen und besondere Netzwerkeinstellungen notieren. Danach neu starten und testen."),
    "winhttp_proxy_reset": ("proxy", "Setzt den WinHTTP-Proxy zurück. Nur bei einem passenden Proxyproblem verwenden; in einem verwalteten Firmennetz zuerst die zuständige IT fragen."),
    "standard_repair_sequence": ("bundle", "Diese Folge enthält mehrere Einzelschritte. Wähle entweder die Folge oder die benötigten einzelnen Befehle. Die Tabellenreihenfolge bedeutet nicht, dass du alles ausführen musst."),
    "network_full_reset": ("bundle", "Diese Folge enthält mehrere Einzelschritte. Wähle entweder die Folge oder die benötigten einzelnen Befehle. Die Tabellenreihenfolge bedeutet nicht, dass du alles ausführen musst."),
    "component_analyze": ("maintenance", "Dies ist eine zusätzliche Wartungsfunktion zur Speicherbelegung. Sie gehört nicht zu einer notwendigen DISM-/SFC-Reparaturfolge."),
    "component_cleanup": ("maintenance", "Dies ist eine zusätzliche Wartungsfunktion zur Speicherbelegung. Sie gehört nicht zu einer notwendigen DISM-/SFC-Reparaturfolge."),
}


def guidance_html(command_id: str, translator) -> str:
    guidance = GUIDANCE.get(command_id)
    if not guidance:
        return ""
    key, default = guidance
    title = translator.text("feedback.order_title", "Einordnung in die Reihenfolge")
    text = translator.text("feedback.order." + key, default)
    return f"<h3>{html.escape(title)}</h3><p>{html.escape(text)}</p>"
