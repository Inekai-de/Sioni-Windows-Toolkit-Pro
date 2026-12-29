from .runtime_paths import asset_dir


LIGHT_QSS = """
/* Sioni Windows Toolkit Pro - Classic Pro Light Layout */
QMainWindow, QWidget#MainRoot, QWidget#BodyArea {
    background: #f4f6f9;
}
QWidget {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #182234;
    font-size: 9.5pt;
}
QFrame#HeaderFrame {
    background: #ffffff;
    border: 0px;
    border-bottom: 1px solid #d8e0ea;
}
QLabel#LogoBox {
    background: transparent;
}
QMenuBar {
    background: #ffffff;
    color: #182234;
    border-bottom: 1px solid #d8e0ea;
    padding: 2px 8px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 11px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background: #edf3f9;
}
QMenu {
    background: #ffffff;
    color: #182234;
    border: 1px solid #cbd5e1;
    padding: 4px;
    icon-size: 20px;
}
QMenu::item {
    padding: 7px 10px 7px 2px;
    border-radius: 4px;
}
QMenu::icon {
    padding-left: 2px;
    padding-right: 2px;
}
QMenu::item:selected {
    background: #e8f1fb;
}
QLabel#AppTitle {
    color: #102033;
    font-size: 15pt;
    font-weight: 650;
    background: transparent;
}
QLabel#AppSubtitle {
    color: #5b6e84;
    font-size: 9pt;
    background: transparent;
}
QLabel#HeaderMeta {
    color: #334155;
    font-size: 9pt;
    background: transparent;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame {
    background: #ffffff;
    border: 1px solid #d8e0ea;
    border-radius: 6px;
}
QLabel#SectionTitle {
    color: #162033;
    font-size: 12pt;
    font-weight: 650;
    background: transparent;
}
QLabel#PanelTitle {
    color: #172033;
    font-size: 10.5pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SubTitle {
    color: #334155;
    font-size: 9pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SmallHint {
    color: #64748b;
    font-size: 8.5pt;
    background: transparent;
}
QLabel#DetailTitle {
    color: #102033;
    font-size: 13pt;
    font-weight: 650;
    background: transparent;
}
QLabel#DetailMeta {
    color: #475569;
    font-size: 9pt;
    background: transparent;
}
QLineEdit#SearchBox {
    background: #ffffff;
    border: 1px solid #c8d3df;
    border-radius: 5px;
    padding: 7px 9px;
    font-size: 9.5pt;
    selection-background-color: #cfe4f7;
}
QLineEdit#SearchBox:focus {
    border: 1px solid #6a9bc8;
}
QListWidget#CategoryList {
    background: #ffffff;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    outline: 0;
    padding: 4px;
}
QListWidget#CategoryList::item {
    color: #243244;
    padding: 8px 9px;
    border-radius: 4px;
    margin: 1px;
}
QListWidget#CategoryList::item:hover {
    background: #f0f5fb;
}
QListWidget#CategoryList::item:selected {
    background: #dbeaf8;
    color: #0f2d48;
    font-weight: 650;
}
QTreeWidget#CommandTable {
    background: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    gridline-color: #e3e8ef;
    outline: 0;
    show-decoration-selected: 1;
}
QTreeWidget#CommandTable::item {
    min-height: 36px;
    padding: 4px 7px;
    border-bottom: 1px solid #edf1f5;
}
QTreeWidget#CommandTable::item:hover {
    background: #eef5fc;
}
QTreeWidget#CommandTable::item:selected {
    background: #d8e8f7;
    color: #102033;
}
QHeaderView::section {
    background: #eef2f6;
    color: #28384b;
    border: 0px;
    border-right: 1px solid #d8e0ea;
    border-bottom: 1px solid #d8e0ea;
    padding: 7px 8px;
    font-weight: 650;
}
QTextEdit#DetailText, QTextBrowser#DetailText {
    background: #ffffff;
    color: #1e293b;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    padding: 8px;
}
QPlainTextEdit#CommandCodeBox {
    background: #f7f9fc;
    color: #162033;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 9pt;
    padding: 7px;
    selection-background-color: #cfe4f7;
}
QPlainTextEdit#OutputBox, QPlainTextEdit#LargeOutputBox {
    background: #ffffff;
    color: #142238;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 8.8pt;
    padding: 7px;
    selection-background-color: #cfe4f7;
}

QPlainTextEdit#LargeOutputBox {
    font-size: 10.2pt;
    line-height: 1.35em;
    padding: 10px;
}

QTextEdit#HelpText, QTextBrowser#HelpText {
    background: #ffffff;
    color: #182234;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    padding: 10px;
}

QGroupBox {
    background: #ffffff;
    border: 1px solid #d8e0ea;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px 10px 8px 10px;
    font-weight: 650;
    color: #172033;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 0 4px;
    background: #f4f6f9;
}

QTabWidget#SettingsTabs::pane {
    border: 1px solid #d8e0ea;
    border-radius: 6px;
    background: #ffffff;
    top: -1px;
}
QTabBar::tab {
    background: #eef2f6;
    color: #334155;
    border: 1px solid #d8e0ea;
    border-bottom: 0px;
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #ffffff;
    color: #176fc2;
}
QComboBox {
    background: #ffffff;
    border: 1px solid #c8d3df;
    border-radius: 5px;
    padding: 6px 10px;
    min-height: 30px;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    border: 1px solid #d8e0ea;
    selection-background-color: #e8f1fb;
    color: #182234;
}


QFrame#DashboardHeader {
    background: #ffffff;
    border: 1px solid #d8e0ea;
    border-radius: 7px;
}
QLabel#DashboardTitle {
    color: #162234;
    font-size: 17pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardSubtitle {
    color: #607287;
    font-size: 10pt;
    background: transparent;
}
QLabel#DashboardSummary {
    color: #334155;
    font-size: 10pt;
    font-weight: 600;
    background: transparent;
}
QLabel#DashboardSectionTitle {
    color: #162234;
    font-size: 11pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardName {
    color: #607287;
    font-size: 9.5pt;
    background: transparent;
}
QLabel#DashboardCardValue {
    color: #162234;
    font-size: 18pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardSeverity {
    font-size: 9.5pt;
    font-weight: 650;
    background: transparent;
}
QTableWidget#DashboardTable {
    background: #ffffff;
    alternate-background-color: #ffffff;
    border: 0px;
    border-radius: 6px;
    gridline-color: transparent;
    color: #162234;
    font-size: 9.5pt;
    outline: 0;
    selection-background-color: transparent;
}
QTableWidget#DashboardTable::item {
    border-bottom: 1px solid #edf1f5;
    padding: 9px 10px;
}
QTableWidget#DashboardTable::item:selected {
    background: transparent;
    color: #162234;
}
QTableWidget#DashboardTable QHeaderView::section {
    background: #ffffff;
    border: 0px;
    border-bottom: 1px solid #d8e0ea;
    color: #334155;
    font-weight: 650;
    padding: 8px 10px;
}
QScrollArea#DashboardScroll {
    background: transparent;
    border: 0px;
}
QLabel#StatusBadge {
    background: #eef2f6;
    color: #334155;
    border: 1px solid #d7dee8;
    border-radius: 6px;
    padding: 0px 8px;
    min-height: 22px;
    max-height: 26px;
    font-size: 8.8pt;
    font-weight: 650;
}
QLabel#StatusBadge[state="running"] {
    background: #e8f1fb;
    color: #0f4e88;
    border-color: #9dc2e4;
}
QLabel#StatusBadge[state="success"] {
    background: #e8f6ee;
    color: #146b37;
    border-color: #a9d7bb;
}
QLabel#StatusBadge[state="warning"] {
    background: #fff6df;
    color: #875b00;
    border-color: #e2c879;
}
QLabel#StatusBadge[state="error"] {
    background: #fdecec;
    color: #9b1c1c;
    border-color: #e4a6a6;
}

QTextEdit {
    background: #ffffff;
    color: #182234;
    border: 1px solid #d7dee8;
    border-radius: 5px;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #bcc8d6;
    border-radius: 5px;
    padding: 6px 11px;
    color: #172033;
    font-weight: 600;
}
QPushButton:hover {
    background: #eef4fb;
    border: 1px solid #8aa3bd;
}
QPushButton:pressed {
    background: #dce8f5;
}
QPushButton:disabled {
    background: #f2f4f7;
    color: #8a96a6;
    border: 1px solid #d8e0ea;
}
QPushButton#PrimaryButton {
    background: #176fc2;
    border: 1px solid #176fc2;
    color: #ffffff;
}
QPushButton#PrimaryButton:hover {
    background: #0f5fae;
}
QPushButton#OutlinePrimaryButton {
    background: #ffffff;
    border: 1px solid #176fc2;
    color: #176fc2;
    font-weight: 650;
}
QPushButton#OutlinePrimaryButton:hover {
    background: #eef6ff;
    border: 1px solid #0f5fae;
    color: #0f5fae;
}
QPushButton#DangerButton {
    background: #b42318;
    border: 1px solid #b42318;
    color: #ffffff;
    padding: 6px 12px;
}
QPushButton#DangerButton:hover {
    background: #931b13;
}
QPushButton#HeaderButton, QPushButton#FlatButton, QPushButton#QuickActionButton {
    background: #ffffff;
    border: 1px solid #b8c6d6;
    color: #102033;
    padding: 6px 12px;
}
QPushButton#HeaderButton:hover, QPushButton#FlatButton:hover, QPushButton#QuickActionButton:hover {
    background: #eef4fb;
    border: 1px solid #8aa3bd;
}
QCheckBox#FilterCheck {
    color: #334155;
    spacing: 6px;
    padding: 2px 4px;
}
QCheckBox#FilterCheck::indicator {
    width: 15px;
    height: 15px;
}
QCheckBox#FilterCheck::indicator:unchecked {
    border: 1px solid #9fb2c8;
    background: #ffffff;
    border-radius: 3px;
}
QCheckBox#FilterCheck::indicator:checked {
    border: 1px solid #176fc2;
    background: #176fc2;
    border-radius: 3px;
}
QLabel#SidebarSystemInfo {
    background: #f7f9fc;
    border: 1px solid #d7dee8;
    border-radius: 5px;
    padding: 8px;
    color: #475569;
    line-height: 1.25em;
}
QLabel#StatusInfoLabel {
    color: #475569;
    padding: 0 6px;
}
QWidget#BadgeCell {
    background: transparent;
}
QPushButton#IconTextButton {
    background: transparent;
    border: 0px;
    color: #334155;
    padding: 5px 9px;
    font-weight: 600;
    min-height: 34px;
}
QPushButton#IconTextButton:hover {
    background: #eef4fb;
    border-radius: 4px;
}
QToolButton#StatusToolButton, QToolButton#ThemeStatusButton, QToolButton#LanguageStatusButton {
    min-width: 142px;
    background: transparent;
    border: 0px;
    color: #334155;
    padding: 4px 8px;
    font-weight: 600;
}
QToolButton#StatusToolButton:hover, QToolButton#ThemeStatusButton:hover, QToolButton#LanguageStatusButton:hover {
    background: #eef4fb;
    border-radius: 4px;
}
QComboBox#StatusLanguageCombo {
    min-width: 132px;
    max-width: 158px;
    min-height: 22px;
    max-height: 22px;
    background: transparent;
    border: 0px;
    color: #334155;
    padding: 1px 22px 1px 8px;
    font-weight: 600;
}
QComboBox#StatusLanguageCombo:hover {
    background: #eef4fb;
    border-radius: 4px;
}
QWidget#StatusItem {
    background: transparent;
}
QLabel#StatusIcon {
    background: transparent;
}
QProgressBar#CommandProgress {
    background: #f3f6fa;
    border: 1px solid #c9d6e5;
    border-radius: 5px;
    color: #334155;
    text-align: center;
    font-size: 8.5pt;
    font-weight: 600;
}
QProgressBar#CommandProgress::chunk {
    background: #1f78d1;
    border-radius: 4px;
}
QScrollBar:vertical {
    background: #f1f5f9;
    width: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #c8d5e4;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #aebed0;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #f1f5f9;
    height: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #c8d5e4;
    min-width: 28px;
    border-radius: 5px;
}
QSplitter::handle {
    background: #e3e9f1;
}
QStatusBar {
    background: #ffffff;
    color: #475569;
    border-top: 1px solid #d8e0ea;
    min-height: 28px;
}
QDialog, QMessageBox {
    background: #f4f6f9;
}
"""

