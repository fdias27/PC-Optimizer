from concurrent.futures import CancelledError
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from core.error_log import log_error
from core.internet_speed import MAX_MB, run_speed_test, SERVERS


class Signals(QObject):
    done = Signal(object, str)
    progress = Signal(str)


class Task(QRunnable):
    def __init__(self, chosen=None):
        super().__init__()
        self.signals = Signals()
        self.chosen = chosen
        self.cancel = Event()

    def run(self):
        try:
            self.signals.done.emit(run_speed_test(self.signals.progress.emit, self.chosen, self.cancel), "")
        except CancelledError:
            self.signals.done.emit(None, "")
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))


class SpeedDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.cancel_event = None
        self.setWindowTitle("Internet Speed Test")
        self.resize(650, 360)
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(QLabel("Internet Speed Test", objectName="heading"))
        description = QLabel("Quick HTTPS throughput estimate using the system's internet route, not the selected adapter.")
        description.setWordWrap(True)
        layout.addWidget(description)
        self.server = QLabel("Server: Automatic selection")
        layout.addWidget(self.server)
        self.selector = QComboBox()
        self.selector.addItem("Automatic (lowest latency)", None)
        for entry in SERVERS:
            self.selector.addItem(entry[0], entry[1])
        layout.addWidget(self.selector)
        row = QHBoxLayout()
        self.values = {}
        for label in ("Download", "Upload"):
            card = QFrame(objectName="card")
            box = QVBoxLayout(card)
            box.setContentsMargins(18, 16, 18, 16)
            box.addWidget(QLabel(label))
            value = QLabel("N/A", objectName="value")
            self.values[label.lower()] = value
            box.addWidget(value)
            row.addWidget(card, 1)
        layout.addLayout(row)
        self.status = QLabel(f"Three rounds per direction. Up to {MAX_MB:,} MB of test data plus network overhead.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        layout.addStretch()
        actions = QHBoxLayout()
        actions.addStretch()
        self.start = QPushButton("Start Test")
        self.start.clicked.connect(self.run_test)
        actions.addWidget(self.start)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)

    def run_test(self):
        if not self.start.isEnabled():
            return
        answer = QMessageBox.question(self, "Internet Speed Test",
            f"Probe public servers and transfer up to {MAX_MB:,} MB of test data plus network overhead? Contacted servers receive your IP address.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.start.setEnabled(False)
        self.selector.setEnabled(False)
        self.close_button.setText("Cancel Test")
        for value in self.values.values():
            value.setText("N/A")
        self.server.setText("Selecting server...")
        self.status.setText("Measuring download and upload...")
        chosen = next((entry for entry in SERVERS if entry[1] == self.selector.currentData()), None)
        task = Task(chosen)
        self.cancel_event = task.cancel
        task.signals.done.connect(self.display)
        task.signals.progress.connect(self.server.setText)
        QThreadPool.globalInstance().start(task)

    def reject(self):
        if self.cancel_event is None:
            super().reject()
            return
        self.cancel_event.set()
        self.close_button.setEnabled(False)
        self.status.setText("Cancelling... Waiting for active connections to close.")

    @Slot(object, str)
    def display(self, data, error):
        self.start.setEnabled(True)
        self.selector.setEnabled(True)
        self.close_button.setEnabled(True)
        self.close_button.setText("Close")
        cancelled = self.cancel_event is not None and self.cancel_event.is_set()
        self.cancel_event = None
        if cancelled:
            self.server.setText("Test cancelled")
            self.status.setText("No more data will be transferred.")
            return
        if data is None:
            self.server.setText("Test ended")
            self.status.setText("Test failed: " + error)
            return
        results, errors, server, selected = data
        self.selector.setCurrentIndex(self.selector.findData(selected[1]))
        self.server.setText(server)
        for name, value in results.items():
            self.values[name].setText(f"{value:.2f} Mbps" if value is not None else "N/A")
        self.status.setText("Test complete. Approximate multi-connection throughput." if not errors else "\n".join(errors))
