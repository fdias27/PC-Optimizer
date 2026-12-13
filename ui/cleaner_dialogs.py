from PySide6.QtCore import QFileInfo
from PySide6.QtWidgets import (
    QDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from core.browser_cleaner import find_browser_executable
from core.cleaner import format_size


def create_cleanup_confirmation(parent, plan):

    eligible = len(plan["eligible"])
    skipped = len(plan["skipped"])

    dialog = QDialog(parent)
    dialog.finished.connect(dialog.deleteLater)
    dialog.setWindowTitle("Confirm Cleanup")
    dialog.setMinimumWidth(450)

    dialog.setStyleSheet("""
        QDialog {
            background-color: #171523;
        }

        QLabel {
            color: #F4F4F5;
            font-size: 14px;
        }

        QFrame#summaryCard {
            background-color: #211D30;
            border: 1px solid #363348;
            border-radius: 12px;
        }
    """)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(25, 25, 25, 25)
    layout.setSpacing(15)

    title = QLabel("Confirm Cleanup")
    title.setStyleSheet("""
        font-size: 24px;
        font-weight: bold;
    """)

    subtitle = QLabel(
        "Your selected files have been validated."
    )
    subtitle.setStyleSheet("color: #9898AC;")

    layout.addWidget(title)
    layout.addWidget(subtitle)

    summary = QFrame()
    summary.setObjectName("summaryCard")

    summary_layout = QVBoxLayout(summary)
    summary_layout.setContentsMargins(20, 20, 20, 20)
    summary_layout.setSpacing(12)

    size_title = QLabel("Potential savings")
    size_title.setStyleSheet("color: #9898AC;")

    size = QLabel(format_size(plan["total_size"]))
    size.setStyleSheet("""
        color: #C4B5FD;
        font-size: 32px;
        font-weight: bold;
    """)

    eligible_label = QLabel(
        f"Eligible files: {eligible:,}"
    )
    eligible_label.setStyleSheet("color: #86EFAC;")

    skipped_label = QLabel(
        f"Excluded files: {skipped:,}"
    )
    skipped_label.setStyleSheet("color: #FBBF24;")

    summary_layout.addWidget(size_title)
    summary_layout.addWidget(size)
    summary_layout.addWidget(eligible_label)
    summary_layout.addWidget(skipped_label)

    layout.addWidget(summary)
    if eligible:
        from PySide6.QtWidgets import QPlainTextEdit
        toggle = QPushButton(f"Preview files ({min(eligible, 100)} of {eligible:,})")
        toggle.setCheckable(True)
        toggle.setAutoDefault(False)
        layout.addWidget(toggle)
        preview = None

        def show_preview(visible):
            nonlocal preview
            if visible and preview is None:
                preview = QPlainTextEdit(dialog)
                preview.setReadOnly(True)
                preview.setMaximumHeight(120)
                preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
                preview.setStyleSheet("background:#211D30;color:#DDD6FE;border:1px solid #49425E;")
                preview.setPlainText("\n".join(
                    f"{format_size(item['size'])}   {item['path']}" for item in plan["eligible"][:100]
                ))
                layout.insertWidget(layout.indexOf(toggle) + 1, preview)
            if preview is not None:
                preview.setVisible(visible)

        toggle.toggled.connect(show_preview)


    warning = QLabel(
        "Eligible files will be permanently deleted. "
        "Files that do not meet safety requirements "
        "will be skipped."
    )

    warning.setWordWrap(True)

    warning.setStyleSheet("""
        color: #9898AC;
        font-size: 13px;
    """)

    layout.addWidget(warning)

    buttons = QHBoxLayout()
    buttons.addStretch()

    cancel = QPushButton("Cancel")

    cancel.setStyleSheet("""
        QPushButton {
            background-color: #252039;
            color: #C4B5FD;
            border: 1px solid #493563;
            border-radius: 8px;
        }

        QPushButton:hover {
            background-color: #35294B;
        }
    """)

    confirm = QPushButton("Confirm Cleanup")
    confirm.setEnabled(eligible > 0)

    cancel.clicked.connect(dialog.reject)
    confirm.clicked.connect(dialog.accept)

    buttons.addWidget(cancel)
    buttons.addWidget(confirm)

    layout.addLayout(buttons)

    cancel.setDefault(True)
    confirm.setAutoDefault(False)
    return dialog


def create_browser_details(parent, data, open_browser_cleanup):

    dialog = QDialog(parent)
    dialog.finished.connect(dialog.deleteLater)

    dialog.setWindowTitle("Browser Cache")

    dialog.resize(650, 450)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(25, 25, 25, 25)
    layout.setSpacing(14)

    title = QLabel("Browser Cache")

    title.setStyleSheet("""
        font-size: 26px;
        font-weight: bold;
        color: #F4F4F5;
    """)

    layout.addWidget(title)

    summary = QLabel(
        f"{format_size(data['size'])}"
        f"  |  {data['files']:,} file{'s' if data['files'] != 1 else ''}"
    )

    summary.setStyleSheet("""
        color: #A78BFA;
        font-size: 16px;
    """)

    layout.addWidget(summary)

    for browser, info in data.get(
        "browsers", {}
    ).items():

        card = QFrame()
        card.setObjectName("browserCard")

        card.setStyleSheet("""
            QFrame#browserCard {
                background-color: #211D33;
                border: 1px solid #363348;
                border-radius: 10px;
            }
        """)

        card_layout = QHBoxLayout(card)

        card_layout.setContentsMargins(
            18, 15, 18, 15
        )

        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)

        icon_provider = QFileIconProvider()

        try:

            executable = find_browser_executable(
                browser
            )

            icon = icon_provider.icon(
                QFileInfo(str(executable))
            )

        except (OSError, ValueError):

            icon = icon_provider.icon(
                QFileIconProvider.IconType.File
            )

        icon_label.setPixmap(
            icon.pixmap(32, 32)
        )

        card_layout.addWidget(icon_label)

        browser_info = QVBoxLayout()

        browser_name = QLabel(browser)

        browser_name.setStyleSheet("""
            color: #F4F4F5;
            font-size: 15px;
            font-weight: bold;
        """)

        description = QLabel(
            f"{info['profiles']} profile(s)"
            f"  |  {info['files']:,} files"
        )

        description.setStyleSheet("""
            color: #9898AC;
            font-size: 13px;
        """)

        size = QLabel(
            format_size(info["size"])
        )

        size.setStyleSheet("""
            color: #C4B5FD;
            font-size: 18px;
            font-weight: bold;
        """)

        browser_info.addWidget(browser_name)
        browser_info.addWidget(description)

        card_layout.addLayout(browser_info, 1)
        card_layout.addWidget(size)

        clean_button = QPushButton("Clear Cache")

        clean_button.setStyleSheet("""
            QPushButton {
                background-color: #252039;
                color: #C4B5FD;
                border: 1px solid #493563;
                border-radius: 8px;
                padding: 10px 14px;
                font-size: 12px;
            }

            QPushButton:hover {
                background-color: #35294B;
                border-color: #A78BFA;
            }
        """)

        clean_button.clicked.connect(
            lambda checked=False, b=browser:
            open_browser_cleanup(b)
        )

        card_layout.addWidget(clean_button)

        layout.addWidget(card)

    layout.addStretch()

    close_button = QPushButton("Close")
    close_button.clicked.connect(dialog.accept)

    layout.addWidget(close_button)

    dialog.setStyleSheet("""
        QDialog {
            background-color: #171523;
        }
    """)

    return dialog