LIGHT_ELEGANT_QSS = """
/* Sioni Windows Toolkit Pro - Elegant Light Pro Layout */
QMainWindow, QWidget#MainRoot, QWidget#BodyArea {
    background: #eef1f5;
}
QWidget {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #152033;
    font-size: 9.5pt;
}
QFrame#HeaderFrame {
    background: #fbfcfe;
    border: 0px;
    border-bottom: 1px solid #c7d1df;
}
QLabel#LogoBox {
    background: transparent;
}
QMenuBar {
    background: #fbfcfe;
    color: #152033;
    border-bottom: 1px solid #c7d1df;
    padding: 2px 8px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 11px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background: #e4edf7;
}
QMenu {
    background: #fbfcfe;
    color: #152033;
    border: 1px solid #cbd5e1;
    padding: 4px;
    icon-size: 20px;
}
QMenu::item {
    padding: 7px 10px 7px 2px;
    border-radius: 4px;
}
QMenu::icon {
    padding-left: 2px;
    padding-right: 2px;
}
QMenu::item:selected {
    background: #dfeaf6;
}
QLabel#AppTitle {
    color: #102033;
    font-size: 15pt;
    font-weight: 650;
    background: transparent;
}
QLabel#AppSubtitle {
    color: #5b6e84;
    font-size: 9pt;
    background: transparent;
}
QLabel#HeaderMeta {
    color: #334155;
    font-size: 9pt;
    background: transparent;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame {
    background: #fbfcfe;
    border: 1px solid #c7d1df;
    border-radius: 6px;
}
QLabel#SectionTitle {
    color: #162033;
    font-size: 12pt;
    font-weight: 650;
    background: transparent;
}
QLabel#PanelTitle {
    color: #172033;
    font-size: 10.5pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SubTitle {
    color: #334155;
    font-size: 9pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SmallHint {
    color: #64748b;
    font-size: 8.5pt;
    background: transparent;
}
QLabel#DetailTitle {
    color: #102033;
    font-size: 13pt;
    font-weight: 650;
    background: transparent;
}
QLabel#DetailMeta {
    color: #475569;
    font-size: 9pt;
    background: transparent;
}
QLineEdit#SearchBox {
    background: #fbfcfe;
    border: 1px solid #b8c4d2;
    border-radius: 5px;
    padding: 7px 9px;
    font-size: 9.5pt;
    selection-background-color: #cfe4f7;
}
QLineEdit#SearchBox:focus {
    border: 1px solid #6a9bc8;
}
QListWidget#CategoryList {
    background: #fbfcfe;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    outline: 0;
    padding: 4px;
}
QListWidget#CategoryList::item {
    color: #243244;
    padding: 8px 9px;
    border-radius: 4px;
    margin: 1px;
}
QListWidget#CategoryList::item:hover {
    background: #e7eff8;
}
QListWidget#CategoryList::item:selected {
    background: #d2e3f4;
    color: #0f2d48;
    font-weight: 650;
}
QTreeWidget#CommandTable {
    background: #fbfcfe;
    alternate-background-color: #f8fafc;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    gridline-color: #d4dce6;
    outline: 0;
    show-decoration-selected: 1;
}
QTreeWidget#CommandTable::item {
    min-height: 36px;
    padding: 4px 7px;
    border-bottom: 1px solid #dfe5ed;
}
QTreeWidget#CommandTable::item:hover {
    background: #eef5fc;
}
QTreeWidget#CommandTable::item:selected {
    background: #d8e8f7;
    color: #102033;
}
QHeaderView::section {
    background: #e4eaf1;
    color: #28384b;
    border: 0px;
    border-right: 1px solid #d8e0ea;
    border-bottom: 1px solid #c7d1df;
    padding: 7px 8px;
    font-weight: 650;
}
QTextEdit#DetailText, QTextBrowser#DetailText {
    background: #fbfcfe;
    color: #1e293b;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    padding: 8px;
}
QPlainTextEdit#CommandCodeBox {
    background: #f0f3f8;
    color: #162033;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 9pt;
    padding: 7px;
    selection-background-color: #cfe4f7;
}
QPlainTextEdit#OutputBox, QPlainTextEdit#LargeOutputBox {
    background: #fbfcfe;
    color: #142238;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 8.8pt;
    padding: 7px;
    selection-background-color: #cfe4f7;
}

QPlainTextEdit#LargeOutputBox {
    font-size: 10.2pt;
    line-height: 1.35em;
    padding: 10px;
}

QTextEdit#HelpText, QTextBrowser#HelpText {
    background: #fbfcfe;
    color: #152033;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    padding: 10px;
}

QGroupBox {
    background: #fbfcfe;
    border: 1px solid #c7d1df;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px 10px 8px 10px;
    font-weight: 650;
    color: #172033;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 0 4px;
    background: #eef1f5;
}

QTabWidget#SettingsTabs::pane {
    border: 1px solid #c7d1df;
    border-radius: 6px;
    background: #fbfcfe;
    top: -1px;
}
QTabBar::tab {
    background: #e4eaf1;
    color: #334155;
    border: 1px solid #c7d1df;
    border-bottom: 0px;
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #fbfcfe;
    color: #176fc2;
}
QComboBox {
    background: #fbfcfe;
    border: 1px solid #b8c4d2;
    border-radius: 5px;
    padding: 6px 10px;
    min-height: 30px;
}
QComboBox QAbstractItemView {
    background: #fbfcfe;
    border: 1px solid #c7d1df;
    selection-background-color: #e8f1fb;
    color: #152033;
}


QFrame#DashboardHeader {
    background: #fbfcfe;
    border: 1px solid #c7d1df;
    border-radius: 7px;
}
QLabel#DashboardTitle {
    color: #162234;
    font-size: 17pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardSubtitle {
    color: #607287;
    font-size: 10pt;
    background: transparent;
}
QLabel#DashboardSummary {
    color: #334155;
    font-size: 10pt;
    font-weight: 600;
    background: transparent;
}
QLabel#DashboardSectionTitle {
    color: #162234;
    font-size: 11pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardName {
    color: #607287;
    font-size: 9.5pt;
    background: transparent;
}
QLabel#DashboardCardValue {
    color: #162234;
    font-size: 18pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardSeverity {
    font-size: 9.5pt;
    font-weight: 650;
    background: transparent;
}
QTableWidget#DashboardTable {
    background: #fbfcfe;
    alternate-background-color: #ffffff;
    border: 0px;
    border-radius: 6px;
    gridline-color: transparent;
    color: #162234;
    font-size: 9.5pt;
    outline: 0;
    selection-background-color: transparent;
}
QTableWidget#DashboardTable::item {
    border-bottom: 1px solid #dfe5ed;
    padding: 9px 10px;
}
QTableWidget#DashboardTable::item:selected {
    background: transparent;
    color: #162234;
}
QTableWidget#DashboardTable QHeaderView::section {
    background: #fbfcfe;
    border: 0px;
    border-bottom: 1px solid #c7d1df;
    color: #334155;
    font-weight: 650;
    padding: 8px 10px;
}
QScrollArea#DashboardScroll {
    background: transparent;
    border: 0px;
}
QLabel#StatusBadge {
    background: #e4eaf1;
    color: #334155;
    border: 1px solid #c7d1de;
    border-radius: 6px;
    padding: 0px 8px;
    min-height: 22px;
    max-height: 26px;
    font-size: 8.8pt;
    font-weight: 650;
}
QLabel#StatusBadge[state="running"] {
    background: #dfeaf6;
    color: #0f4e88;
    border-color: #9dc2e4;
}
QLabel#StatusBadge[state="success"] {
    background: #e8f6ee;
    color: #146b37;
    border-color: #a9d7bb;
}
QLabel#StatusBadge[state="warning"] {
    background: #fff6df;
    color: #875b00;
    border-color: #e2c879;
}
QLabel#StatusBadge[state="error"] {
    background: #fdecec;
    color: #9b1c1c;
    border-color: #e4a6a6;
}

QTextEdit {
    background: #fbfcfe;
    color: #152033;
    border: 1px solid #c7d1de;
    border-radius: 5px;
}
QPushButton {
    background: #fbfcfe;
    border: 1px solid #bcc8d6;
    border-radius: 5px;
    padding: 6px 11px;
    color: #172033;
    font-weight: 600;
}
QPushButton:hover {
    background: #eef4fb;
    border: 1px solid #8aa3bd;
}
QPushButton:pressed {
    background: #dce8f5;
}
QPushButton:disabled {
    background: #f2f4f7;
    color: #8a96a6;
    border: 1px solid #c7d1df;
}
QPushButton#PrimaryButton {
    background: #176fc2;
    border: 1px solid #176fc2;
    color: #ffffff;
}
QPushButton#PrimaryButton:hover {
    background: #0f5fae;
}
QPushButton#OutlinePrimaryButton {
    background: #fbfcfe;
    border: 1px solid #176fc2;
    color: #176fc2;
    font-weight: 650;
}
QPushButton#OutlinePrimaryButton:hover {
    background: #eef6ff;
    border: 1px solid #0f5fae;
    color: #0f5fae;
}
QPushButton#DangerButton {
    background: #b42318;
    border: 1px solid #b42318;
    color: #ffffff;
    padding: 6px 12px;
}
QPushButton#DangerButton:hover {
    background: #931b13;
}
QPushButton#HeaderButton, QPushButton#FlatButton, QPushButton#QuickActionButton {
    background: #fbfcfe;
    border: 1px solid #b8c6d6;
    color: #102033;
    padding: 6px 12px;
}
QPushButton#HeaderButton:hover, QPushButton#FlatButton:hover, QPushButton#QuickActionButton:hover {
    background: #eef4fb;
    border: 1px solid #8aa3bd;
}
QCheckBox#FilterCheck {
    color: #334155;
    spacing: 6px;
    padding: 2px 4px;
}
QCheckBox#FilterCheck::indicator {
    width: 15px;
    height: 15px;
}
QCheckBox#FilterCheck::indicator:unchecked {
    border: 1px solid #9fb2c8;
    background: #fbfcfe;
    border-radius: 3px;
}
QCheckBox#FilterCheck::indicator:checked {
    border: 1px solid #176fc2;
    background: #176fc2;
    border-radius: 3px;
}
QLabel#SidebarSystemInfo {
    background: #f0f3f8;
    border: 1px solid #c7d1de;
    border-radius: 5px;
    padding: 8px;
    color: #475569;
    line-height: 1.25em;
}
QLabel#StatusInfoLabel {
    color: #475569;
    padding: 0 6px;
}
QWidget#BadgeCell {
    background: transparent;
}
QPushButton#IconTextButton {
    background: transparent;
    border: 0px;
    color: #334155;
    padding: 5px 9px;
    font-weight: 600;
    min-height: 34px;
}
QPushButton#IconTextButton:hover {
    background: #eef4fb;
    border-radius: 4px;
}
QToolButton#StatusToolButton, QToolButton#ThemeStatusButton, QToolButton#LanguageStatusButton {
    min-width: 142px;
    background: transparent;
    border: 0px;
    color: #334155;
    padding: 4px 8px;
    font-weight: 600;
}
QToolButton#StatusToolButton:hover, QToolButton#ThemeStatusButton:hover, QToolButton#LanguageStatusButton:hover {
    background: #eef4fb;
    border-radius: 4px;
}
QComboBox#StatusLanguageCombo {
    min-width: 132px;
    max-width: 158px;
    min-height: 22px;
    max-height: 22px;
    background: transparent;
    border: 0px;
    color: #334155;
    padding: 1px 22px 1px 8px;
    font-weight: 600;
}
QComboBox#StatusLanguageCombo:hover {
    background: #eef4fb;
    border-radius: 4px;
}
QWidget#StatusItem {
    background: transparent;
}
QLabel#StatusIcon {
    background: transparent;
}
QProgressBar#CommandProgress {
    background: #f3f6fa;
    border: 1px solid #c9d6e5;
    border-radius: 5px;
    color: #334155;
    text-align: center;
    font-size: 8.5pt;
    font-weight: 600;
}
QProgressBar#CommandProgress::chunk {
    background: #1f78d1;
    border-radius: 4px;
}
QScrollBar:vertical {
    background: #f1f5f9;
    width: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #c8d5e4;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #aebed0;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #f1f5f9;
    height: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #c8d5e4;
    min-width: 28px;
    border-radius: 5px;
}
QSplitter::handle {
    background: #e3e9f1;
}
QStatusBar {
    background: #fbfcfe;
    color: #475569;
    border-top: 1px solid #d8e0ea;
    min-height: 28px;
}
QDialog, QMessageBox {
    background: #eef1f5;
}

/* 1.6.1 Theme polish: visibly darker elegant light variant */
QMainWindow, QWidget#MainRoot, QWidget#BodyArea {
    background: #e3e8ef;
}
QFrame#HeaderFrame, QMenuBar, QStatusBar {
    background: #eef2f7;
    border-color: #b9c5d2;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame,
QFrame#DashboardHeader, QTextEdit#HelpText, QTextEdit#DetailText,
QPlainTextEdit#OutputBox, QPlainTextEdit#LargeOutputBox, QLineEdit#SearchBox,
QListWidget#CategoryList, QTreeWidget#CommandTable, QComboBox, QTextEdit {
    background: #f3f6fa;
    border-color: #b7c2d0;
}
QPlainTextEdit#CommandCodeBox, QLabel#SidebarSystemInfo {
    background: #e9eef5;
    border-color: #b7c2d0;
}
QTreeWidget#CommandTable {
    alternate-background-color: #edf2f7;
    gridline-color: #c2ccd8;
}
QTreeWidget#CommandTable::item {
    border-bottom: 1px solid #cfd7e2;
}
QTreeWidget#CommandTable::item:hover, QListWidget#CategoryList::item:hover,
QPushButton:hover, QPushButton#HeaderButton:hover, QPushButton#FlatButton:hover, QPushButton#QuickActionButton:hover {
    background: #dfe8f2;
}
QTreeWidget#CommandTable::item:selected, QListWidget#CategoryList::item:selected {
    background: #bfd4ea;
    color: #0c2943;
}
QHeaderView::section {
    background: #d9e1ea;
    border-right: 1px solid #c2ccd8;
    border-bottom: 1px solid #b7c2d0;
}
QGroupBox, QTabWidget#SettingsTabs::pane, QTabBar::tab:selected {
    background: #f3f6fa;
    border-color: #b7c2d0;
}
QGroupBox::title, QDialog, QMessageBox {
    background: #e3e8ef;
}
QTabBar::tab, QLabel#StatusBadge {
    background: #d9e1ea;
    border-color: #b7c2d0;
}
QPushButton, QPushButton#HeaderButton, QPushButton#FlatButton, QPushButton#QuickActionButton,
QPushButton#OutlinePrimaryButton {
    background: #f3f6fa;
    border-color: #aebccc;
}
QTableWidget#DashboardTable, QTableWidget#UpdateCenterTable {
    background: #f3f6fa;
    alternate-background-color: #eef3f8;
}
QTableWidget#DashboardTable::item, QTableWidget#UpdateCenterTable::item {
    border-bottom: 1px solid #cfd7e2;
}
QTableWidget#DashboardTable QHeaderView::section, QTableWidget#UpdateCenterTable QHeaderView::section {
    background: #f3f6fa;
    border-bottom: 1px solid #b7c2d0;
}
QFrame#UpdateCenterHeader {
    background: #f3f6fa;
    border-color: #b7c2d0;
}
QSplitter::handle {
    background: #d5dde7;
}

"""

