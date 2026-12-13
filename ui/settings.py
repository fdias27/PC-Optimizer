from pathlib import Path
import ctypes
import os
import sys

from PySide6.QtCore import qVersion
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error, log_directory
from core.preferences import (
    monitoring_profile,
    cpu_monitoring,
    PAGES,
    PROFILES,
    remember_window,
    save_monitoring_profile,
    save_preferences,
    startup_page,
)


class Settings(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.setSpacing(14)
        layout.addWidget(QLabel("APPLICATION PREFERENCES", objectName="tag"))
        layout.addWidget(QLabel("Settings", objectName="heading"))
        layout.addWidget(QLabel("Customize PC Optimizer and review application information."))
        card = QFrame(objectName="card")
        box = QVBoxLayout(card)
        box.setContentsMargins(20, 16, 20, 16)
        box.addWidget(QLabel("General", objectName="name"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Startup page"))
        row.addStretch()
        self.selector = QComboBox()
        self.selector.addItems(PAGES)
        self.selector.setCurrentText(startup_page())
        row.addWidget(self.selector)
        box.addLayout(row)
        box.addWidget(QLabel("Page displayed when PC Optimizer starts. Does not change Windows startup."))
        self.remember = QCheckBox("Remember window size and position")
        self.remember.setChecked(remember_window())
        box.addWidget(self.remember)
        self.cpu_check = QCheckBox("Show CPU temperature and power")
        self.cpu_check.setChecked(cpu_monitoring())
        self.cpu_check.setToolTip("Requires CPU monitoring from PC Optimizer Setup.")
        box.addWidget(self.cpu_check)
        row = QHBoxLayout()
        row.addWidget(QLabel("Monitoring refresh"))
        row.addStretch()
        self.profile = QComboBox()
        self.profile.addItems(PROFILES)
        self.profile.setCurrentText(monitoring_profile())
        row.addWidget(self.profile)
        box.addLayout(row)
        hint = QLabel("Standard: 1s / 3s / 1s | Balanced: 2s / 5s / 2s | Low resource: 5s / 10s / 5s (Overview / Processes / Network).")
        hint.setWordWrap(True)
        box.addWidget(hint)
        buttons = QHBoxLayout()
        buttons.addStretch()
        reset = QPushButton("Reset Default")
        reset.clicked.connect(self.reset)
        buttons.addWidget(reset)
        save = QPushButton("Save")
        save.clicked.connect(self.save)
        buttons.addWidget(save)
        box.addLayout(buttons)
        self.status = QLabel("")
        box.addWidget(self.status)
        layout.addWidget(card)
        about = QFrame(objectName="card")
        details = QVBoxLayout(about)
        details.setContentsMargins(20, 16, 20, 16)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("About", objectName="name"))
        heading.addStretch()
        logs = QPushButton("Open Logs")
        logs.setToolTip("Open the folder containing local error logs")
        logs.clicked.connect(self.open_logs)
        heading.addWidget(logs)
        details.addLayout(heading)
        version = (Path(__file__).resolve().parents[1] / "version.txt").read_text().strip()
        details.addWidget(QLabel(f"PC Optimizer | Version {version}"))
        details.addWidget(QLabel(f"Python {sys.version.split()[0]}  |  Qt {qVersion()}"))
        details.addWidget(QLabel("Administrator: " + ("Yes" if ctypes.windll.shell32.IsUserAnAdmin() else "No")))
        layout.addWidget(about)
        layout.addStretch()
        self.setStyleSheet("""
        QLabel {color:#B5B1C9;font-size:13px;}
        QLabel#tag {color:#A78BFA;font:bold 11px 'Segoe UI';}
        QLabel#heading {color:white;font:bold 28px 'Segoe UI';}
        QLabel#name {color:white;font:bold 16px 'Segoe UI';}
        QFrame#card {background:#171522;border:1px solid #393348;border-radius:12px;}
        QPushButton {background:#7C3AED;color:white;border:0;border-radius:8px;padding:10px 18px;font-weight:bold;}
        QPushButton:hover {background:#8B5CF6;}
        QCheckBox {color:#B5B1C9;spacing:8px;}
        QComboBox {background:#211D33;color:white;border:1px solid #51436B;border-radius:8px;padding:9px;min-width:160px;}
        QComboBox QAbstractItemView {background:#211D33;color:white;selection-background-color:#533B86;}
        """)

    def open_logs(self):
        try:
            folder = log_directory()
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))
        except (OSError, RuntimeError):
            log_error()
            self.status.setText("Unable to open the logs folder.")

    def reset(self):
        self.selector.setCurrentText("Overview")
        self.remember.setChecked(True)
        self.cpu_check.setChecked(True)
        self.profile.setCurrentText("Standard")
        self.save()

    def save(self):
        try:
            save_preferences(self.selector.currentText(), self.remember.isChecked())
            save_monitoring_profile(self.profile.currentText(), self.cpu_check.isChecked())
            self.status.setText("Saved. Applies on next launch.")
        except (OSError, ValueError) as error:
            log_error()
            self.status.setText(str(error))
