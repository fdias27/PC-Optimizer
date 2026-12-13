from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.error_log import log_error
from core.gaming_session import session_history
from core.session_metrics import read_metrics
from ui.table_selection import style_table_selection


def duration(seconds):
    if seconds is None:
        return "--"
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m {seconds:02d}s"


class SessionHistoryDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Gaming Session History")
        self.resize(980, 580)
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(QLabel("Gaming Session History", objectName="heading"))
        self.summary = QLabel("Recorded session duration can include time when PC Optimizer was closed.")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.summary)
        stats = QHBoxLayout()
        self.values = {}
        for name in ("Sessions", "Games", "Recorded time"):
            card = QFrame(objectName="metric")
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 12, 16, 12)
            box.addWidget(QLabel(name))
            value = QLabel("--")
            value.setStyleSheet("font-size:23px;font-weight:bold;color:#C4B5FD;")
            box.addWidget(value)
            self.values[name] = value
            stats.addWidget(card, 1)
        layout.addLayout(stats)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Game", "Started", "Duration", "Power Plan", "Outcome"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        style_table_selection(self.table)
        self.table.itemDoubleClicked.connect(lambda * _: self.show_metrics())
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        actions.addStretch()
        self.details = QPushButton("Performance Stats")
        self.details.setEnabled(False)
        self.details.clicked.connect(self.show_metrics)
        self.table.itemSelectionChanged.connect(lambda: self.details.setEnabled(bool(self.table.selectedItems())))
        actions.addWidget(self.details)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.reload)
        actions.addWidget(refresh)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.reload()

    def reload(self):
        self.table.setRowCount(0)
        self.rows = []
        for value in self.values.values():
            value.setText("--")
        try:
            data = session_history()
        except Exception as error:
            log_error()
            self.summary.setText("History unavailable: " + str(error))
            return
        self.summary.setText(f"Last 100 sessions | {data['completed']} with recorded duration | Duration may include time outside the game.")
        for name, value in (("Sessions", data["count"]), ("Games", data["games"]), ("Recorded time", duration(data["seconds"]))):
            self.values[name].setText(str(value))
        self.table.setRowCount(len(data["rows"]))
        self.rows = data["rows"]
        for i, row in enumerate(data["rows"]):
            try:
                stamp = datetime.fromisoformat(row["started"]).astimezone().strftime("%d %b %Y %H:%M")
            except (ValueError, TypeError):
                stamp = "Unknown"
            outcome = row["outcome"]
            values = [row["name"], stamp, duration(row["seconds"]), row["plan_name"], outcome]
            for j, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                if j >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if j == 4:
                    item.setForeground(QColor("#6EE7B7" if outcome in ("Active", "Restored", "Unchanged") else "#FBBF24"))
                self.table.setItem(i, j, item)

    def show_metrics(self):
        if not self.table.selectedItems():
            return
        row = self.rows[self.table.currentRow()]
        dialog = QDialog(self)
        dialog.setWindowTitle("Session Performance")
        dialog.resize(580, 400)
        dialog.setStyleSheet(self.styleSheet())
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        title = QLabel(row["name"], objectName="heading")
        title.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(title)
        note = QLabel("System-wide usage during the session. GPU is the busiest measured adapter per sample.")
        note.setWordWrap(True)
        layout.addWidget(note)
        try:
            metrics = read_metrics(row["id"])
        except Exception as error:
            log_error()
            metrics = {}
            note.setText("Metrics unavailable: " + str(error))
        table = QTableWidget(3, 4)
        table.setHorizontalHeaderLabels(["Resource", "Average", "Peak", "Samples"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        style_table_selection(table)
        for i, metric in enumerate(("CPU", "RAM", "GPU")):
            data = metrics.get(metric)
            values = (metric, f"{data['average']:.1f}%" if data else "N/A",
                      f"{data['peak']:.1f}%" if data else "N/A", str(data["samples"]) if data else "0")
            for j, value in enumerate(values):
                item = QTableWidgetItem(value)
                if j:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(i, j, item)
        layout.addWidget(table, 1)
        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()
        dialog.deleteLater()