DARK_QSS = """
/* Sioni Windows Toolkit Pro - Classic Black Layout */
QMainWindow, QWidget#MainRoot, QWidget#BodyArea {
    background: #0f1115;
}
QWidget {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #e6edf6;
    font-size: 9.5pt;
}
QFrame#HeaderFrame {
    background: #151922;
    border: 0px;
    border-bottom: 1px solid #202938;
}
QLabel#LogoBox {
    background: transparent;
}
QMenuBar {
    background: #151922;
    color: #e6edf6;
    border-bottom: 1px solid #202938;
    padding: 2px 8px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 11px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background: #202a38;
}
QMenu {
    background: #171d27;
    color: #e6edf6;
    border: 1px solid #344155;
    padding: 4px;
    icon-size: 20px;
}
QMenu::item {
    padding: 7px 10px 7px 2px;
    border-radius: 4px;
}
QMenu::icon {
    padding-left: 2px;
    padding-right: 2px;
}
QMenu::item:selected {
    background: #223047;
}
QLabel#AppTitle {
    color: #f2f6fb;
    font-size: 15pt;
    font-weight: 650;
    background: transparent;
}
QLabel#AppSubtitle {
    color: #9aa8ba;
    font-size: 9pt;
    background: transparent;
}
QLabel#HeaderMeta {
    color: #c5cfdd;
    font-size: 9pt;
    background: transparent;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame {
    background: #171d27;
    border: 1px solid #263244;
    border-radius: 6px;
}
QLabel#SectionTitle {
    color: #f0f5fb;
    font-size: 12pt;
    font-weight: 650;
    background: transparent;
}
QLabel#PanelTitle {
    color: #eef4fb;
    font-size: 10.5pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SubTitle {
    color: #d6e0ee;
    font-size: 9pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SmallHint {
    color: #9aa8ba;
    font-size: 8.5pt;
    background: transparent;
}
QLabel#DetailTitle {
    color: #f2f6fb;
    font-size: 13pt;
    font-weight: 650;
    background: transparent;
}
QLabel#DetailMeta {
    color: #b5c0cf;
    font-size: 9pt;
    background: transparent;
}
QLineEdit#SearchBox {
    background: #101722;
    border: 1px solid #344155;
    border-radius: 5px;
    padding: 7px 9px;
    font-size: 9.5pt;
    color: #e6edf6;
    selection-background-color: #214f7d;
}
QLineEdit#SearchBox:focus {
    border: 1px solid #4d8dcc;
}
QLineEdit#SearchBox::placeholder {
    color: #7f8ea1;
}
QListWidget#CategoryList {
    background: #101722;
    border: 1px solid #344155;
    border-radius: 5px;
    outline: 0;
    padding: 4px;
}
QListWidget#CategoryList::item {
    color: #d7e0eb;
    padding: 8px 9px;
    border-radius: 4px;
    margin: 1px;
}
QListWidget#CategoryList::item:hover {
    background: #1e2938;
}
QListWidget#CategoryList::item:selected {
    background: #203d5f;
    color: #ffffff;
    font-weight: 650;
}
QTreeWidget#CommandTable {
    background: #101722;
    alternate-background-color: #131b27;
    border: 1px solid #344155;
    border-radius: 5px;
    gridline-color: #263345;
    outline: 0;
    show-decoration-selected: 1;
    color: #e6edf6;
}
QTreeWidget#CommandTable::item {
    min-height: 36px;
    padding: 4px 7px;
    border-bottom: 1px solid #222d3d;
}
QTreeWidget#CommandTable::item:hover {
    background: #1e2a3a;
}
QTreeWidget#CommandTable::item:selected {
    background: #21456d;
    color: #ffffff;
}
QHeaderView::section {
    background: #1d2531;
    color: #dce6f2;
    border: 0px;
    border-right: 1px solid #303b4d;
    border-bottom: 1px solid #303b4d;
    padding: 7px 8px;
    font-weight: 650;
}
QTextEdit#DetailText, QTextBrowser#DetailText {
    background: #101722;
    color: #e6edf6;
    border: 1px solid #344155;
    border-radius: 5px;
    padding: 8px;
}
QPlainTextEdit#CommandCodeBox {
    background: #0c1119;
    color: #e8eef7;
    border: 1px solid #344155;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 9pt;
    padding: 7px;
    selection-background-color: #214f7d;
}
QPlainTextEdit#OutputBox, QPlainTextEdit#LargeOutputBox {
    background: #090d13;
    color: #dce7f5;
    border: 1px solid #344155;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 8.8pt;
    padding: 7px;
    selection-background-color: #214f7d;
}
QPlainTextEdit#LargeOutputBox {
    font-size: 10.2pt;
    line-height: 1.35em;
    padding: 10px;
}

QTextEdit#HelpText, QTextBrowser#HelpText {
    background: #101722;
    color: #e6edf6;
    border: 1px solid #344155;
    border-radius: 5px;
    padding: 10px;
}

QGroupBox {
    background: #171d27;
    border: 1px solid #263244;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px 10px 8px 10px;
    font-weight: 650;
    color: #eef4fb;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 0 4px;
    background: #0f1115;
}

QTabWidget#SettingsTabs::pane {
    border: 1px solid #253247;
    border-radius: 6px;
    background: #121b27;
    top: -1px;
}
QTabBar::tab {
    background: #182230;
    color: #aeb9c7;
    border: 1px solid #253247;
    border-bottom: 0px;
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #121b27;
    color: #76b4ff;
}
QComboBox {
    background: #121b27;
    border: 1px solid #2c3a4d;
    border-radius: 5px;
    padding: 6px 10px;
    min-height: 30px;
    color: #e6edf6;
}
QComboBox QAbstractItemView {
    background: #121b27;
    border: 1px solid #253247;
    selection-background-color: #21456d;
    color: #e6edf6;
}


QFrame#DashboardHeader {
    background: #121b27;
    border: 1px solid #2a384b;
    border-radius: 7px;
}
QLabel#DashboardTitle {
    color: #e7eef7;
    font-size: 17pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardSubtitle {
    color: #95a4b8;
    font-size: 10pt;
    background: transparent;
}
QLabel#DashboardSummary {
    color: #d1d9e6;
    font-size: 10pt;
    font-weight: 600;
    background: transparent;
}
QLabel#DashboardSectionTitle {
    color: #e7eef7;
    font-size: 11pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardName {
    color: #95a4b8;
    font-size: 9.5pt;
    background: transparent;
}
QLabel#DashboardCardValue {
    color: #e7eef7;
    font-size: 18pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardSeverity {
    font-size: 9.5pt;
    font-weight: 650;
    background: transparent;
}
QTableWidget#DashboardTable {
    background: #101722;
    alternate-background-color: #101722;
    border: 0px;
    border-radius: 6px;
    gridline-color: transparent;
    color: #e7eef7;
    font-size: 9.5pt;
    outline: 0;
    selection-background-color: transparent;
}
QTableWidget#DashboardTable::item {
    border-bottom: 1px solid #1c2532;
    padding: 9px 10px;
}
QTableWidget#DashboardTable::item:selected {
    background: transparent;
    color: #e7eef7;
}
QTableWidget#DashboardTable QHeaderView::section {
    background: #101722;
    border: 0px;
    border-bottom: 1px solid #2a384b;
    color: #d8e3ef;
    font-weight: 650;
    padding: 8px 10px;
}
QScrollArea#DashboardScroll {
    background: transparent;
    border: 0px;
}
QLabel#StatusBadge {
    background: #1d2531;
    color: #c7d3e2;
    border: 1px solid #344155;
    border-radius: 6px;
    padding: 0px 8px;
    min-height: 22px;
    max-height: 26px;
    font-size: 8.8pt;
    font-weight: 650;
}
QLabel#StatusBadge[state="running"] {
    background: #132a42;
    color: #9ed0ff;
    border-color: #315f8c;
}
QLabel#StatusBadge[state="success"] {
    background: #102f20;
    color: #94e0b0;
    border-color: #2f7c4a;
}
QLabel#StatusBadge[state="warning"] {
    background: #3a2b0d;
    color: #ffd98a;
    border-color: #8c6a24;
}
QLabel#StatusBadge[state="error"] {
    background: #3a1414;
    color: #ffaaa5;
    border-color: #8a3430;
}
QTextEdit {
    background: #101722;
    color: #e6edf6;
    border: 1px solid #344155;
    border-radius: 5px;
}
QPushButton {
    background: #192231;
    border: 1px solid #39475b;
    border-radius: 5px;
    padding: 6px 11px;
    color: #eef4fb;
    font-weight: 600;
}
QPushButton:hover {
    background: #243145;
    border: 1px solid #55708e;
}
QPushButton:pressed {
    background: #162032;
}
QPushButton:disabled {
    background: #151a22;
    color: #687789;
    border: 1px solid #2a3342;
}
QPushButton#PrimaryButton {
    background: #1976d2;
    border: 1px solid #1976d2;
    color: #ffffff;
}
QPushButton#PrimaryButton:hover {
    background: #1568bd;
}
QPushButton#OutlinePrimaryButton {
    background: transparent;
    border: 1px solid #4d8dcc;
    color: #8bc7ff;
    font-weight: 650;
}
QPushButton#OutlinePrimaryButton:hover {
    background: #132f4d;
    border: 1px solid #74b7f2;
    color: #d8ecff;
}
QPushButton#DangerButton {
    background: #b42318;
    border: 1px solid #b42318;
    color: #ffffff;
    padding: 6px 12px;
}
QPushButton#DangerButton:hover {
    background: #931b13;
}
QPushButton#HeaderButton, QPushButton#FlatButton, QPushButton#QuickActionButton {
    background: #192231;
    border: 1px solid #39475b;
    color: #eef4fb;
    padding: 6px 12px;
}
QPushButton#HeaderButton:hover, QPushButton#FlatButton:hover, QPushButton#QuickActionButton:hover {
    background: #243145;
    border: 1px solid #55708e;
}
QCheckBox#FilterCheck {
    color: #d0daea;
    spacing: 6px;
    padding: 2px 4px;
}
QCheckBox#FilterCheck::indicator {
    width: 15px;
    height: 15px;
}
QCheckBox#FilterCheck::indicator:unchecked {
    border: 1px solid #5c6b80;
    background: #101722;
    border-radius: 3px;
}
QCheckBox#FilterCheck::indicator:checked {
    border: 1px solid #4d8dcc;
    background: #21456d;
    border-radius: 3px;
}
QLabel#SidebarSystemInfo {
    background: #101722;
    border: 1px solid #344155;
    border-radius: 5px;
    padding: 8px;
    color: #b5c0cf;
    line-height: 1.25em;
}
QLabel#StatusInfoLabel {
    color: #c5cfdd;
    padding: 0 6px;
}
QWidget#BadgeCell {
    background: transparent;
}
QPushButton#IconTextButton {
    background: transparent;
    border: 0px;
    color: #d0daea;
    padding: 5px 9px;
    font-weight: 600;
    min-height: 34px;
}
QPushButton#IconTextButton:hover {
    background: #243145;
    border-radius: 4px;
}
QToolButton#StatusToolButton, QToolButton#ThemeStatusButton, QToolButton#LanguageStatusButton {
    min-width: 142px;
    background: transparent;
    border: 0px;
    color: #d0daea;
    padding: 4px 8px;
    font-weight: 600;
}
QToolButton#StatusToolButton:hover, QToolButton#ThemeStatusButton:hover, QToolButton#LanguageStatusButton:hover {
    background: #243145;
    border-radius: 4px;
}
QComboBox#StatusLanguageCombo {
    min-width: 132px;
    max-width: 158px;
    min-height: 22px;
    max-height: 22px;
    background: transparent;
    border: 0px;
    color: #d0daea;
    padding: 1px 22px 1px 8px;
    font-weight: 600;
}
QComboBox#StatusLanguageCombo:hover {
    background: #243145;
    border-radius: 4px;
}
QWidget#StatusItem {
    background: transparent;
}
QLabel#StatusIcon {
    background: transparent;
}
QProgressBar#CommandProgress {
    background: #101722;
    border: 1px solid #344155;
    border-radius: 5px;
    color: #d0daea;
    text-align: center;
    font-size: 8.5pt;
    font-weight: 600;
}
QProgressBar#CommandProgress::chunk {
    background: #2378c9;
    border-radius: 4px;
}
QScrollBar:vertical {
    background: #111823;
    width: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #344155;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #4a5b73;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #111823;
    height: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #344155;
    min-width: 28px;
    border-radius: 5px;
}
QSplitter::handle {
    background: #222c3b;
}
QStatusBar {
    background: #151922;
    color: #b5c0cf;
    border-top: 1px solid #2a3240;
    min-height: 28px;
}
QDialog, QMessageBox {
    background: #11161f;
    color: #e6edf6;
}

/* 1.6.1 Theme polish: invisible table/grid/splitter lines for classic dark */
QSplitter::handle {
    background: #0f1115;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame {
    border-color: #0f1115;
}
QTreeWidget#CommandTable {
    gridline-color: transparent;
}
QTreeWidget#CommandTable::item {
    border-bottom: 0px;
}
QHeaderView::section {
    border-right: 0px;
    border-bottom: 0px;
}
QTableWidget#DashboardTable::item, QTableWidget#UpdateCenterTable::item {
    border-bottom: 0px;
}
QTableWidget#DashboardTable QHeaderView::section, QTableWidget#UpdateCenterTable QHeaderView::section {
    border-right: 0px;
    border-bottom: 0px;
}
QTableWidget#DashboardTable, QTableWidget#UpdateCenterTable {
    gridline-color: transparent;
}

"""

