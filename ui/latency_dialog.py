from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.error_log import log_error
from core.latency_test import test_latency, validate_target


class Signals(QObject):
    done = Signal(object, str)


class Task(QRunnable):
    def __init__(self, target):
        super().__init__()
        self.target = target
        self.signals = Signals()

    def run(self):
        try:
            self.signals.done.emit(test_latency(self.target), "")
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))


class LatencyDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Latency Test")
        self.resize(760, 600)
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;} QLineEdit {background:#211D33;color:white;border:1px solid #51436B;border-radius:8px;padding:10px;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Latency Test", objectName="heading"))
        note = QLabel("10 IPv4 echo requests using the Windows routing table. Jitter is the average difference between consecutive successful replies.")
        note.setWordWrap(True)
        layout.addWidget(note)
        bar = QHBoxLayout()
        self.preset = QComboBox()
        for label, target in (("Cloudflare", "1.1.1.1"), ("Google", "8.8.8.8"), ("Localhost", "127.0.0.1"), ("Custom IPv4", "")):
            self.preset.addItem(label, target)
        bar.addWidget(self.preset)
        self.target = QLineEdit("1.1.1.1")
        self.target.setReadOnly(True)
        self.preset.currentIndexChanged.connect(self.change_target)
        bar.addWidget(self.target, 1)
        self.run_button = QPushButton("Start Test")
        self.run_button.clicked.connect(self.run_test)
        bar.addWidget(self.run_button)
        layout.addLayout(bar)
        cards = QHBoxLayout()
        self.values = {}
        for name in ("Average Ping", "Jitter", "No Reply"):
            card = QFrame(objectName="card")
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 12, 16, 12)
            box.addWidget(QLabel(name))
            value = QLabel("N/A", objectName="value")
            self.values[name] = value
            box.addWidget(value)
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        self.status = QLabel("Choose a destination and start the test.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Request", "Latency", "Result"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.table, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)

    def change_target(self):
        target = self.preset.currentData()
        self.target.setReadOnly(bool(target))
        self.target.setText(target)

    def run_test(self):
        try:
            target = str(validate_target(self.target.text()))
        except ValueError as error:
            self.status.setText("Invalid IPv4 address: " + str(error))
            return
        self.run_button.setEnabled(False)
        self.preset.setEnabled(False)
        self.target.setEnabled(False)
        self.table.setRowCount(0)
        for label in self.values.values():
            label.setText("N/A")
        self.status.setText("Testing " + target + "...")
        task = Task(target)
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        self.run_button.setEnabled(True)
        self.preset.setEnabled(True)
        self.target.setEnabled(True)
        if data is None:
            self.status.setText("Test failed: " + error)
            return
        for label, key, unit in (("Average Ping", "average", " ms"), ("Jitter", "jitter", " ms"), ("No Reply", "loss", "%")):
            value = data[key]
            self.values[label].setText(f"{value:.1f}{unit}" if value is not None else "N/A")
        self.status.setText(f"Target: {data['target']} | ICMP replies may be blocked by the target or network.")
        self.table.setRowCount(len(data["samples"]))
        for i, s in enumerate(data["samples"]):
            for j, value in enumerate((str(i + 1), f"{s['ms']:.1f} ms" if s["ms"] is not None else "N/A", s["status"])):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)
