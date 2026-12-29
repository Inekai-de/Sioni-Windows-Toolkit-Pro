"""Compact update availability from the existing checked updater result."""
from datetime import datetime
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QSizePolicy, QToolButton


class UpdateStatusButton(QToolButton):
    def __init__(self, window):
        super().__init__(window)
        self.main = window
        self.controller = None
        self.setObjectName("UpdateStatusButton")
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(18, 18))
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.clicked.connect(self.open_updates)
        self.refresh()

    def bind(self, controller):
        self.controller = controller
        controller.dialog.availability_changed.connect(self.refresh)
        self.refresh()

    def refresh(self, *_args):
        dialog = self.controller.dialog if self.controller else None
        state = dialog.availability_state if dialog else "unchecked"
        version = dialog.available_version if dialog else ""
        text = self.main._tr("update_status." + state, state)
        tooltip = self.main._tr("update_status.hint." + state, state, version=version)
        if dialog:
            if dialog.availability_activity:
                tooltip += "\n" + self.main._tr(
                    "update_status.hint." + dialog.availability_activity,
                    dialog.availability_activity,
                )
            tooltip += "\n" + dialog.last_check.text()
            if dialog.retry_at:
                tooltip += "\n" + self.main._tr("update_status.retry_at", "", time=datetime.fromtimestamp(dialog.retry_at).strftime("%H:%M"))
        self.setText(text)
        self.setAccessibleName(text)
        self.setToolTip(tooltip)
        self.setAccessibleDescription(tooltip)
        dark = self.main.theme in {"dark", "dark_gray"}
        color = ({"current": "#76d39b", "available": "#ff8a8a"}.get(state, "#c4ceda") if dark
                 else {"current": "#16733a", "available": "#b42318"}.get(state, "#526074"))
        self.setStyleSheet(
            "QToolButton#UpdateStatusButton { background: transparent; color: " + color +
            "; border: none; outline: none; padding: 3px 8px; }"
            "QToolButton#UpdateStatusButton:hover, QToolButton#UpdateStatusButton:focus "
            "{ text-decoration: underline; }"
        )
        self.setIcon(self.main._icon("ico_status_ready.svg" if state == "current" else "ico_refresh.svg"))

    def open_updates(self):
        if self.controller:
            self.controller.show()