DARK_GRAY_QSS = """
/* Sioni Windows Toolkit Pro - Elegant Dark Gray Layout */
QMainWindow, QWidget#MainRoot, QWidget#BodyArea {
    background: #1b1d22;
}
QWidget {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #c4ceda;
    font-size: 9.5pt;
}
QFrame#HeaderFrame {
    background: #20242b;
    border: 0px;
    border-bottom: 1px solid #343b46;
}
QLabel#LogoBox {
    background: transparent;
}
QMenuBar {
    background: #20242b;
    color: #c4ceda;
    border-bottom: 1px solid #343b46;
    padding: 2px 8px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 11px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background: #2b323d;
}
QMenu {
    background: #232831;
    color: #c4ceda;
    border: 1px solid #343f4d;
    padding: 4px;
    icon-size: 20px;
}
QMenu::item {
    padding: 7px 10px 7px 2px;
    border-radius: 4px;
}
QMenu::icon {
    padding-left: 2px;
    padding-right: 2px;
}
QMenu::item:selected {
    background: #303846;
}
QLabel#AppTitle {
    color: #e5ebf2;
    font-size: 15pt;
    font-weight: 650;
    background: transparent;
}
QLabel#AppSubtitle {
    color: #b1bbc8;
    font-size: 9pt;
    background: transparent;
}
QLabel#HeaderMeta {
    color: #c2ccd8;
    font-size: 9pt;
    background: transparent;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame {
    background: #232831;
    border: 1px solid #303945;
    border-radius: 6px;
}
QLabel#SectionTitle {
    color: #e5ebf2;
    font-size: 12pt;
    font-weight: 650;
    background: transparent;
}
QLabel#PanelTitle {
    color: #dce4ed;
    font-size: 10.5pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SubTitle {
    color: #cbd5e1;
    font-size: 9pt;
    font-weight: 650;
    background: transparent;
}
QLabel#SmallHint {
    color: #b1bbc8;
    font-size: 8.5pt;
    background: transparent;
}
QLabel#DetailTitle {
    color: #e5ebf2;
    font-size: 13pt;
    font-weight: 650;
    background: transparent;
}
QLabel#DetailMeta {
    color: #b7c2cf;
    font-size: 9pt;
    background: transparent;
}
QLineEdit#SearchBox {
    background: #1f232b;
    border: 1px solid #343f4d;
    border-radius: 5px;
    padding: 7px 9px;
    font-size: 9.5pt;
    color: #c4ceda;
    selection-background-color: #214f7d;
}
QLineEdit#SearchBox:focus {
    border: 1px solid #6aa4dc;
}
QLineEdit#SearchBox::placeholder {
    color: #9aa6b5;
}
QListWidget#CategoryList {
    background: #1f232b;
    border: 1px solid #343f4d;
    border-radius: 5px;
    outline: 0;
    padding: 4px;
}
QListWidget#CategoryList::item {
    color: #cfd8e3;
    padding: 8px 9px;
    border-radius: 4px;
    margin: 1px;
}
QListWidget#CategoryList::item:hover {
    background: #2b323d;
}
QListWidget#CategoryList::item:selected {
    background: #335273;
    color: #f0f4f8;
    font-weight: 650;
}
QTreeWidget#CommandTable {
    background: #1f232b;
    alternate-background-color: #252a33;
    border: 1px solid #343f4d;
    border-radius: 5px;
    gridline-color: #343d4b;
    outline: 0;
    show-decoration-selected: 1;
    color: #c4ceda;
}
QTreeWidget#CommandTable::item {
    min-height: 36px;
    padding: 4px 7px;
    border-bottom: 1px solid #343d4b;
}
QTreeWidget#CommandTable::item:hover {
    background: #313947;
}
QTreeWidget#CommandTable::item:selected {
    background: #335d86;
    color: #f0f4f8;
}
QHeaderView::section {
    background: #2b3039;
    color: #ccd6e2;
    border: 0px;
    border-right: 1px solid #2e3744;
    border-bottom: 1px solid #2e3744;
    padding: 7px 8px;
    font-weight: 650;
}
QTextEdit#DetailText, QTextBrowser#DetailText {
    background: #1f232b;
    color: #c4ceda;
    border: 1px solid #343f4d;
    border-radius: 5px;
    padding: 8px;
}
QPlainTextEdit#CommandCodeBox {
    background: #1a1e25;
    color: #d7dfe9;
    border: 1px solid #343f4d;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 9pt;
    padding: 7px;
    selection-background-color: #214f7d;
}
QPlainTextEdit#OutputBox, QPlainTextEdit#LargeOutputBox {
    background: #171a20;
    color: #d3dbe6;
    border: 1px solid #343f4d;
    border-radius: 5px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 8.8pt;
    padding: 7px;
    selection-background-color: #214f7d;
}
QPlainTextEdit#LargeOutputBox {
    font-size: 10.2pt;
    line-height: 1.35em;
    padding: 10px;
}

QTextEdit#HelpText, QTextBrowser#HelpText {
    background: #1f232b;
    color: #c4ceda;
    border: 1px solid #343f4d;
    border-radius: 5px;
    padding: 10px;
}

QGroupBox {
    background: #232831;
    border: 1px solid #303945;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px 10px 8px 10px;
    font-weight: 650;
    color: #dce4ed;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 0 4px;
    background: #1b1d22;
}

QTabWidget#SettingsTabs::pane {
    border: 1px solid #3a4350;
    border-radius: 6px;
    background: #222831;
    top: -1px;
}
QTabBar::tab {
    background: #2a3039;
    color: #c0cad6;
    border: 1px solid #3a4350;
    border-bottom: 0px;
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #222831;
    color: #86bdf4;
}
QComboBox {
    background: #222831;
    border: 1px solid #414b59;
    border-radius: 5px;
    padding: 6px 10px;
    min-height: 30px;
    color: #c4ceda;
}
QComboBox QAbstractItemView {
    background: #222831;
    border: 1px solid #3a4350;
    selection-background-color: #335d86;
    color: #c4ceda;
}


QFrame#DashboardHeader {
    background: #222831;
    border: 1px solid #303945;
    border-radius: 7px;
}
QLabel#DashboardTitle {
    color: #dce4ed;
    font-size: 17pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardSubtitle {
    color: #aeb8c6;
    font-size: 10pt;
    background: transparent;
}
QLabel#DashboardSummary {
    color: #c5cfdb;
    font-size: 10pt;
    font-weight: 600;
    background: transparent;
}
QLabel#DashboardSectionTitle {
    color: #dce4ed;
    font-size: 11pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardName {
    color: #aeb8c6;
    font-size: 9.5pt;
    background: transparent;
}
QLabel#DashboardCardValue {
    color: #dce4ed;
    font-size: 18pt;
    font-weight: 700;
    background: transparent;
}
QLabel#DashboardCardSeverity {
    font-size: 9.5pt;
    font-weight: 650;
    background: transparent;
}
QTableWidget#DashboardTable {
    background: #1f232b;
    alternate-background-color: #1f232b;
    border: 0px;
    border-radius: 6px;
    gridline-color: transparent;
    color: #dce4ed;
    font-size: 9.5pt;
    outline: 0;
    selection-background-color: transparent;
}
QTableWidget#DashboardTable::item {
    border-bottom: 1px solid #29313b;
    padding: 9px 10px;
}
QTableWidget#DashboardTable::item:selected {
    background: transparent;
    color: #dce4ed;
}
QTableWidget#DashboardTable QHeaderView::section {
    background: #1f232b;
    border: 0px;
    border-bottom: 1px solid #2e3744;
    color: #c6d1de;
    font-weight: 650;
    padding: 8px 10px;
}
QScrollArea#DashboardScroll {
    background: transparent;
    border: 0px;
}
QLabel#StatusBadge {
    background: #2b3039;
    color: #c4ceda;
    border: 1px solid #343f4d;
    border-radius: 6px;
    padding: 0px 8px;
    min-height: 22px;
    max-height: 26px;
    font-size: 8.8pt;
    font-weight: 650;
}
QLabel#StatusBadge[state="running"] {
    background: #243950;
    color: #a9d7ff;
    border-color: #467197;
}
QLabel#StatusBadge[state="success"] {
    background: #1d3d2b;
    color: #9de2b5;
    border-color: #3e8659;
}
QLabel#StatusBadge[state="warning"] {
    background: #443615;
    color: #ffdc91;
    border-color: #957333;
}
QLabel#StatusBadge[state="error"] {
    background: #421d1d;
    color: #ffb5b0;
    border-color: #91403c;
}
QTextEdit {
    background: #1f232b;
    color: #c4ceda;
    border: 1px solid #343f4d;
    border-radius: 5px;
}
QPushButton {
    background: #2a3039;
    border: 1px solid #4b5666;
    border-radius: 5px;
    padding: 6px 11px;
    color: #dce4ed;
    font-weight: 600;
}
QPushButton:hover {
    background: #363f4d;
    border: 1px solid #657a94;
}
QPushButton:pressed {
    background: #252b35;
}
QPushButton:disabled {
    background: #22262e;
    color: #7f8a99;
    border: 1px solid #3b4350;
}
QPushButton#PrimaryButton {
    background: #2d7fce;
    border: 1px solid #2d7fce;
    color: #f0f4f8;
}
QPushButton#PrimaryButton:hover {
    background: #256fb8;
}
QPushButton#OutlinePrimaryButton {
    background: transparent;
    border: 1px solid #6aa4dc;
    color: #8bc7ff;
    font-weight: 650;
}
QPushButton#OutlinePrimaryButton:hover {
    background: #263d55;
    border: 1px solid #83bff3;
    color: #d7e8f7;
}
QPushButton#DangerButton {
    background: #b42318;
    border: 1px solid #b42318;
    color: #f0f4f8;
    padding: 6px 12px;
}
QPushButton#DangerButton:hover {
    background: #931b13;
}
QPushButton#HeaderButton, QPushButton#FlatButton, QPushButton#QuickActionButton {
    background: #2a3039;
    border: 1px solid #4b5666;
    color: #dce4ed;
    padding: 6px 12px;
}
QPushButton#HeaderButton:hover, QPushButton#FlatButton:hover, QPushButton#QuickActionButton:hover {
    background: #363f4d;
    border: 1px solid #657a94;
}
QCheckBox#FilterCheck {
    color: #c7d1dd;
    spacing: 6px;
    padding: 2px 4px;
}
QCheckBox#FilterCheck::indicator {
    width: 15px;
    height: 15px;
}
QCheckBox#FilterCheck::indicator:unchecked {
    border: 1px solid #697586;
    background: #1f232b;
    border-radius: 3px;
}
QCheckBox#FilterCheck::indicator:checked {
    border: 1px solid #6aa4dc;
    background: #335d86;
    border-radius: 3px;
}
QLabel#SidebarSystemInfo {
    background: #1f232b;
    border: 1px solid #343f4d;
    border-radius: 5px;
    padding: 8px;
    color: #b7c2cf;
    line-height: 1.25em;
}
QLabel#StatusInfoLabel {
    color: #c2ccd8;
    padding: 0 6px;
}
QWidget#BadgeCell {
    background: transparent;
}
QPushButton#IconTextButton {
    background: transparent;
    border: 0px;
    color: #c7d1dd;
    padding: 5px 9px;
    font-weight: 600;
    min-height: 34px;
}
QPushButton#IconTextButton:hover {
    background: #363f4d;
    border-radius: 4px;
}
QToolButton#StatusToolButton, QToolButton#ThemeStatusButton, QToolButton#LanguageStatusButton {
    min-width: 142px;
    background: transparent;
    border: 0px;
    color: #c7d1dd;
    padding: 4px 8px;
    font-weight: 600;
}
QToolButton#StatusToolButton:hover, QToolButton#ThemeStatusButton:hover, QToolButton#LanguageStatusButton:hover {
    background: #363f4d;
    border-radius: 4px;
}
QComboBox#StatusLanguageCombo {
    min-width: 132px;
    max-width: 158px;
    min-height: 22px;
    max-height: 22px;
    background: transparent;
    border: 0px;
    color: #c7d1dd;
    padding: 1px 22px 1px 8px;
    font-weight: 600;
}
QComboBox#StatusLanguageCombo:hover {
    background: #363f4d;
    border-radius: 4px;
}
QWidget#StatusItem {
    background: transparent;
}
QLabel#StatusIcon {
    background: transparent;
}
QProgressBar#CommandProgress {
    background: #1f232b;
    border: 1px solid #343f4d;
    border-radius: 5px;
    color: #c7d1dd;
    text-align: center;
    font-size: 8.5pt;
    font-weight: 600;
}
QProgressBar#CommandProgress::chunk {
    background: #2378c9;
    border-radius: 4px;
}
QScrollBar:vertical {
    background: #111823;
    width: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #465160;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #596677;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #111823;
    height: 12px;
    margin: 0px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #465160;
    min-width: 28px;
    border-radius: 5px;
}
QSplitter::handle {
    background: #252c36;
}
QStatusBar {
    background: #20242b;
    color: #b7c2cf;
    border-top: 1px solid #343b46;
    min-height: 28px;
}
QDialog, QMessageBox {
    background: #11161f;
    color: #c4ceda;
}

/* 1.6.1 Theme polish: invisible table/grid/splitter lines for elegant dark gray */
QSplitter::handle {
    background: #1b1d22;
}
QFrame#TopBar, QFrame#QuickBar, QFrame#SidePanel, QFrame#ListPanel, QFrame#DetailPanel, QFrame#OutputFrame {
    border-color: #1b1d22;
}
QTreeWidget#CommandTable {
    gridline-color: transparent;
}
QTreeWidget#CommandTable::item {
    border-bottom: 0px;
}
QHeaderView::section {
    border-right: 0px;
    border-bottom: 0px;
}
QTableWidget#DashboardTable::item, QTableWidget#UpdateCenterTable::item {
    border-bottom: 0px;
}
QTableWidget#DashboardTable QHeaderView::section, QTableWidget#UpdateCenterTable QHeaderView::section {
    border-right: 0px;
    border-bottom: 0px;
}
QTableWidget#DashboardTable, QTableWidget#UpdateCenterTable {
    gridline-color: transparent;
}

"""

