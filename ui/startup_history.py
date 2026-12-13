import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from core.startup_history import get_restore_entry, get_startup_history, save_startup_history
from core.startup_manager import get_startup_status, set_startup_status


class StartupHistory(QDialog):

    def __init__(self, parent=None):

        super().__init__(parent)

        self.setWindowTitle("Startup History")
        self.resize(800, 520)

        self.entries = get_startup_history()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        # Header

        title = QLabel("Startup History")
        title.setObjectName("historyTitle")

        layout.addWidget(title)

        subtitle = QLabel(
            "Review verified changes to startup applications."
        )

        subtitle.setObjectName("secondaryText")

        layout.addWidget(subtitle)

        self._build_summary(layout)
        self._build_history_table(layout)
        self._build_actions(layout)
        self._apply_styles()

    def _build_summary(self, layout):
        # Statistics

        summary = QHBoxLayout()
        summary.setSpacing(12)

        enabled = sum(
            e["new_status"] == "Enabled"
            for e in self.entries
        )

        disabled = sum(
            e["new_status"] == "Disabled"
            for e in self.entries
        )

        for name, count, color in (
            (
                "Total changes",
                len(self.entries),
                "#C4B5FD"
            ),
            (
                "Enabled",
                enabled,
                "#86EFAC"
            ),
            (
                "Disabled",
                disabled,
                "#FBBF24"
            )
        ):

            card = QFrame()
            card.setObjectName("historyCard")

            box = QVBoxLayout(card)

            box.setContentsMargins(
                16, 12, 16, 12
            )

            box.addWidget(QLabel(name))

            value = QLabel(str(count))

            value.setStyleSheet(f"""
                color: {color};
                font-size: 28px;
                font-weight: bold;
            """)

            box.addWidget(value)

            summary.addWidget(card, 1)

        layout.addLayout(summary)

    def _build_history_table(self, layout):
        # History table

        self.table = QTreeWidget()

        self.table.setHeaderLabels([
            "Application",
            "Date and time",
            "Previous",
            "New status"
        ])

        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)

        header = self.table.header()

        header.setStretchLastSection(False)

        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch
        )

        for column in (1, 2, 3):

            header.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents
            )

        # Load history

        for entry in self.entries:

            try:

                date = datetime.fromisoformat(
                    entry["created_at"]
                ).astimezone().strftime(
                    "%d %b %Y - %H:%M:%S"
                )

            except ValueError:

                date = entry["created_at"]

            item = QTreeWidgetItem([
                entry["display_name"],
                date,
                entry["previous_status"],
                entry["new_status"]
            ])

            item.setData(
                0,
                Qt.ItemDataRole.UserRole,
                entry
            )

            for column in (2, 3):

                color = (
                    "#86EFAC"
                    if item.text(column) == "Enabled"
                    else "#C4B5FD"
                )

                item.setForeground(
                    column,
                    QColor(color)
                )

            self.table.addTopLevelItem(item)

        layout.addWidget(self.table, 1)

        # Empty history

        if not self.entries:

            empty = QLabel(
                "No startup changes recorded yet."
            )

            empty.setObjectName("secondaryText")

            layout.addWidget(empty)

    def _build_actions(self, layout):
        # Close button

        close_button = QPushButton("Close")

        close_button.clicked.connect(
            self.accept
        )

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        self.restore_button = QPushButton(
            "Restore Previous State"
        )

        self.restore_button.setEnabled(False)

        self.restore_button.clicked.connect(
            self.restore_selected
        )

        self.table.currentItemChanged.connect(
            self.update_restore_button
        )

        buttons.addWidget(self.restore_button, 2)
        buttons.addWidget(close_button, 1)

        layout.addLayout(buttons)

        self.update_restore_button()

    def _apply_styles(self):
        # Styling

        self.setStyleSheet("""

            QDialog {
                background: #171523;
            }

            QLabel {
                color: #F4F4F5;
            }

            QLabel#historyTitle {
                font-size: 26px;
                font-weight: bold;
            }

            QLabel#secondaryText {
                color: #9898AC;
            }

            QFrame#historyCard {
                background: #211D30;
                border: 1px solid #363348;
                border-radius: 10px;
            }

            QTreeWidget {
                background: #171523;
                color: #F4F4F5;
                border: 1px solid #363348;
                border-radius: 9px;
                outline: none;
            }

            QTreeWidget::item {
                height: 44px;
                padding-left: 8px;
                border-bottom: 1px solid #282538;
            }

            QTreeWidget::item:selected {
                background: #30234D;
            }

            QHeaderView::section {
                background: #211D30;
                color: #C4B5FD;
                padding: 12px;
                border: none;
                font-weight: bold;
            }

            QPushButton {
                background: #7C3AED;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 12px;
                font-weight: bold;
            }

            QPushButton:hover {
                background: #8B5CF6;
            }

            QPushButton:disabled {
                background-color: #282538;
                color: #71717A;
                border: 1px solid #363348;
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

            QScrollBar::handle:vertical:hover {
                background: #8B5CF6;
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

    def update_restore_button(self, *_):

        item = self.table.currentItem()

        record = (
            item.data(
                0,
                Qt.ItemDataRole.UserRole
            )
            if item
            else None
        )

        latest = next(
            (
                row
                for row in self.entries
                if record
                and row["value_name"].casefold()
                == record["value_name"].casefold()
            ),
            None
        )

        self.restore_button.setEnabled(
            bool(record and latest == record)
        )

    def restore_selected(self):

        item = self.table.currentItem()

        if item is None:
            return

        record = item.data(
            0,
            Qt.ItemDataRole.UserRole
        )

        if not record:
            return

        target = record["previous_status"]

        answer = QMessageBox.question(

            self,

            "Restore Startup State",

            f"Restore {record['display_name']} "
            f"to {target}?\n\n"

            "This will change its startup configuration.",

            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,

            QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:

            entry = get_restore_entry(record)

            set_startup_status(
                entry,
                target == "Enabled"
            )

            actual_status = get_startup_status(
                entry
            )

        except (
            OSError,
            ValueError,
            sqlite3.Error
        ) as error:

            QMessageBox.warning(
                self,
                "Restore Startup State",
                str(error)
            )

            return

        if actual_status != target:

            QMessageBox.warning(
                self,
                "Restore Startup State",
                "Restoration could not be verified. "
                "Refresh and check Windows Settings."
            )

            self.accept()
            return

        try:

            save_startup_history(
                entry,
                target
            )

        except (
            OSError,
            ValueError,
            sqlite3.Error
        ) as error:

            QMessageBox.warning(
                self,
                "Startup History",
                "State restored, but history "
                f"could not be saved: {error}"
            )

            self.accept()
            return

        QMessageBox.information(
            self,
            "Restore Complete",
            f"{entry['display_name']} "
            f"was restored to {target}."
        )

        self.accept()
