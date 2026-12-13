from datetime import datetime
from time import monotonic

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.performance_analysis import RESOURCE_LIMITS, sample_resources, STORAGE_LIMITS


class AnalysisSignals(QObject):
    done = Signal(object, str)


class AnalysisTask(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = AnalysisSignals()

    def run(self):
        try:
            started = monotonic()
            data = sample_resources()
            data["duration"] = monotonic() - started
            data["timestamp"] = datetime.now().strftime("%H:%M:%S")
            self.signals.done.emit(data, "")
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))


class AnalysisDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Performance Analysis")
        self.resize(760, 580)
        self.resize(820, 690)
        self.setMinimumSize(540, 420)
        self.destination = None
        self.setStyleSheet(parent.styleSheet() + """
            QDialog {background:#151322;}
            QFrame#card {background:#211D33;border:1px solid #393348;border-radius:10px;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(QLabel("Performance Analysis", objectName="heading"))
        layout.addWidget(QLabel("Snapshot of resource usage. No system changes are made."))
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.summary)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll, 1)
        actions = QHBoxLayout()
        layout.addSpacing(10)
        actions.addStretch()
        self.refresh = QPushButton("Analyze Again")
        self.refresh.clicked.connect(self.load)
        actions.addWidget(self.refresh)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.load()

    def load(self):
        self.refresh.setEnabled(False)
        self.summary.setText("Measuring CPU, memory and storage...")
        self.scroll.setWidget(QWidget())
        task = AnalysisTask()
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        self.refresh.setEnabled(True)
        if data is None:
            self.summary.setText("Analysis unavailable. " + error)
            return
        self.summary.setText(f"Last analysis: {data['timestamp']}   |   Duration: {data['duration']:.1f}s   |   {data['skipped']} drives unavailable")
        body = QWidget()
        cards = QVBoxLayout(body)
        cards.setContentsMargins(0, 0, 6, 12)
        cards.setSpacing(10)
        metrics = QHBoxLayout()
        metrics.addWidget(self.metric_card("CPU Usage", data["cpu"], *RESOURCE_LIMITS), 1)
        metrics.addWidget(self.metric_card("Memory Usage", data["memory"], *RESOURCE_LIMITS), 1)
        cards.addLayout(metrics)
        cards.addWidget(QLabel("Storage Analysis", objectName="name"))
        for drive, value in data["disks"]:
            cards.addWidget(self.metric_card(f"Drive {drive}", value, *STORAGE_LIMITS))
        if not data["disks"]:
            cards.addWidget(QLabel("No readable fixed drives detected."))
        cards.addWidget(QLabel("Recommendations", objectName="name"))
        findings = data["findings"]
        fallback = ("No thresholds exceeded", "No warning or high usage thresholds reached in measured resources.")
        if data["skipped"]:
            fallback = ("Partial analysis", "No warning thresholds reached in measured resources. Some drives could not be read.")
        for title, description in findings or [fallback]:
            card = QFrame(objectName="card")
            box = QVBoxLayout(card)
            box.setContentsMargins(18, 14, 18, 14)
            label = QLabel(title)
            label.setTextFormat(Qt.TextFormat.PlainText)
            high = title.startswith(("High ", "Low free space"))
            color = "#F87171" if high else "#FBBF24" if findings or data["skipped"] else "#6EE7B7"
            label.setStyleSheet("font-weight:bold;color:" + color + ";")
            box.addWidget(label)
            detail = QLabel(description)
            detail.setWordWrap(True)
            box.addWidget(detail)
            if findings:
                destination = "cleaner" if title.startswith(("Low free space", "Storage warning")) else "processes"
                button = QPushButton("Open Cleaner" if destination == "cleaner" else "Open Processes")
                button.clicked.connect(lambda checked=False, target=destination: self.navigate(target))
                box.addWidget(button, 0, Qt.AlignmentFlag.AlignRight)
            cards.addWidget(card)
        cards.addStretch()
        self.scroll.setWidget(body)

    def metric_card(self, title, value, warning, high):
        card = QFrame(objectName="card")
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 12, 16, 12)
        label = QLabel(title)
        label.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(label)
        status, color = ("High", "#F87171") if value >= high else (("Warning", "#FBBF24") if value >= warning else ("Normal", "#6EE7B7"))
        row = QHBoxLayout()
        number = QLabel(f"{value:.1f}%")
        number.setStyleSheet("font-size:24px;font-weight:bold;color:white;")
        row.addWidget(number)
        row.addStretch()
        state = QLabel(status)
        state.setStyleSheet(f"color:{color};font-weight:bold;")
        row.addWidget(state)
        box.addLayout(row)
        progress = QProgressBar()
        progress.setRange(0, 1000)
        progress.setValue(round(value * 10))
        progress.setTextVisible(False)
        progress.setFixedHeight(7)
        progress.setStyleSheet(f"QProgressBar {{background:#343044;border:0;border-radius:3px;}} QProgressBar::chunk {{background:{color};border-radius:3px;}}")
        box.addWidget(progress)
        return card

    def navigate(self, target):
        self.destination = target
        self.accept()
