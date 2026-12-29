"""Photo-tile navigation over the existing command model and execution controls.

Cards only select commands. All execution, prerequisites, OS/mode filters,
confirmation, cancellation and reports belong to the existing MainWindow.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QTimer, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .app_info import APP_WINDOW_TITLE, APP_VERSION
from .comfort import ID_ROLE
from .command_catalog import find_command
from .command_grid import CommandGrid, CommandRow
from .content_height import ContentHeight
from .surface_widgets import SharedControls
from .layout_variant import LAYOUT_VARIANT
from .winget_prerequisite import WINGET_COMMAND_IDS, winget_executable
from .wrapping_row import WrappingRow


@dataclass(frozen=True)
class Area:
    key: str
    category: str
    title: str
    subtitle: str
    image: str
    icon: str


AREAS = (
    Area("help", "Soforthilfe", "Soforthilfe", "Assistenten und schnelle Hilfe", "help", "cat_quick.svg"),
    Area("repair", "Systemdateien", "System reparieren", "SFC, DISM und Systemdateien", "repair", "cat_system.svg"),
    Area("update", "Windows Update", "Windows Update", "Updates prüfen und reparieren", "update", "cat_update.svg"),
    Area(
        "hardware", "Diagnose", "Hardware & Leistung", "Systemstatus und Live-Monitor", "hardware", "cat_hardware.svg"
    ),
    Area("disk", "Datenträger", "Datenträger", "Laufwerke prüfen und Berichte", "disk", "cat_drive.svg"),
    Area(
        "network",
        "Netzwerk",
        "Netzwerk & Internet",
        "Verbindungen prüfen und zurücksetzen",
        "network",
        "cat_network.svg",
    ),
    Area("apps", "Store & Apps", "Programme & Apps", "WinGet, Store und Verwaltung", "apps", "cat_apps.svg"),
    Area(
        "energy", "Energie & Akku", "Energie & Akku", "Batteriebericht und Energieoptionen", "energy", "cat_energy.svg"
    ),
    Area(
        "recovery",
        "Boot & Wiederherstellung",
        "Start & Wiederherstellung",
        "Startoptionen und Wiederherstellung",
        "recovery",
        "cat_boot.svg",
    ),
)
AREA_BY_CATEGORY = {area.category: area for area in AREAS}


class PhotoCard(QAbstractButton):
    """One accessible keyboard-focusable button, with bounded paint work."""

    def __init__(
        self, shell, title: str, subtitle: str, image: str, icon: str, *, home: bool = False, unavailable: bool = False
    ):
        super().__init__()
        self.shell = shell
        self.title, self.subtitle, self.image_name, self.icon_name = title, subtitle, image, icon
        self.home, self.unavailable = home, unavailable
        self.setCheckable(not home)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(title)
        self.setAccessibleDescription(subtitle)
        self.setToolTip(title + "\n" + subtitle)
        self.setMinimumWidth(0)
        self.setFixedHeight((176 if shell.variant == "A" else 134) if home else 106)

    def paintEvent(self, event):
        colors = self.shell.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 9, 9)
        p.fillPath(path, QColor(colors["hover"] if self.underMouse() else colors["card"]))
        p.save()
        p.setClipPath(path)
        if self.shell.variant == "A":
            photo_h = 88 if self.home else 34
            photo_rect = QRect(0, 0, self.width(), photo_h)
            text_rect = QRect(62, photo_h + 12, self.width() - 85, self.height() - photo_h - 16)
            icon_rect = QRect(18, photo_h + 18, 30, 30)
        else:
            photo_w = min(126 if self.home else 94, max(72, self.width() // 4))
            photo_rect = QRect(0, 0, photo_w, self.height())
            text_rect = QRect(photo_w + 53, 18, self.width() - photo_w - 74, self.height() - 30)
            icon_rect = QRect(photo_w + 14, 22, 27, 27)
        self.shell.paint_photo(p, photo_rect, self.image_name)
        p.restore()
        self.shell.owner._icon(self.icon_name).paint(p, icon_rect)
        p.setPen(QColor(colors["muted"] if self.unavailable else colors["text"]))
        font = QFont(self.font())
        font.setPixelSize(16 if self.home else 15)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        title_h = max(20, QFontMetrics(font).boundingRect(text_rect, Qt.TextFlag.TextWordWrap, self.title).height())
        p.drawText(
            text_rect.adjusted(0, 0, 0, -(text_rect.height() - title_h)),
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop,
            self.title,
        )
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(QColor(colors["muted"]))
        sub = text_rect.adjusted(0, title_h + 7, 0, 0)
        p.drawText(sub, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop, self.subtitle)
        p.setPen(QColor(colors["blue"] if self.isChecked() or self.hasFocus() else colors["line"]))
        if self.isChecked() or self.hasFocus():
            pen = p.pen()
            pen.setWidth(2)
            p.setPen(pen)
        p.drawPath(path)
        p.end()


class Banner(QFrame):
    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.image_name = "overview"
        self.setObjectName("TileBanner")
        self.setMinimumHeight(76)
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(24, 10, 24, 10)
        self.layout_box.setSpacing(7)
        self.layout_box.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.heading = QLabel()
        self.heading.setObjectName("TileBannerTitle")
        self.heading.setWordWrap(True)
        self.subheading = QLabel()
        self.subheading.setObjectName("TileBannerSubtitle")
        self.subheading.setWordWrap(True)
        self.layout_box.addWidget(self.heading)
        self.layout_box.addWidget(self.subheading)

    def paintEvent(self, event):
        p = QPainter(self)
        r = self.rect()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), 9, 9)
        p.setClipPath(clip)
        self.shell.paint_photo(p, r, self.image_name)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        base = QColor("#17212d")
        gradient.setColorAt(0, base)
        gradient.setColorAt(0.52, QColor(23, 33, 45, 235))
        gradient.setColorAt(1, QColor(23, 33, 45, 40))
        p.fillRect(r, gradient)
        p.end()


class TileShell(QWidget):
    def __init__(self, window, *, variant=None):
        super().__init__()
        self.owner = window
        self.variant = variant or LAYOUT_VARIANT
        self.setObjectName("TileShell")
        self.setProperty("variant", self.variant)
        self.page = "home"
        self._command_signature = None
        self.command_cards = []
        self.home_cards = []
        self._photos, self._scaled_photos = {}, {}
        self._columns = 3
        self._in_navigation = False
        self._building = True
        self._detail_stacked = None
        self.output_visible = False
        self.active = False
        self.shared = SharedControls()
        self.output = window.output_frame
        self.storage = QWidget(self)
        self.storage.hide()
        self.setMinimumWidth(0)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.header = self._build_header()
        root.addWidget(self.header)
        self.breadcrumb_row = QWidget()
        crumb = QHBoxLayout(self.breadcrumb_row)
        crumb.setContentsMargins(18, 4, 18, 4)
        self.breadcrumb = QLabel()
        self.breadcrumb.setObjectName("TileCrumb")
        self.breadcrumb.setWordWrap(True)
        crumb.addWidget(self.breadcrumb, 1)
        self.shared.add(crumb, window.btn_quick_admin)
        self.shared.add(crumb, window.btn_quick_dashboard)
        self.shared.add(crumb, window.btn_quick_assistant)
        root.addWidget(self.breadcrumb_row)
        self.stack = QStackedWidget()
        self.home_scroll, self.home_body, self.home_layout = self._scroll_page()
        self.command_scroll, self.command_body, command_layout = self._scroll_page()
        self.stack.addWidget(self.home_scroll)
        self.stack.addWidget(self.command_scroll)
        root.addWidget(self.stack, 1)
        self.home_banner = Banner(self)
        self.home_layout.addWidget(self.home_banner)
        self.hero_buttons = []
        if self.variant == "B":
            hero_row = QHBoxLayout()
            for key, default, icon, method_name in (
                ("action.system_status", "Systemstatus", "ico_dashboard.svg", "show_system_status_dashboard"),
                ("action.repair_assistant", "Reparatur-Assistent", "ico_assistant.svg", "show_repair_assistant"),
            ):
                button = self._button(key, default, icon, lambda _checked=False, m=method_name: getattr(window, m)())
                hero_row.addWidget(button)
                self.hero_buttons.append((button, key, default, icon))
            hero_row.addStretch(1)
            self.home_banner.layout_box.addLayout(hero_row)
        self.home_grid = QGridLayout()
        self.home_grid.setSpacing(14)
        for area in AREAS:
            card = PhotoCard(
                self, self.area_text(area), self.area_text(area, subtitle=True), area.image, area.icon, home=True
            )
            card.clicked.connect(lambda _checked=False, a=area: self.navigate(a.category))
            card.setMaximumHeight(16_777_215)
            card.setMinimumHeight(176 if self.variant == "A" else 134)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.home_cards.append(card)
        self.home_layout.addLayout(self.home_grid, 1)
        # Retain the existing category-title model without a decorative subpage banner.
        self.page_banner = Banner(self)
        self.page_banner.setParent(self.storage)
        self.page_banner.hide()
        self.quick_row = QWidget()
        self.quick_layout = WrappingRow(self.quick_row)
        self.quick_layout.setContentsMargins(0, 0, 0, 0)
        self.quick_layout.setSpacing(8)
        self.quick_buttons = []
        for key, default, icon, method_name, categories in (
            (
                "action.system_status",
                "Systemstatus",
                "ico_dashboard.svg",
                "show_system_status_dashboard",
                ("Diagnose", "Stabilität & Hardware"),
            ),
            (
                "tiles.live",
                "Live-Monitor",
                "cat_hardware.svg",
                "show_live_system_monitor_dialog",
                ("Diagnose", "Stabilität & Hardware"),
            ),
            (
                "tiles.stability",
                "Hardware prüfen",
                "cat_hardware.svg",
                "show_hardware_stability_dialog",
                ("Diagnose", "Stabilität & Hardware"),
            ),
            (
                "tiles.updates",
                "Update-Center öffnen",
                "cat_update.svg",
                "show_windows_update_center",
                ("Windows Update",),
            ),
        ):
            button = self._button(key, default, icon, lambda _checked=False, m=method_name: getattr(window, m)())
            self.quick_layout.addWidget(button)
            self.quick_buttons.append((button, categories, key, default, icon))
        self.quick_layout.addStretch(1)
        command_layout.addWidget(self.quick_row)
        self.category_combo = QComboBox()
        self.category_combo.setObjectName("TileCategoryCombo")
        self.category_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.category_combo.setMinimumContentsLength(15)
        self.category_combo.setMaximumWidth(260)
        self.category_combo.currentIndexChanged.connect(self._category_changed)
        self.category_combo.setAccessibleName(window._tr("panel.categories", "Kategorien"))
        self.list_toggle = QCheckBox(self.storage)
        self.list_toggle.hide()
        self.list_toggle.toggled.connect(self._view_changed)
        self.list_action = QAction(window._tr("tiles.list", "Listenansicht"), window)
        self.list_action.setCheckable(True)
        self.list_action.toggled.connect(self.list_toggle.setChecked)
        self.list_toggle.toggled.connect(self.list_action.setChecked)
        list_panel = QFrame()
        list_panel.setObjectName("ListPanel")
        listing = QVBoxLayout(list_panel)
        listing.setContentsMargins(10, 10, 10, 10)
        listing.setSpacing(8)
        controls = QWidget()
        order = WrappingRow(controls)
        order.setContentsMargins(0, 0, 0, 0)
        order.setSpacing(8)
        order.addWidget(self.category_combo)
        self.shared.add(order, window.command_order_combo)
        order.addStretch(1)
        self.shared.add(order, window.comfort.favorite_button)
        self.commands_heading = QLabel()
        self.commands_heading.setObjectName("GridHeading")
        self.risk_legend = QLabel()
        self.risk_legend.setObjectName("GridRiskLegend")
        heading_row = QHBoxLayout()
        heading_row.addWidget(self.commands_heading, 1)
        heading_row.addWidget(self.risk_legend)
        list_panel.layout().insertLayout(0, heading_row)
        list_panel.layout().insertWidget(1, controls)
        self._card_pool = {}
        self.card_container = CommandGrid()
        window.command_tree.itemClicked.connect(lambda *_: self._reveal_action())
        self.command_grid = self.card_container.grid
        list_panel.layout().insertWidget(2, self.card_container)
        self.shared.add(listing, window.command_tree, 1)
        self.shared.add(listing, window.comfort.empty_row)
        self._height_controllers = [ContentHeight(editor) for editor in
                                    (window.command_tree, window.detail_text, window.detail_code)]
        command_layout.addWidget(list_panel)
        command_layout.addWidget(self._compose_detail(), 1)
        self.footer = self._build_footer()
        root.addWidget(self.footer)
        window.command_tree.model().layoutChanged.connect(self.refresh_commands)
        window.command_tree.currentItemChanged.connect(self._selection_changed)
        window.search.textChanged.connect(self._search_navigate)
        self._building = False
        self.refresh_theme()
        self.refresh_text()
        self.resize_content()

    def _scroll_page(self):
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("TilePage")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(18, 10, 18, 12)
        layout.setSpacing(12)
        scroll.setWidget(body)
        return scroll, body, layout

    def _button(self, key, default, icon, callback):
        button = QPushButton(self.owner._tr(key, default))
        button.setIcon(self.owner._icon(icon))
        button.setIconSize(QSize(18, 18))
        button.setFixedHeight(34)
        button.clicked.connect(callback)
        return button

    def _build_header(self):
        frame = QFrame()
        frame.setObjectName("TileHeader")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(18, 5, 18, 5)
        layout.setSpacing(8)
        self.brand = QLabel(APP_WINDOW_TITLE)
        self.brand.setObjectName("TileBrand")
        layout.addWidget(self.brand)
        self.nav_buttons = []
        for key, default, icon, category in (
            ("tiles.start", "Start", "ico_home.svg", "home"),
            ("panel.commands", "Befehle", "ico_terminal.svg", "__all__"),
            ("tiles.diagnosis", "Diagnose", "cat_diag.svg", "Diagnose"),
            ("tiles.tools", "Werkzeuge", "cat_tools.svg", "Systemwerkzeuge"),
        ):
            button = self._button(key, default, icon, lambda _checked=False, c=category: self.navigate(c))
            button.setCheckable(True)
            button.setObjectName("TileNavButton")
            layout.addWidget(button)
            self.nav_buttons.append((button, key, default, icon, category))
        self.start_button = self.nav_buttons[0][0]
        self.help_button = self._button("menu.help", "Hilfe", "ico_help.svg", self.owner.show_help)
        layout.addWidget(self.help_button)
        layout.addStretch(1)
        self.shared.add(layout, self.owner.search, 1)
        return frame

    def _build_footer(self):
        frame = QFrame()
        frame.setObjectName("TileFooter")
        row = QHBoxLayout(frame)
        row.setContentsMargins(18, 5, 18, 5)
        self.footer_buttons = []
        for key, default, icon, callback in (
            ("category.all", "Alle Befehle", "ico_terminal.svg", lambda: self.navigate("__all__")),
            ("comfort.favorites", "Favoriten", "ico_status_ready.svg", lambda: self.navigate("__favorites__")),
            ("tiles.reports", "Berichte", "ico_export.svg", self.owner.show_report_library),
            ("tiles.output", "Ausgabe / Protokoll", "ico_terminal.svg", self.owner.show_output_viewer),
        ):
            button = self._button(key, default, icon, callback)
            self.footer_buttons.append((button, key, default, icon))
            row.addWidget(button)
        row.addStretch(1)
        self.variant_label = QLabel(APP_VERSION)
        row.addWidget(self.variant_label)
        return frame

    def _compose_detail(self):
        w = self.owner
        detail = QFrame()
        detail.setObjectName("DetailPanel")
        layout = QVBoxLayout(detail)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(9)
        heading = QHBoxLayout()
        layout.addLayout(heading)
        self.shared.add(heading, w.detail_title, 1)
        self.shared.add(heading, w.comfort.selected_report_button)
        self.shared.add(layout, w.detail_meta)
        self.detail_body = QWidget()
        self.detail_grid = QGridLayout(self.detail_body)
        self.detail_grid.setContentsMargins(0, 0, 0, 0)
        self.detail_grid.setSpacing(14)
        self.shared.add(self.detail_grid, w.detail_text, 0, 0, Qt.AlignmentFlag.AlignTop)
        self.detail_tools = QWidget()
        tools = QVBoxLayout(self.detail_tools)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(8)
        self.shared.add(tools, w.detail_code_label)
        self.shared.add(tools, w.detail_code)
        actions = QGridLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        tools.addLayout(actions)
        for index, button in enumerate((w.btn_execute, w.btn_terminal, w.btn_copy_selected, w.btn_details_selected)):
            self.shared.add(actions, button, index // 2, index % 2)
        self.shared.add(tools, w.output_frame)
        self.output_hint = QLabel()
        self.output_hint.setWordWrap(True)
        self.output_hint.setObjectName("GridOutputHint")
        w.output_frame.layout().addWidget(self.output_hint)
        tools.addStretch(1)
        self.detail_grid.addWidget(self.detail_tools, 0, 1)
        self.detail_grid.setColumnStretch(0, 3)
        self.detail_grid.setColumnStretch(1, 2)
        layout.addWidget(self.detail_body, 1)
        self.classic_detail_policy = w.detail_text.sizePolicy()
        return detail

    def resume(self):
        if self._displayed_theme != self.owner.theme:
            self.refresh_theme()
        if self._displayed_language != self.owner.language or self.list_action not in self.owner.menu_view.actions():
            self.refresh_text()
        else:
            self.refresh_commands()
        self.resize_content()

    def set_active(self, tiles):
        w = self.owner
        self.active = tiles
        self.shared.move_to(tiles)
        self.list_action.setVisible(tiles)
        self.output_hint.setVisible(tiles)
        for controller in self._height_controllers:
            controller.set_enabled(tiles)
        w.search.setMinimumWidth(170 if tiles else 240)
        w.search.setMaximumWidth(340 if tiles else 16_777_215)
        for button in (w.btn_quick_admin, w.btn_quick_dashboard, w.btn_quick_assistant):
            button.setMinimumHeight(34 if tiles else 32)
            button.setMaximumHeight(34 if tiles else 16_777_215)
            button.setIconSize(QSize(18, 18) if tiles else QSize(24, 24))
        w.btn_quick_dashboard.show()
        w.btn_quick_assistant.show()
        w.command_tree.setVisible(not tiles or self.list_toggle.isChecked())
        w.btn_output_clear.setVisible(not tiles)
        w.btn_output_save.setVisible(not tiles)
        w.btn_toggle_output.setVisible(not tiles)
        w.btn_output_show.setMaximumHeight(34 if tiles else 16_777_215)
        if tiles:
            w.detail_text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self._detail_stacked = None
        else:
            w.detail_text.setSizePolicy(self.classic_detail_policy)
        w._sync_output_editor()
        w.comfort.selection_changed()

    def area_text(self, area, *, subtitle=False):
        suffix = "subtitle" if subtitle else "title"
        return self.owner._tr(f"tiles.{area.key}.{suffix}", area.subtitle if subtitle else area.title)

    def paint_photo(self, painter: QPainter, rect: QRect, name: str):
        if self.variant == "B" and name != "overview":
            name = "b_" + name
        path = self.window_asset_dir / "tiles" / f"{name}.jpg"
        if name not in self._photos:
            self._photos[name] = QPixmap(str(path))
        source = self._photos[name]
        if source.isNull():
            painter.fillRect(rect, QColor(self.colors["card"]))
            return
        key = (name, rect.width(), rect.height(), round(self.devicePixelRatioF(), 2))
        photo = self._scaled_photos.get(key)
        if photo is None:
            ratio = self.devicePixelRatioF()
            photo = source.scaled(
                round(rect.width() * ratio),
                round(rect.height() * ratio),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            photo.setDevicePixelRatio(ratio)
            if len(self._scaled_photos) >= 80:
                self._scaled_photos.clear()
            self._scaled_photos[key] = photo
        width, height = photo.width() / photo.devicePixelRatio(), photo.height() / photo.devicePixelRatio()
        painter.save()
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        painter.drawPixmap(
            round(rect.x() + (rect.width() - width) / 2), round(rect.y() + (rect.height() - height) / 2), photo
        )
        painter.restore()

    @property
    def window_asset_dir(self) -> Path:
        from .runtime_paths import asset_dir

        return asset_dir()

    def refresh_theme(self):
        self._displayed_theme = self.owner.theme
        dark = self.owner._icon_palette.dark
        self.colors = (
            {
                "bg": "#1c232c",
                "card": "#262e39",
                "hover": "#2c3847",
                "line": "#414c5b",
                "text": "#f0f4fa",
                "muted": "#b3c0d2",
                "blue": "#269bff",
            }
            if dark
            else {
                "bg": "#f1f4f8",
                "card": "#ffffff",
                "hover": "#e8f2ff",
                "line": "#c5d1df",
                "text": "#1a2c42",
                "muted": "#52677e",
                "blue": "#006bc7",
            }
        )
        c = self.colors
        self.setStyleSheet(f"""
            QWidget#TileShell, QWidget#TilePage {{ background: {c["bg"]}; }}
            QFrame#TileHeader, QFrame#TileFooter {{ background: {c["bg"]}; border: 0; border-bottom: 1px solid {c["line"]}; }}
            QLabel#TileBrand {{ font-size: 14px; font-weight: 600; }}
            QLabel#GridHeading {{ font-size: 18px; font-weight: 600; }}
            QLabel#GridRiskLegend {{ font-size: 11px; color: {c["muted"]}; }}
            QLabel#DetailTitle {{ font-size: 20px; font-weight: 600; }}
            QLabel#GridOutputHint {{ color: {c["muted"]}; font-size: 12px; }}
            QLabel#TileCrumb {{ color: {c["muted"]}; font-size: 13px; }}
            QFrame#TileBanner QLabel {{ background: transparent; color: #f4f7fc; }}
            QLabel#TileBannerTitle {{ font-size: 26px; font-weight: 700; }}
            QLabel#TileBannerSubtitle {{ font-size: 15px; color: #c2d1e5; }}
            QPushButton#TileNavButton {{ min-height: 0px; padding: 0px 12px; font-weight: 500; }}
            QPushButton#TileNavButton:checked {{ background: #087adb; color: white; border: 1px solid #2ca1ff; }}
            QWidget#TileShell QAbstractButton:focus {{ border: 2px solid {c["blue"]}; }}
        """)
        for button, _key, _default, icon, _category in self.nav_buttons:
            button.setIcon(self.owner._icon(icon))
        self.help_button.setIcon(self.owner._icon("ico_help.svg"))
        for button, _cats, _key, _default, icon in self.quick_buttons:
            button.setIcon(self.owner._icon(icon))
        for button, _key, _default, icon in self.footer_buttons + self.hero_buttons:
            button.setIcon(self.owner._icon(icon))
        for card in self.home_cards + self.command_cards:
            card.update()

    def refresh_text(self):
        w = self.owner
        self._displayed_language = w.language
        for button, key, default, _icon, _category in self.nav_buttons:
            button.setText(w._tr(key, default))
        self.help_button.setText(w._tr("menu.help", "Hilfe"))
        for button, _cats, key, default, _icon in self.quick_buttons:
            button.setText(w._tr(key, default))
        for button, key, default, _icon in self.footer_buttons + self.hero_buttons:
            button.setText(w._tr(key, default))
        self.output_hint.setText(
            w._tr("live303.hint", "Das vollständige Protokoll öffnet sich in einem eigenen Fenster.")
        )
        if getattr(w, "_live_output_dialog", None) is not None:
            w._live_output_dialog.refresh_text()
        self.list_toggle.setText(w._tr("tiles.list", "Listenansicht"))
        self.list_action.setText(self.list_toggle.text())
        if self.list_action not in w.menu_view.actions():
            w.menu_view.addSeparator()
            w.menu_view.addAction(self.list_action)
        self.risk_legend.setText(
            w._tr("table.risk", "Risiko")
            + ": "
            + " &nbsp; ".join(
                f'<span style="color:{color}">● {w._risk_label(risk)}</span>'
                for risk, color in (("niedrig", "#78be98"), ("mittel", "#dba65d"), ("hoch", "#ef8e8a"))
            )
        )
        for area, card in zip(AREAS, self.home_cards, strict=True):
            card.title, card.subtitle = self.area_text(area), self.area_text(area, subtitle=True)
            card.setAccessibleName(card.title)
            card.setToolTip(card.title + "\n" + card.subtitle)
            card.update()
        self.home_banner.heading.setText(
            w._tr(
                "tiles.home_a" if self.variant == "A" else "tiles.home_b",
                "Was möchtest du tun?" if self.variant == "A" else "Dein Windows. Klar im Blick.",
            )
        )
        self.home_banner.subheading.setText(w._tr("tiles.home_subtitle", "Windows verstehen. Probleme gezielt lösen."))
        self._command_signature = None
        self.refresh_commands()
        self._update_page_heading()

    def _sync_categories(self):
        w = self.owner
        self.category_combo.blockSignals(True)
        self.category_combo.clear()
        for index in range(w.category_list.count()):
            item = w.category_list.item(index)
            self.category_combo.addItem(item.icon(), item.text(), item.data(ID_ROLE))
        selected = w.category_list.currentItem()
        if selected:
            self.category_combo.setCurrentIndex(self.category_combo.findData(selected.data(ID_ROLE)))
        self.category_combo.blockSignals(False)

    def _category_changed(self, index):
        if index >= 0 and not self._building:
            self.navigate(str(self.category_combo.itemData(index)), clear_search=False)

    def navigate(self, category="home", *, clear_search=True):
        if self._in_navigation:
            return
        self._in_navigation = True
        try:
            if category == "home":
                self.page = "home"
                self.stack.setCurrentWidget(self.home_scroll)
            else:
                self.page = "commands"
                self.stack.setCurrentWidget(self.command_scroll)
                if clear_search:
                    self.owner.search.clear()
                self.owner._populate_categories()
                for index in range(self.owner.category_list.count()):
                    item = self.owner.category_list.item(index)
                    if item.data(ID_ROLE) == category:
                        self.owner.category_list.setCurrentRow(index)
                        break
                else:
                    # A category may be hidden by the existing beginner/maintenance policy.
                    # Show the actual available selection rather than bypassing that policy.
                    self.owner.category_list.setCurrentRow(0)
                self.owner._populate_commands()
                self.command_scroll.verticalScrollBar().setValue(0)
            self._update_page_heading()
            for button, _key, _default, _icon, value in self.nav_buttons:
                button.setChecked(
                    value == "home" if self.page == "home" else value == (self.owner._current_category() or "__all__")
                )
        finally:
            self._in_navigation = False

    def _update_page_heading(self):
        if not self.active:
            return
        category = self.owner._current_category()
        area = AREA_BY_CATEGORY.get(category)
        title = self.area_text(area) if area else self.owner._category_label(category)
        subtitle = (
            self.area_text(area, subtitle=True)
            if area
            else self.owner._tr("tiles.choose", "Befehl auswählen, Beschreibung lesen und gezielt starten.")
        )
        self.page_banner.setMaximumHeight(84)
        self.page_banner.heading.setText(title)
        self.page_banner.subheading.setText(subtitle)
        self.page_banner.image_name = area.image if area else "overview"
        self.page_banner.update()
        start = self.owner._tr("tiles.start", "Start")
        self.breadcrumb.setText(start if self.page == "home" else f"{start}  ›  {title}")
        for button, _key, _default, _icon, value in self.nav_buttons:
            button.setChecked(value == "home" if self.page == "home" else value == (category or "__all__"))
        any_visible = False
        for button, categories, _key, _default, _icon in self.quick_buttons:
            visible = category in categories
            button.setVisible(visible)
            any_visible |= visible
        self.quick_row.setVisible(any_visible)
        show_quick = self.page != "home" or self.variant != "B"
        self.owner.btn_quick_dashboard.setVisible(self.width() >= 900 and show_quick)
        self.owner.btn_quick_assistant.setVisible(self.width() >= 1100 and show_quick)

    def _search_navigate(self, text):
        if self.active and text and self.page == "home" and not self._in_navigation:
            self.navigate("__all__", clear_search=False)

    def refresh_commands(self):
        if self._building or not self.active:
            return
        self._sync_categories()
        self._update_page_heading()
        tree = self.owner.command_tree
        ids = tuple(tree.topLevelItem(i).data(0, ID_ROLE) for i in range(tree.topLevelItemCount()))
        winget_missing = not winget_executable()
        signature = (ids, self.owner.language, self.owner.theme, winget_missing)
        if signature != self._command_signature:
            self._command_signature = signature
            self._render_cards(ids, winget_missing)
        self._selection_changed()

    def _render_cards(self, ids=None, winget_missing=None):
        if ids is None:
            ids = self._command_signature[0] if self._command_signature else ()
        if winget_missing is None:
            winget_missing = not winget_executable()
        cards = []
        for index, command_id in enumerate(ids):
            spec = find_command(command_id)
            if spec is None:
                item = self.owner.command_tree.topLevelItem(index)
                title, subtitle, icon = item.text(0), item.toolTip(0), "cat_plugins.svg"
            else:
                area = AREA_BY_CATEGORY.get(spec.category)
                title = self.owner._command_title(spec)
                subtitle = self.owner._risk_label(spec.risk) + " · " + self.owner._command_runtime(spec)
                icon = area.icon if area else "cat_tools.svg"
            unavailable = command_id in WINGET_COMMAND_IDS and winget_missing
            if unavailable:
                subtitle = self.owner._tr("prerequisite247.winget_missing")
            card = self._card_pool.get(command_id)
            signature = (title, subtitle, icon, unavailable, self.owner.language, self.owner.theme)
            if card is None or card._presentation != signature:
                if card is not None:
                    card.hide()
                    card.deleteLater()
                card = CommandRow(self, command_id, title, subtitle, icon, unavailable)
                card._presentation = signature
                self._card_pool[command_id] = card
            cards.append(card)
        self.command_cards = cards
        self.card_container.replace(cards)
        self.commands_heading.setText(
            self.owner._tr(
                "grid302.count", "{area} · {count} Befehle", area=self.page_banner.heading.text(), count=len(ids)
            )
        )
        self._view_changed(self.list_toggle.isChecked())
        self._selection_changed()

    def select_command(self, command_id):
        tree = self.owner.command_tree
        for index in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(index)
            if item.data(0, ID_ROLE) == command_id:
                tree.setCurrentItem(item)
                self._selection_changed()
                self._reveal_action()
                return

    def _reveal_action(self):
        if self.active and self.page == "commands":
            QTimer.singleShot(0, self, self._scroll_to_action)

    def _scroll_to_action(self):
        if self.active and self.page == "commands" and self.owner._selected_spec():
            self.command_scroll.ensureWidgetVisible(self.owner.btn_execute, 12, 90)

    def reveal_selection(self):
        self.page = "commands"
        self.stack.setCurrentWidget(self.command_scroll)
        self._update_page_heading()

    def _selection_changed(self, *_args):
        if not self.active:
            return
        for card in self.command_cards:
            card.setChecked(card.command_id == self.owner.selected_command_id)
        for controller in getattr(self, "_height_controllers", ()):
            controller.schedule()

    def _view_changed(self, checked):
        self.card_container.setVisible(not checked)
        self.owner.command_tree.setVisible(checked)
        for controller in self._height_controllers:
            controller.schedule()

    def show_output(self):
        """Reveal compact execution status without opening or enlarging the log."""
        self.reveal_selection()
        self.output_visible = True
        self.owner.output_collapsed = False
        self.owner._apply_output_panel_state()

    def refresh_output_state(self):
        self.output.show()
        self.owner.run_feedback.setVisible(bool(self.owner.run_feedback.text()))
        self.owner.btn_cancel.setVisible(self.owner.runner is not None)
        if self.owner.output.parentWidget() is self.storage:
            self.owner.output.hide()
        for controller in self._height_controllers:
            controller.schedule()

    def resize_content(self):
        if not self.active:
            return
        width = self.width()
        columns = 3 if width >= 1080 else 2 if width >= 660 else 1
        self._columns = columns
        for index, card in enumerate(self.home_cards):
            self.home_grid.addWidget(card, index // columns, index % columns)
        rows = (len(self.home_cards) + columns - 1) // columns
        for index in range(3):
            self.home_grid.setColumnStretch(index, 1 if index < columns else 0)
        for row in range(9):
            self.home_grid.setRowStretch(row, 1 if row < rows else 0)
        self.card_container.reflow()
        stacked = width < 1100
        if stacked != self._detail_stacked:
            self._detail_stacked = stacked
            self.detail_grid.removeWidget(self.owner.detail_text)
            self.detail_grid.removeWidget(self.detail_tools)
            self.detail_grid.addWidget(self.owner.detail_text, 0, 0, 1, 2 if stacked else 1, Qt.AlignmentFlag.AlignTop)
            self.detail_grid.addWidget(
                self.detail_tools, 1 if stacked else 0, 0 if stacked else 1, 1, 2 if stacked else 1
            )
        self.brand.setVisible(width >= 1450)
        self.help_button.setVisible(width >= 1020)
        self.home_banner.setMinimumHeight(96 if self.variant == "A" else 150)
        self.home_banner.setMaximumHeight(110 if self.variant == "A" else 170)
        self.owner.command_tree.setVisible(self.list_toggle.isChecked())
        show_quick = self.page != "home" or self.variant != "B"
        self.owner.btn_quick_dashboard.setVisible(width >= 900 and show_quick)
        self.owner.btn_quick_assistant.setVisible(width >= 1100 and show_quick)
        for controller in self._height_controllers:
            controller.schedule()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._building:
            self.resize_content()
