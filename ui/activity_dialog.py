from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.restore_activity import read_activity


class Signals(QObject):
    done = Signal(object)


class Task(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = Signals()

    def run(self):
        self.signals.done.emit(read_activity())


class ActivityDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.resize(850, 580)
        self.setWindowTitle("Activity History")
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;} QTableWidget {background:#171522;color:white;gridline-color:#393348;} QHeaderView::section {background:#211D33;color:#C4B5FD;padding:10px;} QComboBox {background:#211D33;color:white;padding:8px;}")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Activity History", objectName="heading"))
        layout.addWidget(QLabel("Recorded changes only. No system settings are changed here."))
        self.filter = QComboBox()
        self.filter.addItems(["All", "Power", "Startup", "Services", "Cleaner"])
        self.filter.currentTextChanged.connect(self.render)
        layout.addWidget(self.filter)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Date", "Category", "Action", "Details"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.table)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        bar = QHBoxLayout()
        self.refresh = QPushButton("Refresh")
        self.refresh.clicked.connect(self.load)
        bar.addWidget(self.refresh)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        bar.addWidget(close)
        layout.addLayout(bar)
        self.rows = []
        self.warnings = []
        self.load()

    def load(self):
        self.refresh.setEnabled(False)
        self.status.setText("Loading...")
        task = Task()
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    def display(self, data):
        self.rows, self.warnings = data
        self.refresh.setEnabled(True)
        self.render()

    def render(self, *_):
        rows = [r for r in self.rows if self.filter.currentText() in ("All", r[1])]
        self.table.setRowCount(len(rows))
        for i, (dt, *values) in enumerate(rows):
            for j, value in enumerate([dt.strftime("%d %b %Y %H:%M"), *values]):
                self.table.setItem(i, j, QTableWidgetItem(str(value)))
        self.status.setText(f"{len(rows)} of {len(self.rows)} records"+("\n" + "; ".join(self.warnings) if self.warnings else ""))
