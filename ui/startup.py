import sqlite3
from pathlib import Path

from PySide6.QtCore import QFileInfo, QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.startup_history import save_startup_history
from core.startup_manager import (
    get_startup_inventory,
    get_startup_protection,
    get_startup_status,
    set_startup_status,
)
from ui.package_icons import package_icon
from ui.startup_history import StartupHistory


class StartupWorker(QThread):

    results_ready = Signal(object)
    error = Signal(str)

    def run(self):

        try:

            self.results_ready.emit(
                get_startup_inventory()
            )

        except Exception as error:

            log_error()
            self.error.emit(str(error))


class Startup(QWidget):

    def __init__(self):

        super().__init__()

        self.entries = []
        self.loaded = False

        self.icon_provider = QFileIconProvider()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 30, 35, 30)
        layout.setSpacing(12)

        self._build_header(layout)
        self._build_summary(layout)
        self._build_controls(layout)
        self._build_startup_table(layout)
        self._apply_styles()
        self._setup_worker()

    def _build_header(self, layout):
        # Page header

        category = QLabel("SYSTEM OPTIMIZATION")

        category.setStyleSheet("""
            color: #A78BFA;
            font-weight: bold;
            font-size: 11px;
        """)

        title = QLabel("Startup Manager")

        title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 30px;
            font-weight: bold;
        """)

        subtitle = QLabel(
            "Monitor applications configured "
            "to start with Windows."
        )

        subtitle.setStyleSheet("""
            color: #9898AC;
            font-size: 14px;
        """)

        for widget in (category, title, subtitle):
            layout.addWidget(widget)

        layout.addSpacing(12)

    def _build_summary(self, layout):
        # Summary cards

        cards = QHBoxLayout()

        self.counts = {}

        for name, color in (
            ("Total", "#C4B5FD"),
            ("Enabled", "#86EFAC"),
            ("Disabled", "#A1A1B5"),
            ("Other", "#FBBF24"),
        ):

            card = QFrame()
            card.setObjectName("startupCard")

            card_layout = QVBoxLayout(card)

            card_layout.setContentsMargins(
                16, 12, 16, 12
            )

            card_layout.addWidget(QLabel(name))

            value = QLabel("--")

            value.setStyleSheet(f"""
                color: {color};
                font-size: 28px;
                font-weight: bold;
            """)

            card_layout.addWidget(value)

            self.counts[name] = value

            cards.addWidget(card, 1)

        layout.addLayout(cards)

    def _build_controls(self, layout):
        # Search and filters

        controls = QHBoxLayout()

        self.search = QLineEdit()

        self.search.setPlaceholderText(
            "Search applications..."
        )

        self.filter = QComboBox()

        self.filter.addItems([
            "All",
            "Enabled",
            "Disabled",
            "Other"
        ])

        self.filter.setView(QListView())

        self.filter.setMinimumWidth(100)
        self.filter.setFixedHeight(40)

        self.filter.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        arrow = (
            Path(__file__).resolve().parent.parent
            / "assets"
            / "icons"
            / "chevron-down.svg"
        ).as_posix()

        self.filter.setStyleSheet(f"""

            QComboBox {{
                background: #211D30;
                color: #F4F4F5;
                border: 1px solid #493563;
                border-radius: 9px;
                padding: 0px 38px 0px 13px;
                font-size: 13px;
                font-weight: 600;
            }}

            QComboBox:hover,
            QComboBox:focus,
            QComboBox:on {{
                border-color: #A78BFA;
                background: #282039;
            }}

            QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: center right;
                width: 32px;
                border: none;
            }}

            QComboBox::down-arrow {{
                image: url("{arrow}");
                width: 16px;
                height: 16px;
            }}

            QComboBox QAbstractItemView {{
                background: #211D30;
                color: #F4F4F5;
                border: 1px solid #493563;
                outline: none;
                padding: 4px;
                selection-background-color: #38265D;
                selection-color: #FFFFFF;
            }}

            QComboBox QAbstractItemView::item {{
                min-height: 24px;
                padding: 2px 8px;
                border-radius: 4px;
            }}

            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 3px 1px;
                border: none;
            }}

            QScrollBar::handle:vertical {{
                background: #45405C;
                min-height: 24px;
                border-radius: 3px;
            }}

            QScrollBar::handle:vertical:hover {{
                background: #A78BFA;
            }}

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0px;
            }}

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {{
                background: transparent;
            }}

        """)

        self.refresh = QPushButton("Refresh")

        self.history_button = QPushButton("History")

        self.history_button.setStyleSheet("""

            QPushButton {
                background: #252039;
                color: #C4B5FD;
                border: 1px solid #493563;
                border-radius: 8px;
                padding: 12px 20px;
                font-weight: bold;
            }

            QPushButton:hover {
                background: #38265D;
                border-color: #A78BFA;
            }

            QPushButton:pressed {
                background: #30234D;
            }

        """)

        self.history_button.clicked.connect(
            self.open_startup_history
        )

        controls.addWidget(self.search, 1)
        controls.addWidget(self.filter)
        controls.addWidget(self.history_button)
        controls.addWidget(self.refresh)

        layout.addLayout(controls)

        # Scan status

        self.status = QLabel("Ready")

        self.status.setStyleSheet(
            "color: #9898AC;"
        )

        layout.addWidget(self.status)

    def _build_startup_table(self, layout):
        # Startup applications table

        self.table = QTreeWidget()

        self.table.setHeaderLabels([
            "Application",
            "Publisher",
            "Status",
            "Source"
        ])

        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setIconSize(QSize(24, 24))

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        header = self.table.header()
        header.setStretchLastSection(False)

        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            2,
            QHeaderView.ResizeMode.ResizeToContents
        )

        header.setSectionResizeMode(
            3,
            QHeaderView.ResizeMode.ResizeToContents
        )

        layout.addWidget(self.table, 1)
        self.table.itemDoubleClicked.connect(
            self.show_entry_details
        )

    def _apply_styles(self):
        # Styling

        self.setStyleSheet("""

            QLabel {
                color: #F4F4F5;
            }

            QFrame#startupCard {
                background: #171523;
                border: 1px solid #363348;
                border-radius: 12px;
            }

            QLineEdit, QComboBox {
                background: #171523;
                color: #F4F4F5;
                border: 1px solid #363348;
                border-radius: 8px;
                padding: 10px;
            }

            QComboBox QAbstractItemView {
                background: #211D30;
                color: #F4F4F5;
                selection-background-color: #38265D;
            }

            QPushButton {
                background: #7C3AED;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-weight: bold;
            }

            QPushButton:hover {
                background: #8B5CF6;
            }

            QPushButton:disabled {
                background: #282538;
                color: #9898AC;
            }

            QTreeWidget {
                background: #171523;
                color: #F4F4F5;
                border: 1px solid #363348;
                border-radius: 10px;
                outline: none;
                font-size: 13px;
            }

            QTreeWidget::item {
                height: 46px;
                padding-left: 8px;
                border-bottom: 1px solid #282538;
            }

            QTreeWidget::item:hover {
                background-color: #211D30;
            }

            QTreeWidget::item:selected {
                background-color: #30234D;
            }

            QHeaderView { background: transparent; }
            QHeaderView::section:first { border-top-left-radius: 9px; }
            QHeaderView::section {
                background: #211D30;
                color: #C4B5FD;
                border: none;
                padding: 12px;
                font-weight: bold;
            }

            QScrollBar:vertical {
                background: transparent;
                width: 10px;
            }

            QScrollBar::handle:vertical {
                background: #45405C;
                min-height: 35px;
                border-radius: 5px;
            }

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0px;
            }

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background: transparent;
            }

        """)

    def _setup_worker(self):
        # Background worker

        self.worker = StartupWorker(self)

        self.worker.results_ready.connect(
            self.display_results
        )

        self.worker.error.connect(
            self.show_error
        )

        self.worker.finished.connect(
            self.scan_finished
        )

        # Controls

        self.refresh.clicked.connect(
            self.start_scan
        )

        self.search.textChanged.connect(
            self.apply_filter
        )

        self.filter.currentTextChanged.connect(
            self.apply_filter
        )

    def showEvent(self, event):

        super().showEvent(event)

        if not self.loaded:
            self.start_scan()

    def start_scan(self):

        if self.worker.isRunning():
            return

        self.refresh.setEnabled(False)

        self.status.setText(
            "Scanning startup entries..."
        )

        self.worker.start()

    def scan_finished(self):

        self.refresh.setEnabled(True)

    def show_error(self, error):

        self.status.setText(
            "Scan failed. Click Refresh to retry."
        )

        self.status.setToolTip(error)

    def display_results(self, result):

        self.loaded = True
        self.entries = result["entries"]

        total = len(self.entries)

        enabled = sum(
            e["status"] == "Enabled"
            for e in self.entries
        )

        disabled = sum(
            e["status"] == "Disabled"
            for e in self.entries
        )

        for name, count in (
            ("Total", total),
            ("Enabled", enabled),
            ("Disabled", disabled),
            ("Other", total - enabled - disabled)
        ):

            self.counts[name].setText(str(count))

        self.table.clear()

        for entry in self.entries:

            item = QTreeWidgetItem([
                entry["display_name"],
                entry["publisher"],
                entry["status"],
                entry["source"]
            ])

            item.setData(
                0,
                Qt.ItemDataRole.UserRole,
                entry
            )

            item.setToolTip(
                0,
                entry.get("command")
                or entry.get("path")
                or entry["name"]
            )

            item.setToolTip(
                3,
                entry["scope"]
            )

            # Application icon

            path = entry.get("executable")

            if entry["source"] == "Packaged app":
                icon = package_icon(entry)
                if not icon.isNull():
                    item.setIcon(0, icon)
                else:
                    item.setIcon(0, self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
            elif path:
                item.setIcon(
                    0,
                    self.icon_provider.icon(
                        QFileInfo(path)
                    )
                )

            else:

                item.setIcon(
                    0,
                    self.style().standardIcon(
                        QStyle.StandardPixmap.SP_FileIcon
                    )
                )

            reason = get_startup_protection(entry)

            item.setToolTip(
                2,
                reason or "Startup change eligible for review"
            )

            # Status color

            color = {
                "Enabled": "#86EFAC",
                "Disabled": "#C4B5FD",
                "One-time": "#FBBF24",
                "Invalid": "#F87171"
            }.get(
                entry["status"],
                "#9898AC"
            )

            item.setForeground(
                2,
                QColor(color)
            )

            self.table.addTopLevelItem(item)

        self.status.setText(
            f"{total} entries detected  |  "
            f"{len(result['errors'])} scan errors"
        )

        self.status.setToolTip(
            "\n".join(
                str(e)
                for e in result["errors"]
            )
        )

        self.apply_filter()

    def apply_filter(self, *_):

        query = self.search.text().strip().casefold()

        status = self.filter.currentText()

        for index in range(
            self.table.topLevelItemCount()
        ):

            item = self.table.topLevelItem(index)

            entry = item.data(
                0,
                Qt.ItemDataRole.UserRole
            )

            searchable = " ".join(
                str(v)
                for v in entry.values()
            ).casefold()

            matches = (
                status == "All"
                or status == entry["status"]
                or (
                    status == "Other"
                    and entry["status"] not in (
                        "Enabled",
                        "Disabled"
                    )
                )
            )

            item.setHidden(
                not (
                    query in searchable
                    and matches
                )
            )

    def show_entry_details(self, item=None, column=0):

        if not isinstance(item, QTreeWidgetItem):
            item = self.table.currentItem()

        if item is None or item.isHidden():
            return

        entry = item.data(
            0,
            Qt.ItemDataRole.UserRole
        )

        if not entry:
            return

        dialog = QDialog(self)
        dialog.finished.connect(dialog.deleteLater)
        dialog.setWindowTitle("Startup Entry Details")
        dialog.resize(720, 620)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        # Label helper

        def label(text, style=""):

            widget = QLabel()

            widget.setTextFormat(
                Qt.TextFormat.PlainText
            )

            widget.setText(str(text))
            widget.setWordWrap(True)

            widget.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

            if style:
                widget.setStyleSheet(style)

            return widget

        self._build_entry_header(layout, entry, item, label)
        self._build_entry_cards(layout, entry, label)
        self._build_entry_notice(layout, label)
        self._build_entry_actions(layout, dialog, entry)
        self._apply_entry_styles(dialog)
        dialog.exec()

    def _build_entry_header(self, layout, entry, item, label):
        # Application header

        top = QHBoxLayout()

        icon = QLabel()
        icon.setFixedSize(48, 48)

        icon.setPixmap(
            item.icon(0).pixmap(48, 48)
        )

        top.addWidget(icon)

        identity = QVBoxLayout()

        identity.addWidget(
            label(
                entry["display_name"],
                """
                font-size: 24px;
                font-weight: bold;
                """
            )
        )

        identity.addWidget(
            label(
                entry["publisher"],
                "color: #A1A1B5;"
            )
        )

        top.addLayout(identity, 1)

        # Status badge

        color = {
            "Enabled": "#86EFAC",
            "Disabled": "#C4B5FD"
        }.get(
            entry["status"],
            "#FBBF24"
        )

        badge = label(entry["status"])

        badge.setStyleSheet(f"""
            background: #252039;
            color: {color};
            border: 1px solid #493563;
            border-radius: 8px;
            padding: 8px 12px;
            font-weight: bold;
        """)

        top.addWidget(badge)

        layout.addLayout(top)

    def _build_entry_cards(self, layout, entry, label):
        # Scrollable content

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)

        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        content = QWidget()

        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)

        # Card helper

        def add_card(heading, fields):

            body.addWidget(
                label(
                    heading,
                    """
                    font-size: 15px;
                    font-weight: bold;
                    """
                )
            )

            card = QFrame()
            card.setObjectName("detailCard")

            box = QVBoxLayout(card)

            box.setContentsMargins(
                16, 12, 16, 12
            )

            box.setSpacing(6)

            for key, value in fields:

                box.addWidget(
                    label(
                        key,
                        """
                        color: #A1A1B5;
                        font-size: 12px;
                        """
                    )
                )

                box.addWidget(
                    label(
                        value,
                        """
                        color: #F4F4F5;
                        font-size: 13px;
                        """
                    )
                )

                box.addSpacing(5)

            body.addWidget(card)

        # Registry location

        location = entry.get("path") or "Unknown"

        if entry.get("registry_path"):

            hive = (
                "HKCU"
                if entry["scope"] == "Current user"
                else "HKLM"
            )

            location = (
                hive + "\\" + entry["registry_path"]
            )

        reason = get_startup_protection(entry)

        add_card(
            "Change protection",
            [
                (
                    "Policy",
                    "Protected"
                    if reason
                    else "Eligible for review"
                ),
                (
                    "Reason",
                    reason
                    or "Optional current-user startup application"
                ),
            ]
        )

        # Startup configuration

        add_card(
            "Startup configuration",
            [
                (
                    "Scope",
                    entry["scope"]
                ),
                (
                    "Source / Registry view",
                    entry["source"] + " / " +
                    (entry.get("architecture") or "N/A")
                ),
            ]
        )

        # File information

        add_card(
            "File information",
            [
                (
                    "Executable",
                    entry.get("executable")
                    or "Not resolved"
                ),
                (
                    "Startup command",
                    entry.get("command")
                    or "Not available"
                ),
            ]
        )

        # Technical information

        add_card(
            "Technical details",
            [
                (
                    "Original name",
                    entry["name"]
                ),
                (
                    "Location",
                    location
                ),
            ]
        )

        body.addStretch()

        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

    def _build_entry_notice(self, layout, label):
        # Security note

        layout.addWidget(
            label(
                "Publisher metadata is not "
                "a verified digital signature.",
                """
                color: #9898AC;
                font-size: 12px;
                """
            )
        )

    def _build_entry_actions(self, layout, dialog, entry):
        # Close button

        close_button = QPushButton("Close")

        close_button.clicked.connect(
            dialog.accept
        )

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        reason = get_startup_protection(entry)

        if not reason:

            enabled = entry["status"] == "Enabled"

            action_button = QPushButton(
                "Disable Startup"
                if enabled
                else "Enable Startup"
            )

            background = (
                "#991B1B"
                if enabled
                else "#166534"
            )

            hover = (
                "#B91C1C"
                if enabled
                else "#15803D"
            )

            action_button.setStyleSheet(f"""

                QPushButton {{
                    background-color: {background};
                    color: #FFFFFF;
                    border: none;
                    border-radius: 8px;
                    padding: 12px;
                    font-weight: bold;
                }}

                QPushButton:hover {{
                    background-color: {hover};
                }}

            """)

            action_button.clicked.connect(
                lambda: self.change_startup_status(
                    dialog,
                    entry
                )
            )

            buttons.addWidget(action_button, 1)

        buttons.addWidget(close_button, 1)

        layout.addLayout(buttons)

    def _apply_entry_styles(self, dialog):
        # Styling

        dialog.setStyleSheet("""

            QDialog {
                background: #171523;
            }

            QLabel {
                background: transparent;
                color: #F4F4F5;
            }

            QScrollArea {
                border: none;
                background: transparent;
            }

            QFrame#detailCard {
                background: #211D30;
                border: 1px solid #363348;
                border-radius: 10px;
            }

        """)

    def change_startup_status(self, dialog, entry):

        if (
            self.worker.isRunning()
            or get_startup_protection(entry)
        ):
            return

        enabled = entry["status"] == "Disabled"

        action = (
            "Enable"
            if enabled
            else "Disable"
        )

        answer = QMessageBox.question(

            dialog,

            "Confirm startup change",

            f"{action} {entry['display_name']} "
            "at sign-in?",

            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,

            QMessageBox.StandardButton.No

        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        expected = (
            "Enabled"
            if enabled
            else "Disabled"
        )

        try:

            set_startup_status(
                entry,
                enabled
            )

            # Confirm the actual registry status

            actual_status = get_startup_status(entry)

            if actual_status != expected:

                QMessageBox.warning(
                    dialog,
                    "Startup Manager",
                    "Change could not be verified. "
                    "Refresh and check Windows Settings."
                )

            else:

                # Save verified change

                try:

                    save_startup_history(
                        entry,
                        expected
                    )

                except (
                    OSError,
                    sqlite3.Error,
                    ValueError
                ) as error:

                    QMessageBox.warning(
                        dialog,
                        "Startup Manager",
                        "Startup changed, but history "
                        f"could not be saved: {error}"
                    )

        except (OSError, ValueError) as error:

            QMessageBox.warning(
                dialog,
                "Startup Manager",
                str(error)
            )

        finally:

            dialog.accept()
            self.start_scan()

    def open_startup_history(self):

        try:

            dialog = StartupHistory(self)
            dialog.finished.connect(dialog.deleteLater)

            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.start_scan()

        except (OSError, sqlite3.Error) as error:

            QMessageBox.warning(
                self,
                "Startup History",
                str(error)
            )
