"""Explain the one-time Windows startup route before requesting a restart."""

from __future__ import annotations

import html

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout


TEXT = {
    "intro": "Hier bereitest du einen Start im abgesicherten Modus vor. Windows startet zunächst in die erweiterten Startoptionen; den Modus wählst du dort selbst aus.",
    "before_title": "Vor dem Neustart",
    "save": "Speichere offene Arbeiten und schließe deine Programme. Der Neustart beginnt erst nach deiner Bestätigung.",
    "password": "Halte dein Windows-Kontokennwort bereit. PIN, Fingerabdruck und Gesichtserkennung stehen im abgesicherten Modus nicht zur Anmeldung bereit.",
    "bitlocker": "Wenn die Geräteverschlüsselung oder BitLocker aktiv ist, halte den Wiederherstellungsschlüssel bereit. Windows kann ihn in der Wiederherstellungsumgebung verlangen.",
    "steps_title": "So geht es nach dem Neustart weiter",
    "step1": "Wähle Problembehandlung → Erweiterte Optionen → Starteinstellungen → Neu starten.",
    "step2": "Drücke 4 oder F4 für den abgesicherten Modus. Mit 5 oder F5 wählst du den abgesicherten Modus mit Netzwerktreibern.",
    "step3": "Melde dich mit deinem Kontokennwort an. An den Bildschirmecken steht anschließend „Abgesicherter Modus“.",
    "return_title": "Zurück zum normalen Windows",
    "return": "Starte Windows nach deiner Prüfung normal neu. Dieser Helfer setzt keinen dauerhaften abgesicherten Start. Wenn du im Auswahlmenü doch normal starten möchtest, wähle „Fortsetzen“ beziehungsweise in den Starteinstellungen die Eingabetaste.",
    "missing": "Fehlen die Starteinstellungen oder funktioniert der Neustart nicht, beende den Vorgang. Das Toolkit verändert dafür keine Startkonfiguration und aktiviert keine deaktivierte Wiederherstellungsumgebung.",
    "source": "Microsoft-Anleitung",
    "restart": "Jetzt neu starten",
    "confirm_title": "Jetzt neu starten?",
    "confirm": "Windows wird jetzt neu gestartet. Hast du deine Arbeiten gespeichert, deine Programme geschlossen und dein Kontokennwort sowie gegebenenfalls den BitLocker-Wiederherstellungsschlüssel bereit?\n\nDanach: Problembehandlung → Erweiterte Optionen → Starteinstellungen → Neu starten → 4/F4 oder 5/F5.",
    "unavailable": "Dieser Helfer ist für Windows 10 und Windows 11 vorgesehen. Du kannst die Anleitung lesen; ein Neustart wird hier nicht gestartet.",
}


class SafeModeDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        from .main_window import _apply_rich_text_theme, _force_rich_html_theme, polish_dialog_button

        self.main = parent
        self.setWindowTitle(parent._tr("command.quick_safe_mode.title", "Abgesicherten Modus starten"))
        self.resize(800, 620)
        self.setMinimumSize(480, 320)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)
        self.guide = QTextBrowser()
        self.guide.setOpenExternalLinks(True)
        _apply_rich_text_theme(self.guide, parent.theme)

        def esc(key: str) -> str:
            return html.escape(self.tr_text(key))

        body = f"<h2>{html.escape(self.windowTitle())}</h2><p>{esc('intro')}</p>"
        body += (
            f"<h3>{esc('before_title')}</h3><ul>"
            + "".join(f"<li>{esc(k)}</li>" for k in ("save", "password", "bitlocker"))
            + "</ul>"
        )
        body += (
            f"<h3>{esc('steps_title')}</h3><ol>"
            + "".join(f"<li>{esc(k)}</li>" for k in ("step1", "step2", "step3"))
            + "</ol>"
        )
        body += f"<h3>{esc('return_title')}</h3><p>{esc('return')}</p><p>{esc('missing')}</p>"
        body += (
            '<p><a href="https://support.microsoft.com/windows/experience/startup-boot/windows-startup-settings">'
            + esc("source")
            + "</a></p>"
        )
        self.guide.setHtml(_force_rich_html_theme(f"<html><body>{body}</body></html>", parent.theme))
        root.addWidget(self.guide, 1)
        self.availability = QLabel(self.tr_text("unavailable"))
        self.availability.setWordWrap(True)
        self.availability.setVisible(not self._can_restart())
        root.addWidget(self.availability)
        row = QHBoxLayout()
        self.btn_restart = QPushButton(self.tr_text("restart"))
        polish_dialog_button(self.btn_restart, parent._icon("cat_boot.svg"))
        self.btn_restart.setAutoDefault(False)
        self.btn_restart.setEnabled(self._can_restart())
        self.btn_restart.clicked.connect(self._confirm_restart)
        row.addWidget(self.btn_restart)
        self.btn_close = QPushButton(parent._tr("action.close", "Schließen"))
        polish_dialog_button(self.btn_close, parent._icon("ico_close.svg"))
        self.btn_close.setDefault(True)
        self.btn_close.clicked.connect(self.reject)
        row.addWidget(self.btn_close)
        root.addLayout(row)

    def tr_text(self, key: str) -> str:
        return self.main._tr("safe_mode." + key, TEXT[key])

    def _can_restart(self) -> bool:
        return self.main.os_profile.key in {"win10", "win11"}

    def _confirm_restart(self) -> None:
        if not self._can_restart() or not self.btn_restart.isEnabled():
            return
        self.btn_restart.setEnabled(False)
        if self.main.ask_yes_no(
            self.tr_text("confirm_title"), self.tr_text("confirm"), default_yes=False, warning=True
        ):
            self.accept()
        else:
            self.btn_restart.setEnabled(True)