APP_QSS = LIGHT_QSS




UPDATE_CENTER_LIGHT_QSS = """
QFrame#UpdateCenterHeader {
    background: #ffffff;
    border: 1px solid #d8e0ea;
    border-radius: 7px;
}
QTableWidget#UpdateCenterTable {
    background: #ffffff;
    alternate-background-color: #ffffff;
    border: 0px;
    border-radius: 7px;
    gridline-color: transparent;
    outline: 0;
    selection-background-color: transparent;
}
QTableWidget#UpdateCenterTable::item {
    border-bottom: 1px solid #edf1f5;
    padding: 9px 10px;
    font-weight: 400;
}
QTableWidget#UpdateCenterTable::item:selected {
    background: transparent;
    color: #182234;
}
QFrame#UpdateCenterHeader QLabel#DashboardTitle {
    font-size: 14pt;
}
QFrame#UpdateCenterHeader QLabel#DashboardSubtitle {
    color: #5b6e84;
}
QTableWidget#UpdateCenterTable QHeaderView::section {
    background: #ffffff;
    border: 0px;
    border-bottom: 1px solid #d8e0ea;
    color: #334155;
    font-weight: 650;
    padding: 8px 10px;
}
"""

UPDATE_CENTER_LIGHT_ELEGANT_QSS = """
QFrame#UpdateCenterHeader {
    background: #fbfcfe;
    border: 1px solid #c7d1df;
    border-radius: 7px;
}
QTableWidget#UpdateCenterTable {
    background: #fbfcfe;
    alternate-background-color: #ffffff;
    border: 0px;
    border-radius: 7px;
    gridline-color: transparent;
    outline: 0;
    selection-background-color: transparent;
}
QTableWidget#UpdateCenterTable::item {
    border-bottom: 1px solid #dfe5ed;
    padding: 9px 10px;
    font-weight: 400;
}
QTableWidget#UpdateCenterTable::item:selected {
    background: transparent;
    color: #182234;
}
QFrame#UpdateCenterHeader QLabel#DashboardTitle {
    font-size: 14pt;
}
QFrame#UpdateCenterHeader QLabel#DashboardSubtitle {
    color: #5b6e84;
}
QTableWidget#UpdateCenterTable QHeaderView::section {
    background: #fbfcfe;
    border: 0px;
    border-bottom: 1px solid #c7d1df;
    color: #334155;
    font-weight: 650;
    padding: 8px 10px;
}
"""

