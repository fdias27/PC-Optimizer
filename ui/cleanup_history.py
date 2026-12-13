import json
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.cleaner import format_size
from core.cleanup_history import get_cleanup_history, get_cleanup_statistics


class CleanupHistory(QDialog):

    def __init__(self, parent=None):

        super().__init__(parent)

        self.setWindowTitle("Cleanup History")
        self.resize(850, 550)
        self.setMinimumSize(650, 450)

        self.entries = get_cleanup_history()
        stats = get_cleanup_statistics()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(16)

        title = QLabel("Cleanup History")
        title.setObjectName("historyTitle")

        subtitle = QLabel(
            "Review your previous cleanup operations."
        )

        subtitle.setObjectName("secondaryText")

        layout.addWidget(title)
        layout.addWidget(subtitle)

        self._build_summary(layout, stats)
        self._build_history_table(layout)
        self._build_actions(layout)
        self._apply_styles()

    def _build_summary(self, layout, stats):
        # Statistics

        summary = QHBoxLayout()
        summary.setSpacing(12)

        summary.addWidget(
            self.create_card(
                "Total Cleanups",
                f"{stats['total_cleanups']:,}"
            )
        )

        summary.addWidget(
            self.create_card(
                "Estimated Savings",
                format_size(stats["total_released"])
            )
        )

        summary.addWidget(
            self.create_card(
                "Files Processed",
                f"{stats['total_processed']:,}"
            )
        )

        layout.addLayout(summary)

    def _build_history_table(self, layout):
        # History table

        self.table = QTableWidget()

        self.table.setColumnCount(4)

        self.table.setHorizontalHeaderLabels([
            "Date & Time",
            "Savings",
            "Processed",
            "Skipped"
        ])

        self.table.verticalHeader().hide()

        self.table.verticalHeader().setDefaultSectionSize(
            42
        )

        self.table.setShowGrid(False)

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        self.table.setRowCount(len(self.entries))

        for row, entry in enumerate(self.entries):

            date = datetime.fromisoformat(
                entry["created_at"]
            ).astimezone().strftime(
                "%d %b %Y - %H:%M"
            )

            values = [
                date,
                format_size(entry["released_size"]),
                f"{entry['processed']:,}",
                f"{entry['skipped']:,}"
            ]

            for column, value in enumerate(values):

                item = QTableWidgetItem(value)

                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                self.table.setItem(
                    row, column, item
                )

        layout.addWidget(self.table, 1)

        if not self.entries:

            empty = QLabel(
                "No cleanup history available yet."
            )

            empty.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            empty.setObjectName("secondaryText")

            layout.addWidget(empty)

    def _build_actions(self, layout):
        # Buttons

        buttons = QHBoxLayout()
        buttons.addStretch()

        self.details_button = QPushButton(
            "View Details"
        )

        self.details_button.setObjectName(
            "secondaryButton"
        )

        self.details_button.setEnabled(False)

        self.details_button.clicked.connect(
            self.show_details
        )

        self.table.itemSelectionChanged.connect(
            self.update_details_button
        )

        self.table.cellDoubleClicked.connect(
            lambda * _: self.show_details()
        )

        close_button = QPushButton("Close")

        close_button.clicked.connect(self.accept)

        buttons.addWidget(self.details_button)
        buttons.addWidget(close_button)

        layout.addLayout(buttons)

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #171523;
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
                font-size: 13px;
            }

            QFrame#historyCard {
                background-color: #211D30;
                border: 1px solid #363348;
                border-radius: 12px;
            }

            QTableWidget {
                background-color: #191724;
                color: #E4E4E7;
                border: 1px solid #363348;
                border-radius: 8px;
                font-size: 13px;
                outline: none;
            }

            QTableWidget::item {
                border-bottom: 1px solid #292738;
                padding: 6px;
            }

            QTableWidget::item:selected {
                background-color: #412E65;
                color: white;
            }

            QHeaderView::section {
                background-color: #211D33;
                color: #C4B5FD;
                border: none;
                padding: 12px;
                font-weight: bold;
            }

            QPushButton {
                background-color: #7C3AED;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 12px 18px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #8B5CF6;
            }

            QPushButton#secondaryButton {
                background-color: #252039;
                color: #C4B5FD;
                border: 1px solid #493563;
            }

            QPushButton:disabled,
            QPushButton#secondaryButton:disabled {
                background-color: #292638;
                color: #77778F;
                border: none;
            }

            QScrollBar:vertical {
                background: transparent;
                width: 10px;
            }

            QScrollBar::handle:vertical {
                background: #45405C;
                border-radius: 5px;
                min-height: 30px;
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

    def create_card(self, title, value):

        card = QFrame()
        card.setObjectName("historyCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)

        title_label = QLabel(title)

        title_label.setObjectName("secondaryText")

        value_label = QLabel(value)

        value_label.setStyleSheet("""
            color: #C4B5FD;
            font-size: 26px;
            font-weight: bold;
        """)

        layout.addWidget(title_label)
        layout.addWidget(value_label)

        return card

    def update_details_button(self):

        self.details_button.setEnabled(
            bool(self.table.selectedItems())
        )

    def show_details(self):

        row = self.table.currentRow()

        if row < 0 or row >= len(self.entries):
            return

        entry = self.entries[row]

        reasons = json.loads(
            entry["exclusion_reasons"]
        )

        details = "\n".join(
            f"{reason}: {count:,}"
            for reason, count in reasons.items()
        )

        QMessageBox.information(
            self,
            "Cleanup Details",
            f"Processed: {entry['processed']:,}\n"
            f"Skipped: {entry['skipped']:,}\n"
            f"Estimated savings: "
            f"{format_size(entry['released_size'])}\n\n"
            f"Exclusion reasons:\n"
            f"{details or 'No files were skipped.'}"
        )
