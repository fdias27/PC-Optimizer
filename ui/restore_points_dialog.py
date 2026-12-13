import os
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.error_log import log_error
from core.restore_points import create_restore_point, read_restore_points


class Signals(QObject):
    done = Signal(object, str)


class Task(QRunnable):
    def __init__(self, description=None):
        super().__init__()
        self.signals = Signals()
        self.description = description

    def run(self):
        try:
            self.signals.done.emit(create_restore_point(self.description) if self.description is not None else read_restore_points(), "")
        except Exception as error:
            log_error()
            self.signals.done.emit([], str(error))


class RestorePointsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("System Restore Points")
        self.resize(850, 520)
        self.setStyleSheet(parent.styleSheet() + """
            QDialog {background:#151322;}
            QTableWidget {background:#171522;color:white;border:1px solid #393348;border-radius:8px;gridline-color:#292537;}
            QHeaderView::section {background:#211D33;color:#D8B4FE;padding:12px;border:0;font-weight:bold;}
            QScrollBar:vertical {background:transparent;width:10px;}
            QScrollBar::handle:vertical {background:#45405C;min-height:30px;border-radius:5px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
            QPushButton:disabled {background:#302748;color:#9891AA;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(QLabel("System Restore Points", objectName="heading"))
        note = QLabel("View or create Windows restore points. These are not personal file backups.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.status = QLabel("Loading...")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "Date", "Description", "Type"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 190)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.table)
        bar = QHBoxLayout()
        bar.addStretch()
        self.refresh = QPushButton("Refresh")
        self.refresh.clicked.connect(self.load)
        bar.addWidget(self.refresh)
        self.create = QPushButton("Create Restore Point")
        self.create.clicked.connect(self.create_point)
        bar.addWidget(self.create)
        self.recovery = QPushButton("Open System Restore")
        self.recovery.clicked.connect(self.open_recovery)
        bar.addWidget(self.recovery)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        bar.addWidget(close)
        layout.addLayout(bar)
        self.load()

    def load(self):
        self.refresh.setEnabled(False)
        self.recovery.setEnabled(False)
        self.create.setEnabled(False)
        self.table.setRowCount(0)
        self.status.setText("Loading restore points...")
        task = Task()
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    def display(self, rows, error):
        self.refresh.setEnabled(True)
        self.recovery.setEnabled(True)
        self.create.setEnabled(not bool(error))
        if error:
            denied = any(token in error.casefold() for token in ("access denied", "access is denied", "acesso negado", "0x80070005", "unauthorizedaccess"))
            if denied:
                self.status.setText("Windows denied access. Reopen PC Optimizer as administrator and try again.")
            else:
                self.status.setText("Operation not verified. " + error)
            return
        self.table.setRowCount(len(rows))
        types = {0: "Application install", 1: "Application uninstall", 10: "Driver install", 12: "Modify settings", 13: "Cancelled operation"}
        for i, r in enumerate(rows):
            for j, v in enumerate((r["Sequence"], r["Date"], r["Description"], types.get(r["Type"], str(r["Type"])))):
                item = QTableWidgetItem(str(v))
                item.setToolTip(str(v))
                self.table.setItem(i, j, item)
        self.status.setText(f"{len(rows)} restore point(s) found." if rows else "No restore points returned by Windows.")

    def reject(self):
        if self.refresh.isEnabled():
            super().reject()

    def create_point(self):
        description, ok = QInputDialog.getText(self, 'Create Restore Point', 'Description (1-60 characters):')
        if not ok or not description.strip():
            return
        if QMessageBox.question(self, 'Create Restore Point', 'Create a Windows system restore point? This may take several minutes.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        self.refresh.setEnabled(False)
        self.recovery.setEnabled(False)
        self.create.setEnabled(False)
        self.status.setText('Creating restore point... Please wait.')
        task = Task(description)
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    def open_recovery(self):
        if not self.refresh.isEnabled():
            return
        answer = QMessageBox.question(self, 'System Restore', 'Open the Windows recovery wizard? No restore starts automatically. Save your work before confirming any restore inside Windows.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            path = Path(os.environ['SystemRoot']) / 'System32' / 'rstrui.exe'
            subprocess.Popen([str(path)], shell=False)
        except (OSError, KeyError) as error:
            QMessageBox.warning(self, 'System Restore', str(error))