UPDATE_CENTER_DARK_QSS = """
QFrame#UpdateCenterHeader {
    background: #121b27;
    border: 1px solid #2a384b;
    border-radius: 7px;
}
QTableWidget#UpdateCenterTable {
    background: #121b27;
    alternate-background-color: #121b27;
    border: 0px;
    border-radius: 7px;
    gridline-color: transparent;
    outline: 0;
    selection-background-color: transparent;
    color: #e7eef7;
}
QTableWidget#UpdateCenterTable::item {
    border-bottom: 1px solid #1c2532;
    padding: 9px 10px;
    font-weight: 400;
}
QTableWidget#UpdateCenterTable::item:selected {
    background: transparent;
    color: #e7eef7;
}
QFrame#UpdateCenterHeader QLabel#DashboardTitle {
    font-size: 14pt;
}
QFrame#UpdateCenterHeader QLabel#DashboardSubtitle {
    color: #95a4b8;
}
QTableWidget#UpdateCenterTable QHeaderView::section {
    background: #121b27;
    border: 0px;
    border-bottom: 1px solid #223047;
    color: #d8e3ef;
    font-weight: 650;
    padding: 8px 10px;
}
"""

UPDATE_CENTER_DARK_GRAY_QSS = """
QFrame#UpdateCenterHeader {
    background: #222831;
    border: 1px solid #303945;
    border-radius: 7px;
}
QTableWidget#UpdateCenterTable {
    background: #222831;
    alternate-background-color: #222831;
    border: 0px;
    border-radius: 7px;
    gridline-color: transparent;
    outline: 0;
    selection-background-color: transparent;
    color: #edf2f7;
}
QTableWidget#UpdateCenterTable::item {
    border-bottom: 1px solid #29313b;
    padding: 9px 10px;
    font-weight: 400;
}
QTableWidget#UpdateCenterTable::item:selected {
    background: transparent;
    color: #edf2f7;
}
QFrame#UpdateCenterHeader QLabel#DashboardTitle {
    font-size: 14pt;
}
QFrame#UpdateCenterHeader QLabel#DashboardSubtitle {
    color: #aeb8c6;
}
QTableWidget#UpdateCenterTable QHeaderView::section {
    background: #222831;
    border: 0px;
    border-bottom: 1px solid #2e3744;
    color: #d8e3ef;
    font-weight: 650;
    padding: 8px 10px;
}
"""


