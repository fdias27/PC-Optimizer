from collections import Counter

from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.cleaner import format_size


class CleanupReport(QDialog):

    def __init__(self, report, parent=None):

        super().__init__(parent)

        self.report = report

        self.setWindowTitle("Cleanup Complete")
        self.resize(680, 480)
        self.setMinimumSize(550, 400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(16)

        title = QLabel("Cleanup Complete")
        title.setObjectName("reportTitle")

        subtitle = QLabel(
            "Cleanup operation finished."
        )

        subtitle.setObjectName("secondaryText")

        layout.addWidget(title)
        layout.addWidget(subtitle)

        self._build_summary(layout, report)
        self._build_skipped_reasons(layout, report)
        self._build_actions(layout, report)
        self._apply_styles()

    def _build_summary(self, layout, report):
        # Summary cards

        summary = QHBoxLayout()
        summary.setSpacing(12)

        summary.addWidget(
            self.create_card(
                "Estimated Savings",
                format_size(report["released_size"]),
                "#C4B5FD"
            )
        )

        summary.addWidget(
            self.create_card(
                "Processed",
                f"{len(report['deleted']):,}",
                "#86EFAC"
            )
        )

        summary.addWidget(
            self.create_card(
                "Skipped",
                f"{len(report['skipped']):,}",
                "#FBBF24"
            )
        )

        layout.addLayout(summary)

    def _build_skipped_reasons(self, layout, report):
        # Exclusion reasons

        section_title = QLabel("Exclusion Details")

        section_title.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
        """)

        layout.addWidget(section_title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
        """)

        container = QWidget()
        container.setStyleSheet("background: transparent;")

        reasons_layout = QVBoxLayout(container)

        reasons_layout.setContentsMargins(0, 0, 0, 0)
        reasons_layout.setSpacing(8)

        reasons = Counter(
            file.get("reason", "Unknown reason")
            for file in report["skipped"]
        )

        for reason, count in reasons.most_common():

            row = QFrame()
            row.setObjectName("reasonRow")

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(15, 12, 15, 12)

            reason_label = QLabel(reason)
            reason_label.setWordWrap(True)

            count_label = QLabel(f"{count:,}")

            count_label.setStyleSheet("""
                color: #FBBF24;
                font-weight: bold;
            """)

            row_layout.addWidget(reason_label, 1)
            row_layout.addWidget(count_label)

            reasons_layout.addWidget(row)

        if not reasons:

            reasons_layout.addWidget(
                QLabel("No files were skipped.")
            )

        reasons_layout.addStretch()

        scroll.setWidget(container)

        layout.addWidget(scroll, 1)

    def _build_actions(self, layout, report):
        # Action buttons

        buttons = QHBoxLayout()
        buttons.addStretch()

        skipped_button = QPushButton(
            "View Skipped Files"
        )

        skipped_button.setObjectName("secondaryButton")

        skipped_button.setEnabled(
            bool(report["skipped"])
        )

        skipped_button.clicked.connect(
            self.show_skipped_files
        )

        done_button = QPushButton("Done")

        done_button.clicked.connect(self.accept)

        buttons.addWidget(skipped_button)
        buttons.addWidget(done_button)

        layout.addLayout(buttons)

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #171523;
            }

            QLabel {
                color: #F4F4F5;
                font-size: 14px;
            }

            QLabel#reportTitle {
                font-size: 26px;
                font-weight: bold;
            }

            QLabel#secondaryText {
                color: #9898AC;
                font-size: 13px;
            }

            QFrame#reportCard,
            QFrame#reasonRow {
                background-color: #211D30;
                border: 1px solid #363348;
                border-radius: 10px;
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

            QPlainTextEdit {
                background-color: #191724;
                color: #D4D4E0;
                border: 1px solid #363348;
                border-radius: 8px;
                padding: 10px;
                font-size: 13px;
            }

            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                border: none;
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

    def create_card(self, title, value, color):

        card = QFrame()
        card.setObjectName("reportCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(15, 15, 15, 15)

        title_label = QLabel(title)

        title_label.setStyleSheet("""
            color: #9898AC;
            font-size: 12px;
        """)

        value_label = QLabel(value)

        value_label.setStyleSheet(f"""
            color: {color};
            font-size: 23px;
            font-weight: bold;
        """)

        layout.addWidget(title_label)
        layout.addWidget(value_label)

        return card

    def show_skipped_files(self):

        dialog = QDialog(self)
        dialog.finished.connect(dialog.deleteLater)

        dialog.setWindowTitle("Skipped Files")
        dialog.resize(900, 550)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel(
            f"{len(self.report['skipped']):,} skipped files"
        )

        title.setStyleSheet("""
            font-size: 22px;
            font-weight: bold;
        """)

        layout.addWidget(title)

        details = QPlainTextEdit()
        details.setReadOnly(True)

        lines = []

        for file in self.report["skipped"]:

            lines.append(
                f"File: {file['path']}\n"
                f"Reason: {file.get('reason', 'Unknown')}\n"
            )

        details.setPlainText("\n".join(lines))

        layout.addWidget(details, 1)

        close_button = QPushButton("Close")
        close_button.clicked.connect(dialog.accept)

        layout.addWidget(close_button)

        dialog.exec()
