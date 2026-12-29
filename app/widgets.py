from __future__ import annotations
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QWidget, QSizePolicy
)

from .command_catalog import CommandSpec


def _t(_key: str, default: str, **values: object) -> str:
    try:
        return str(default).format(**values) if values else str(default)
    except Exception:
        return str(default)


def risk_badge_name(risk: str) -> str:
    if risk == "niedrig":
        return "BadgeLow"
    if risk == "hoch":
        return "BadgeHigh"
    return "BadgeMedium"


class CommandCard(QFrame):
    run_requested = Signal(str)
    copy_requested = Signal(str)
    details_requested = Signal(str)

    def __init__(self, spec: CommandSpec, parent: QWidget | None = None):
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("CommandCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel(self.spec.title)
        title.setObjectName("CommandTitle")
        title.setWordWrap(True)
        top.addWidget(title, 1)

        risk = QLabel(self.spec.risk.upper())
        risk.setObjectName(risk_badge_name(self.spec.risk))
        top.addWidget(risk, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        short = QLabel(self.spec.short)
        short.setObjectName("CommandShort")
        short.setWordWrap(True)
        layout.addWidget(short)

        code = QLabel("\n".join(self.spec.commands))
        code.setObjectName("CommandCode")
        code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        code.setWordWrap(True)
        layout.addWidget(code)

        mode_label = {"capture": _t("run_mode.capture", "Ausgabe in der App"), "terminal": _t("run_mode.terminal", "eigenes Terminal"), "copy_only": _t("run_mode.copy_only", "nur kopieren")}.get(self.spec.run_mode, self.spec.run_mode)
        meta = QLabel(f"Admin: {'ja' if self.spec.admin_required else 'nein'}   ·   Laufzeit: {self.spec.estimated_time}   ·   Modus: {mode_label}")
        meta.setObjectName("CommandMeta")
        meta.setWordWrap(True)
        layout.addWidget(meta)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        btn_details = QPushButton(_t("action.details", "Details"))
        btn_copy = QPushButton(_t("action.copy", "Kopieren"))
        btn_run = QPushButton(_t("action.run", "Ausführen"))
        btn_run.setObjectName("PrimaryButton" if self.spec.risk != "hoch" else "DangerButton")

        if self.spec.run_mode == "terminal":
            btn_run.setText(_t("action.start_in_terminal", "Im Terminal starten"))
        elif self.spec.run_mode == "copy_only":
            btn_run.setText(_t("action.copy_only", "Nur kopieren"))

        btn_details.clicked.connect(lambda: self.details_requested.emit(self.spec.id))
        btn_copy.clicked.connect(lambda: self.copy_requested.emit(self.spec.id))
        btn_run.clicked.connect(lambda: self.run_requested.emit(self.spec.id))

        buttons.addWidget(btn_details)
        buttons.addWidget(btn_copy)
        buttons.addWidget(btn_run)
        layout.addLayout(buttons)

    def matches(self, text: str) -> bool:
        if not text.strip():
            return True
        hay = " ".join([
            self.spec.title,
            self.spec.short,
            self.spec.description,
            " ".join(self.spec.commands),
            self.spec.category,
            self.spec.when_to_use,
        ]).lower()
        return text.lower() in hay
