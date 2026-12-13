from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.error_log import log_error
from core.network_diagnostics import diagnose


class Signals(QObject):
    done = Signal(object)


class Task(QRunnable):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.signals = Signals()

    def run(self):
        try:
            rows = diagnose(self.name)
        except Exception as error:
            log_error()
            rows = [("Diagnostics", "Warning", str(error))]
        self.signals.done.emit(rows)


class DiagnosticsDialog(QDialog):
    def __init__(self, parent, name):
        super().__init__(parent)
        self.name = name
        self.setWindowTitle("Network Diagnostics")
        self.resize(820, 530)
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(QLabel("Network Diagnostics", objectName="heading"))
        note = QLabel(f"Adapter: {name}. HTTPS check contacts example.com using the system route. No settings are changed.")
        note.setTextFormat(Qt.TextFormat.PlainText)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Check", "Result", "Details"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setWordWrap(True)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.table)
        self.status = QLabel("Ready. Start to check configuration and connectivity.")
        layout.addWidget(self.status)
        bar = QHBoxLayout()
        bar.addStretch()
        self.start = QPushButton("Run Diagnostics")
        self.start.clicked.connect(self.run)
        bar.addWidget(self.start)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        bar.addWidget(self.close_button)
        layout.addLayout(bar)

    def run(self):
        self.start.setEnabled(False)
        self.close_button.setEnabled(False)
        self.status.setText("Checking network...")
        self.table.setRowCount(0)
        task = Task(self.name)
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    def reject(self):
        if self.start.isEnabled():
            super().reject()

    def display(self, rows):
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                if j == 1:
                    item.setForeground(QColor({"Pass": "#6EE7B7", "Warning": "#FBBF24", "Info": "#C4B5FD"}.get(value, "#FFFFFF")))
                self.table.setItem(i, j, item)
        self.table.resizeRowsToContents()
        self.status.setText("Complete. Review warnings; a failed check does not prove an internet outage.")
        self.start.setEnabled(True)
        self.close_button.setEnabled(True)