DARK_GRAY_HELP_DETAIL_QSS = """
/* 1.6.3 dark-gray text polish: calmer readable typography for elegant dark-gray only. */
QTextEdit#HelpText, QTextBrowser#HelpText,
QTextEdit#DetailText, QTextBrowser#DetailText {
    background: #1f232b;
    color: #d4dce6;
    border: 1px solid #343f4d;
}
QTextEdit#HelpText QWidget, QTextBrowser#HelpText QWidget,
QTextEdit#DetailText QWidget, QTextBrowser#DetailText QWidget {
    background: #1f232b;
    color: #d4dce6;
}
"""

ACTION_ACCENTS_QSS = """
QPushButton#QuickActionButton[actionAccent="admin"],
QPushButton#OutlinePrimaryButton[actionAccent="execute"] {
    background: #0057b8; color: #ffffff; border-color: #0057b8;
}
QPushButton#QuickActionButton[actionAccent="admin"]:hover,
QPushButton#OutlinePrimaryButton[actionAccent="execute"]:hover {
    background: #004a9e; border-color: #004a9e;
}
QPushButton#QuickActionButton[actionAccent="admin"]:pressed,
QPushButton#OutlinePrimaryButton[actionAccent="execute"]:pressed {
    background: #003d82; border-color: #003d82;
}
QPushButton#QuickActionButton[actionAccent="admin"]:disabled,
QPushButton#OutlinePrimaryButton[actionAccent="execute"]:disabled {
    background: #426b99; color: #dde7f2; border-color: #426b99;
}
QPushButton#QuickActionButton[actionAccent="assistant"] {
    background: #16733a; color: #ffffff; border-color: #16733a;
}
QPushButton#QuickActionButton[actionAccent="assistant"]:hover {
    background: #126330; border-color: #126330;
}
QPushButton#QuickActionButton[actionAccent="assistant"]:pressed {
    background: #0d5026; border-color: #0d5026;
}
QPushButton#QuickActionButton[actionAccent="assistant"]:disabled {
    background: #4a765b; color: #e2eee6; border-color: #4a765b;
}
"""

