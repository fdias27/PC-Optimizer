from collections import deque
from pathlib import Path

from PySide6.QtCore import (
    QObject,
    QRunnable,
    QSignalBlocker,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.network_monitor import rates, read_network
from core.preferences import monitoring_interval
from ui.traffic_graph import TrafficGraph


class Signals(QObject):
    done = Signal(object, str)


class NetworkTask(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = Signals()

    def run(self):
        try:
            self.signals.done.emit(read_network(), "")
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))


class Network(QWidget):
    def __init__(self):
        super().__init__()
        self.busy = False
        self.previous = None
        self.current = None
        self.history = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 18, 26, 16)
        layout.setSpacing(9)
        layout.addWidget(QLabel("SYSTEM OPTIMIZATION", objectName="tag"))
        layout.addWidget(QLabel("Network", objectName="heading"))
        layout.addWidget(QLabel("Monitor network adapters and live traffic."))
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Network Adapter", objectName="name"))
        bar.addStretch()
        self.selector = QComboBox()
        self.selector.setMinimumWidth(220)
        self.selector.currentTextChanged.connect(self.render_selected)
        bar.addWidget(self.selector)
        self.details = QPushButton("Details")
        self.details.setEnabled(False)
        self.details.clicked.connect(self.open_details)
        bar.addWidget(self.details)
        latency = QPushButton("Latency Test")
        latency.clicked.connect(self.open_latency)

        speed = QPushButton("Speed Test")
        speed.clicked.connect(self.open_speed_test)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.request)
        bar.addWidget(refresh)
        layout.addLayout(bar)
        cards = QHBoxLayout()
        self.values = {}
        for name in ("Download", "Upload", "Link Speed"):
            card = QFrame(objectName="card")
            box = QVBoxLayout(card)
            box.setContentsMargins(18, 16, 18, 16)
            box.addWidget(QLabel(name))
            value = QLabel("N/A", objectName="value")
            box.addWidget(value)
            self.values[name] = value
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        self.status = QLabel("Waiting for network data...")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        graph_card = QFrame(objectName="card")
        graph_layout = QVBoxLayout(graph_card)
        graph_layout.setContentsMargins(16, 12, 16, 8)
        graph_header = QHBoxLayout()
        graph_header.addWidget(QLabel("Network Activity", objectName="name"))
        graph_header.addStretch()
        for title, color in (("Download", "#A78BFA"), ("Upload", "#60A5FA")):
            label = QLabel(title)
            label.setStyleSheet(f"color:{color};font-weight:bold;")
            graph_header.addWidget(label)
        graph_header.addWidget(QLabel("Mbps"))
        graph_layout.addLayout(graph_header)
        self.graph = TrafficGraph()
        self.graph.setMinimumHeight(145)
        graph_layout.addWidget(self.graph)
        layout.addWidget(graph_card)
        test_bar = QHBoxLayout()
        test_bar.addWidget(QLabel("Network Interfaces", objectName="name"))
        test_bar.addStretch()
        test_bar.addWidget(latency)
        test_bar.addWidget(speed)
        diagnostics = QPushButton("Diagnostics")
        diagnostics.clicked.connect(self.open_diagnostics)
        test_bar.addWidget(diagnostics)
        layout.addLayout(test_bar)
        self.table = QTableWidget(0, 3)
        self.table.setMinimumHeight(150)
        self.table.setHorizontalHeaderLabels(["Adapter", "Status", "IP Addresses"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 110)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.table, 1)
        note = QLabel("Traffic rates are measured for the selected adapter. Link speed is not an internet speed test.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.setStyleSheet("""
            QLabel {color:#B5B1C9;font-size:13px;}
            QLabel#tag {color:#A78BFA;font:bold 11px 'Segoe UI';}
            QLabel#heading {color:white;font:bold 28px 'Segoe UI';}
            QLabel#name {color:white;font:bold 16px 'Segoe UI';}
            QLabel#value {color:#F4F4F5;font:bold 25px 'Segoe UI';}
            QFrame#card {background:#171522;border:1px solid #393348;border-radius:12px;}
            QComboBox {background:#211D33;color:white;border:1px solid #51436B;border-radius:8px;padding:10px 30px 10px 12px;}
            QComboBox::drop-down {subcontrol-origin:padding;subcontrol-position:top right;width:28px;border:none;background:transparent;}
            QComboBox::down-arrow {image:url("__ARROW__");width:16px;height:16px;}
            QComboBox QAbstractItemView {background:#211D33;color:white;selection-background-color:#533B86;}
            QPushButton {background:#7C3AED;color:white;border:0;border-radius:8px;padding:11px 18px;font-weight:bold;}
            QPushButton:hover {background:#8B5CF6;}
            QTableWidget {background:#171522;color:white;border:1px solid #393348;border-radius:8px;gridline-color:#292537;}
            QHeaderView { background: transparent; }
            QHeaderView::section:first { border-top-left-radius: 7px; }
            QHeaderView::section {background:#211D33;color:#D8B4FE;padding:12px;border:0;font-weight:bold;}
            QScrollBar:vertical {background:transparent;width:10px;}
            QScrollBar::handle:vertical {background:#45405C;min-height:35px;border-radius:5px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
            QScrollBar::handle:vertical:hover {background:#8B5CF6;}
        """.replace("__ARROW__", (Path(__file__).resolve().parent.parent / "assets/icons/chevron-down.svg").as_posix()))
        self.timer = QTimer(self)
        self.timer.setInterval(monitoring_interval("network"))
        self.timer.timeout.connect(self.request)

    def showEvent(self, event):
        super().showEvent(event)
        self.previous = self.current = None
        self.history.clear()
        self.graph.set_data([], 0)
        self.timer.start()
        self.request()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def request(self):
        if self.busy or not self.isVisible() or getattr(self.window(), "closing", False):
            return
        self.busy = True
        task = NetworkTask()
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        self.busy = False
        if not self.isVisible():
            return
        self.previous, self.current = self.current, data
        if data is None:
            self.details.setEnabled(False)
            self.graph.set_data([], 0)
            self.history.clear()
            self.status.setText("Network data unavailable: " + error)
            self.table.setRowCount(0)
            for value in self.values.values():
                value.setText("N/A")
            return
        rows = data["adapters"]
        stamp = data["time"]
        for name in list(self.history):
            if name not in rows:
                del self.history[name]
        for name in rows:
            history = self.history.setdefault(name, deque(maxlen=120))
            down, up = rates(self.previous, data, name)
            history.append((stamp, down, up))
            while history and stamp - history[0][0] > 60:
                history.popleft()
        names = list(rows)
        old = self.selector.currentText()
        if names != [self.selector.itemText(i) for i in range(self.selector.count())]:
            with QSignalBlocker(self.selector):
                self.selector.clear()
                self.selector.addItems(names)
                if old in rows:
                    self.selector.setCurrentText(old)
                else:
                    preferred = next((name for name in names if rows[name]["up"] and name.lower() in ("ethernet", "wifi", "wi-fi")), None)
                    if preferred:
                        self.selector.setCurrentText(preferred)
        self.table.setRowCount(len(rows))
        from PySide6.QtGui import QColor
        for i, (name, row) in enumerate(rows.items()):
            status = "Up" if row["up"] else "Down" if row["up"] is False else "Unknown"
            for j, value in enumerate((name, status, ", ".join(row["ips"]) or "N/A")):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if j == 1 and row["up"]:
                    item.setForeground(QColor("#6EE7B7"))
                self.table.setItem(i, j, item)
        self.render_selected()

    def render_selected(self, *_):
        if not self.current:
            return
        name = self.selector.currentText()
        row = self.current["adapters"].get(name)
        self.details.setEnabled(row is not None)
        download, upload = rates(self.previous, self.current, name)
        self.graph.set_data(self.history.get(name, []), self.current["time"], self.timer.interval())
        for key, value in (("Download", download), ("Upload", upload), ("Link Speed", row["speed"] if row else None)):
            self.values[key].setText(f"{value:.2f} Mbps" if value is not None else "N/A")
        self.status.setText(f"{len(self.current['adapters'])} adapters detected | {name}" if row else "No adapters detected")

    def open_details(self):
        name = self.selector.currentText()
        if not self.current or name not in self.current["adapters"]:
            return
        from ui.adapter_dialog import AdapterDialog
        dialog = AdapterDialog(name, self)
        dialog.exec()
        dialog.deleteLater()

    def open_latency(self):
        from ui.latency_dialog import LatencyDialog
        dialog = LatencyDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_speed_test(self):
        from ui.speed_dialog import SpeedDialog
        dialog = SpeedDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_diagnostics(self):
        from ui.diagnostics_dialog import DiagnosticsDialog
        name = self.selector.currentText()
        if not name:
            return
        dialog = DiagnosticsDialog(self, name)
        dialog.exec()
        dialog.deleteLater()
