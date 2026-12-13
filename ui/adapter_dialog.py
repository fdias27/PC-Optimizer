from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from core.error_log import log_error
from core.network_monitor import adapter_details


class Signals(QObject):
    done = Signal(object, str)


class Task(QRunnable):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.signals = Signals()

    def run(self):
        try:
            data, warning = adapter_details(self.name)
            self.signals.done.emit(data, warning)
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))


class AdapterDialog(QDialog):
    def __init__(self, name, parent):
        super().__init__(parent)
        self.setWindowTitle("Adapter Details")
        self.resize(740, 610)
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        title = QLabel(name, objectName="heading")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        self.note = QLabel("Reading adapter configuration...")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea{border:0;background:transparent;}")
        layout.addWidget(self.scroll, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        task = Task(name)
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        self.note.setText(error if error else "Read-only adapter configuration")
        if data is None:
            return
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 8, 8)
        for label, value in data.items():
            if label == "Adapter":
                continue
            box.addWidget(QLabel(label))
            text = QLabel(value)
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            text.setWordWrap(True)
            text.setStyleSheet("background:#211D33;color:white;border-radius:8px;padding:10px;")
            box.addWidget(text)
        box.addStretch()
        self.scroll.setWidget(body)