def create_recycle_bin_details(parent, data, open_bin, empty_bin):

    dialog = QDialog(parent)
    dialog.finished.connect(dialog.deleteLater)
    dialog.setWindowTitle("Recycle Bin")
    dialog.resize(540, 380)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(12)

    title = QLabel("Recycle Bin")
    title.setObjectName("binTitle")

    layout.addWidget(title)

    summary = QLabel(
        f"{data['files']:,} items  |  "
        f"{format_size(data['size'])}"
        if data["available"]
        else "Total unavailable"
    )

    summary.setObjectName("binSummary")
    layout.addWidget(summary)

    _build_drive_list(layout, data)
    _build_recycle_actions(layout, data, dialog, open_bin, empty_bin)
    _apply_recycle_styles(dialog)
    return dialog

def _build_drive_list(layout, data):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)

    container = QWidget()

    rows = QVBoxLayout(container)
    rows.setContentsMargins(0, 0, 0, 0)
    rows.setSpacing(8)

    for drive, info in sorted(
        data.get("drives", {}).items()
    ):

        card = QFrame()
        card.setObjectName("driveCard")

        row = QHBoxLayout(card)
        row.setContentsMargins(16, 12, 16, 12)

        row.addWidget(QLabel(f"Drive {drive}"))
        row.addStretch()

        if info["available"]:

            row.addWidget(
                QLabel(f"{info['files']:,} items")
            )

            row.addSpacing(12)

            row.addWidget(
                QLabel(format_size(info["size"]))
            )

        else:

            row.addWidget(
                QLabel("Unavailable")
            )

        rows.addWidget(card)

    if not data.get("drives"):

        rows.addWidget(
            QLabel("No drives detected.")
        )

    rows.addStretch()

    scroll.setWidget(container)
    layout.addWidget(scroll, 1)

    note = QLabel(
        "Review or restore items in Windows "
        "before permanently deleting them."
    )

    note.setWordWrap(True)
    layout.addWidget(note)

def _build_recycle_actions(layout, data, dialog, open_bin, empty_bin):
    buttons = QHBoxLayout()

    open_button = QPushButton("Open Recycle Bin")
    close_button = QPushButton("Close")

    open_button.clicked.connect(
        open_bin
    )

    close_button.clicked.connect(dialog.accept)

    empty_button = QPushButton("Empty Recycle Bin")

    empty_button.setEnabled(
        data["available"] and data["files"] > 0
    )

    empty_button.setStyleSheet("""
        QPushButton {
            background-color: #991B1B;
            color: white;
            border: 1px solid #B91C1C;
            border-radius: 8px;
            padding: 12px;
            font-weight: bold;
        }

        QPushButton:hover {
            background-color: #B91C1C;
        }

        QPushButton:pressed {
            background-color: #7F1D1D;
        }

        QPushButton:disabled {
            background-color: #282538;
            color: #71717A;
            border: 1px solid #363348;
        }
    """)

    empty_button.clicked.connect(
        lambda: empty_bin(dialog)
    )

    buttons.addWidget(open_button)
    buttons.addWidget(empty_button)
    buttons.addWidget(close_button)

    layout.addLayout(buttons)

def _apply_recycle_styles(dialog):
    dialog.setStyleSheet("""
        QDialog {
            background: #171523;
        }

        QLabel {
            color: #F4F4F5;
            border: none;
            background: transparent;
        }

        QLabel#binTitle {
            font-size: 26px;
            font-weight: bold;
        }

        QLabel#binSummary {
            color: #C4B5FD;
            font-size: 16px;
        }

        QScrollArea,
        QScrollArea > QWidget > QWidget {
            background: transparent;
            border: none;
        }

        QFrame#driveCard {
            background: #211D30;
            border: 1px solid #363348;
            border-radius: 10px;
        }

        QPushButton {
            background: #7C3AED;
            color: white;
            border: none;
            border-radius: 8px;
            padding: 12px;
        }

        QPushButton:hover {
            background: #8B5CF6;
        }
    """)
