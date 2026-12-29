"""Task-oriented help. Reading and navigation never execute a command."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from .command_catalog import CATEGORIES, COMMANDS, find_command
from .command_localization import localized_command_title
from .help_content import _manual_css, command_detail_html, manual_html
from .localization import Translator
from .help_comfort import COMFORT_TOPICS, icon_uri, topic_body, topic_index
from .help_diagrams import procedure_diagram

TOPICS = ("start", "find", "run", "result", "problems", "update_issues", "records", *COMFORT_TOPICS, "catalog")
TOPIC_ICONS = {"start": "ico_status_ready.svg", "find": "ico_search.svg",
               "run": "ico_play.svg", "result": "ico_report.svg", "problems": "ico_info.svg",
               "records": "ico_status_history.svg", "catalog": "ico_info.svg", "update_issues": "cat_update.svg",
               **{key: value[0] for key, value in COMFORT_TOPICS.items()}}
PROBLEM_COMMANDS = ("sfc_verifyonly", "windows_update_interactive_scan", "ipconfig_all",
                    "device_driver_check", "reliability_monitor", "event_log_analysis")


class HelpReaderDialog(QDialog):
    def __init__(self, parent=None, theme: str = "light"):
        super().__init__(parent)
        self.main = parent
        self.theme = theme
        self._translator = getattr(parent, "_translator", None) or Translator("de")
        self.setWindowTitle(self.tr_help("title"))
        self.setMinimumSize(620, 420)
        self.resize(1000, 720)
        screen = self.screen().availableGeometry()
        self.resize(min(self.width(), screen.width() - 40), min(self.height(), screen.height() - 60))
        self._command_id = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        heading = QLabel(self.tr_help("title"))
        heading.setObjectName("SectionTitle")
        layout.addWidget(heading)
        self.topic = QComboBox()
        self.topic.setObjectName("HelpTopic")
        self.topic.setAccessibleName(self.tr_help("topic"))
        for key in TOPICS:
            icon = QIcon(QUrl(icon_uri(TOPIC_ICONS[key], theme)).toLocalFile())
            self.topic.addItem(icon, self.tr_help("topic." + key), key)
        self.topic.currentIndexChanged.connect(self.show_topic)
        self.topic.activated.connect(self.show_topic)
        layout.addWidget(self.topic)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("SearchBox")
        self.search.addAction(QIcon(QUrl(icon_uri("ico_search.svg", theme)).toLocalFile()),
                              QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(self.tr_help("search"))
        self.search.setAccessibleName(self.tr_help("search"))
        row.addWidget(self.search, 1)
        self.previous = QPushButton(self.tr_help("previous"))
        self.next = QPushButton(self.tr_help("next"))
        for button in (self.previous, self.next):
            button.setAutoDefault(False)
            button.setFixedHeight(34)
            row.addWidget(button)
        layout.addLayout(row)
        self.feedback = QLabel()
        self.feedback.setObjectName("DetailMeta")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.browser = QTextBrowser()
        self.browser.setObjectName("HelpText")
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        self.browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.browser.anchorClicked.connect(self.follow_link)
        layout.addWidget(self.browser, 1)
        footer = QHBoxLayout()
        self.selected_help = QPushButton(self.tr_help("selected"))
        self.selected_help.setAutoDefault(False)
        selected = find_command(str(getattr(parent, "selected_command_id", "") or ""))
        self.selected_help.setEnabled(selected is not None)
        self.selected_help.clicked.connect(lambda: self.show_command(selected.id) if selected else None)
        footer.addWidget(self.selected_help)
        footer.addStretch(1)
        self.close_button = QPushButton(self._translator.text("action.close", "Close"))
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.search.returnPressed.connect(self.find_next)
        self.search.textChanged.connect(self.reset_search)
        self.next.clicked.connect(self.find_next)
        self.previous.clicked.connect(lambda: self.find_next(backward=True))
        shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        shortcut.activated.connect(self.search.setFocus)
        self.show_topic()

    def tr_help(self, key: str, **values) -> str:
        return self._translator.text("guide190." + key, command_count=len(COMMANDS), **values)

    def reset_search(self):
        self.feedback.clear()
        enabled = bool(self.search.text().strip())
        self.next.setEnabled(enabled)
        self.previous.setEnabled(enabled)
        cursor = self.browser.textCursor()
        cursor.clearSelection()
        self.browser.setTextCursor(cursor)

    def _page(self, title: str, body: str) -> str:
        return f"<html><head><style>{_manual_css(self.theme)}</style></head><body><h1>{html.escape(title)}</h1>{body}</body></html>"

    def show_topic(self, *_args):
        self._command_id = ""
        topic = self.topic.currentData()
        if topic == "catalog":
            content = self._html()
        else:
            if topic == 'update_issues':
                from .update_issue_help import knowledge_html
                body = knowledge_html(self._translator)
            elif topic in COMFORT_TOPICS:
                uri = QUrl("sioni-guide:flow/" + topic)
                self.browser.document().addResource(QTextDocument.ResourceType.ImageResource, uri,
                                                     procedure_diagram(self._translator, self.theme, topic))
                body = topic_body(self._translator, self.theme, topic, diagram_uri=uri.toString())
            else:
                body = self.tr_help("body." + str(topic))
            if topic == "start":
                body += topic_index(self._translator, self.theme)
            if topic == "problems":
                body += "<h2>" + html.escape(self.tr_help("read_command")) + "</h2><ul>"
                for command_id in PROBLEM_COMMANDS:
                    spec = find_command(command_id)
                    if spec:
                        title = html.escape(localized_command_title(spec, self._translator))
                        body += f'<li><a href="sioni-help:command/{spec.id}">{title}</a></li>'
                body += "</ul>"
            content = self._page(self.tr_help("topic." + str(topic)), body)
        self.browser.setHtml(content)
        self.browser.moveCursor(QTextCursor.MoveOperation.Start)
        self.reset_search()

    def _html(self) -> str:
        return manual_html(COMMANDS, CATEGORIES, theme=self.theme, translator=self._translator)

    def show_command(self, command_id: str):
        spec = find_command(command_id)
        if spec is None:
            return
        self._command_id = spec.id
        self.browser.setHtml(command_detail_html(spec, theme=self.theme, translator=self._translator))
        self.browser.moveCursor(QTextCursor.MoveOperation.Start)
        self.reset_search()

    def follow_link(self, url: QUrl):
        if url.scheme() == "sioni-help" and url.path().startswith("command/"):
            self.show_command(url.path().removeprefix("command/"))
        elif url.scheme() == "sioni-help" and url.path().startswith("topic/"):
            index = self.topic.findData(url.path().removeprefix("topic/"))
            if index >= 0:
                self.topic.setCurrentIndex(index)
                self.show_topic()
        elif not url.scheme() and url.fragment():
            self.browser.scrollToAnchor(url.fragment())
        elif (url.scheme() == "https" and url.host() in {
            "learn.microsoft.com", "support.microsoft.com", "www.deskmodder.de", "deskmodder.de",
        } and not QDesktopServices.openUrl(url)):
            self.feedback.setText(self.tr_help("link_failed"))

    def find_next(self, _checked=False, *, backward: bool = False):
        query = self.search.text().strip()
        if not query:
            return
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        found = self.browser.find(query, flags)
        if not found:
            self.browser.moveCursor(QTextCursor.MoveOperation.End if backward else QTextCursor.MoveOperation.Start)
            found = self.browser.find(query, flags)
        self.feedback.setText(self.tr_help("found") if found else self.tr_help("not_found"))