def input_controls_qss(theme: str) -> str:
    """Shared 34-pixel inputs; explicitly compact controls keep their own size."""
    dark = theme in {"dark", "dark_gray"}
    arrow = asset_dir() / ("white/dropdown_arrow.svg" if dark else "dropdown_arrow.svg")
    accent = "#86bdf4" if dark else "#0057b8"
    return """
QComboBox {
    min-height: 32px;
    max-height: 32px;
    padding: 0px 30px 0px 10px;
}
QComboBox:hover, QComboBox:focus, QComboBox:on {
    border-color: ACCENT;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: 0px;
    background: transparent;
}
QComboBox::down-arrow {
    image: url("ARROW_PATH");
    width: 12px;
    height: 12px;
}
QLineEdit#SearchBox {
    min-height: 32px;
    max-height: 32px;
    padding: 0px 9px;
}
QLineEdit#SearchBox[compactSearch="true"] {
    min-height: 28px;
    max-height: 28px;
}
""".replace("ACCENT", accent).replace("ARROW_PATH", arrow.as_posix())


def command_order_qss(theme: str) -> str:
    """Compact styling belongs only to the command-order selector."""
    dark = theme in {"dark", "dark_gray"}
    arrow = asset_dir() / ("white/dropdown_arrow.svg" if dark else "dropdown_arrow.svg")
    accent = "#86bdf4" if dark else "#0057b8"
    return """
QComboBox#CommandOrderCombo {
    min-height: 28px;
    max-height: 28px;
    padding: 0px 30px 0px 10px;
    border-radius: 4px;
}
QComboBox#CommandOrderCombo:hover,
QComboBox#CommandOrderCombo:focus,
QComboBox#CommandOrderCombo:on {
    border-color: ACCENT;
}
QComboBox#CommandOrderCombo::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: 0px;
    background: transparent;
}
QComboBox#CommandOrderCombo::down-arrow {
    image: url("ARROW_PATH");
    width: 12px;
    height: 12px;
}
QComboBox#CommandOrderCombo QAbstractItemView {
    border-radius: 4px;
    padding: 3px;
    outline: 0px;
}
QComboBox#CommandOrderCombo QAbstractItemView::item {
    min-height: 26px;
    padding: 2px 8px;
}
""".replace("ACCENT", accent).replace("ARROW_PATH", arrow.as_posix())


def stylesheet_for_theme(theme: str) -> str:
    theme = str(theme or "light").strip().lower()
    inputs = input_controls_qss(theme) + command_order_qss(theme)
    if theme == "dark":
        return DARK_QSS + UPDATE_CENTER_DARK_QSS + ACTION_ACCENTS_QSS + inputs
    if theme == "dark_gray":
        return DARK_GRAY_QSS + UPDATE_CENTER_DARK_GRAY_QSS + DARK_GRAY_HELP_DETAIL_QSS + ACTION_ACCENTS_QSS + inputs
    if theme == "light_elegant":
        return LIGHT_ELEGANT_QSS + UPDATE_CENTER_LIGHT_ELEGANT_QSS + ACTION_ACCENTS_QSS + inputs
    return LIGHT_QSS + UPDATE_CENTER_LIGHT_QSS + ACTION_ACCENTS_QSS + inputs
