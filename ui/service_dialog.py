from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from ui.table_selection import StableSelectionDelegate
from core.service_manager import (
    allowed_action,
    change_startup,
    control_service,
    get_service_details,
    get_services,
    protection_reason,
    service_history,
    service_warning,
)


class ServiceSignals(QObject):
    done = Signal(object, str)


class ServiceTask(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = ServiceSignals()

    def run(self):
        try:
            self.signals.done.emit(get_services(), "")
        except Exception as exc:
            log_error()
            self.signals.done.emit(None, str(exc))


class ServiceDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Windows Services")
        self.resize(1060, 690)
        self.setMinimumSize(760, 460)
        self.rows = []
        self.skipped = 0
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        title = QLabel("Windows Services")
        title.setStyleSheet("font-size: 25px; font-weight: bold; color: white;")
        layout.addWidget(title)
        layout.addWidget(QLabel("Inspect background services and their startup configuration."))
        metrics = QHBoxLayout()
        self.metrics = {}
        for name in ("Total", "Running", "Stopped"):
            card = QFrame(objectName="metric")
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 10, 16, 10)
            box.addWidget(QLabel(name))
            value = QLabel("--")
            value.setStyleSheet("font-size:24px;font-weight:bold;color:" +
                                ("#6EE7B7" if name == "Running" else "#C4B5FD") + ";")
            box.addWidget(value)
            self.metrics[name] = value
            metrics.addWidget(card, 1)
        layout.addLayout(metrics)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search services...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.render)
        bar.addWidget(self.search, 1)
        self.filter = QComboBox()
        self.filter.addItems(["All", "Running", "Stopped", "Other"])
        self.filter.currentTextChanged.connect(self.render)
        bar.addWidget(self.filter)
        self.refresh = QPushButton("Refresh")
        self.refresh.clicked.connect(self.load)
        bar.addWidget(self.refresh)
        layout.addLayout(bar)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Service", "Internal Name", "Status", "Startup", "Protection"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 110)
        self.table.setColumnWidth(4, 110)
        self.table.setShowGrid(True)
        self.table.setGridStyle(Qt.PenStyle.SolidLine)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.itemDoubleClicked.connect(lambda * _: self.open_details())
        layout.addWidget(self.table, 1)
        self.details = QPushButton("View Details")
        self.details.setEnabled(False)
        self.details.clicked.connect(self.open_details)
        self.table.itemSelectionChanged.connect(
            lambda: self.details.setEnabled(not self.busy and bool(self.table.selectedItems()))
        )
        actions = QHBoxLayout()
        actions.addStretch()
        history = QPushButton("History")
        history.clicked.connect(self.open_history)
        actions.addWidget(history)
        actions.addWidget(self.details)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.setStyleSheet("""
            QDialog {background:#151322;}
            QFrame#metric {background:#211D33;border:1px solid #393348;border-radius:10px;}
            QTableWidget {gridline-color:#292537;}
            QTableWidget::item:selected {background:#39245E;border:none;}
            QTableWidget::item:focus {border:none;outline:none;}
            QLabel {color:#B5B1C9; font-size:13px;}
            QTableWidget {background:#171522; color:#F4F4F5; border:1px solid #393348; border-radius:8px; selection-background-color:#39245E;}
            QHeaderView::section {background:#211D33; color:#D8B4FE; padding:12px; border:0; font-weight:bold;}
            QLineEdit,QComboBox {background:#211D33; color:white; border:1px solid #51436B; border-radius:8px; padding:9px;}
            QComboBox QAbstractItemView {background:#211D33; color:white; selection-background-color:#533B86;}
            QPushButton {background:#7C3AED; color:white; border:0; border-radius:8px; padding:10px 18px; font-weight:bold;}
            QPushButton:hover {background:#8B5CF6;}
            QPushButton:disabled {background:#302748; color:#9891AA;}
            QScrollBar:vertical {background:transparent; width:10px;}
            QScrollBar::handle:vertical {background:#45405C; min-height:35px; border-radius:5px;}
            QScrollBar::handle:vertical:hover {background:#8B5CF6;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
        """)
        self.load()

    def load(self):
        if self.busy:
            return
        self.busy = True
        self.refresh.setEnabled(False)
        self.details.setEnabled(False)
        self.summary.setText("Loading services...")
        for value in self.metrics.values():
            value.setText("--")
        self.table.setRowCount(0)
        task = ServiceTask()
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        self.busy = False
        self.refresh.setEnabled(True)
        self.error = error
        self.rows, self.skipped = data or ([], 0)
        if data is not None:
            for label, count in (("Total", len(self.rows)),
                ("Running", sum(r["status"] == "running" for r in self.rows)),
                ("Stopped", sum(r["status"] == "stopped" for r in self.rows))):
                self.metrics[label].setText(f"{count:,}")
        self.render()

    def render(self, *_):
        if self.busy:
            return
        if getattr(self, "error", ""):
            self.summary.setText("Services unavailable. " + self.error)
            return
        query = self.search.text().casefold().strip()
        status = self.filter.currentText().lower()
        rows = [r for r in self.rows if query in (r["name"] + " " + r["display"]).casefold()
                and (status == "all" or r["status"] == status
                     or (status == "other" and r["status"] not in ("running", "stopped")))]
        self.table.setRowCount(len(rows))
        from PySide6.QtGui import QColor
        for i, row in enumerate(rows):
            for j, value in enumerate((row["display"], row["name"], row["status"].title(), row["start"].title(), "Protected" if protection_reason(row["name"]).startswith("Protected") else "Optional" if allowed_action(row["name"], "start") else "Read-only")):
                item = QTableWidgetItem(value)
                if j == 2 and row["status"] == "running":
                    item.setForeground(QColor("#6EE7B7"))
                if j >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if j == 4 and value == "Protected":
                    item.setForeground(QColor("#FBBF24"))
                if j == 4 and value == "Optional":
                    item.setForeground(QColor("#A78BFA"))
                item.setToolTip(value)
                self.table.setItem(i, j, item)
        self.summary.setText(f"{len(rows):,} of {len(self.rows):,} services | {self.skipped:,} skipped")
        self.table.clearSelection()
        self.details.setEnabled(False)

    def open_history(self):
        dialog = HistoryDialog(self)
        dialog.exec()
        dialog.deleteLater()
        self.load()

    def open_details(self):
        if self.busy or not self.table.selectedItems():
            return
        item = self.table.item(self.table.currentRow(), 1)
        if item is None:
            return
        dialog = DetailsDialog(item.text(), self)
        dialog.exec()
        dialog.deleteLater()
        self.load()


class DetailsTask(QRunnable):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.signals = ServiceSignals()

    def run(self):
        try:
            self.signals.done.emit(get_service_details(self.name), "")
        except Exception as exc:
            log_error()
            self.signals.done.emit(None, str(exc))


class ControlTask(QRunnable):
    def __init__(self, name, action, previous=None, restore_id=None):
        super().__init__()
        self.name, self.action = name, action
        self.previous = previous
        self.restore_id = restore_id
        self.signals = ServiceSignals()

    def run(self):
        import pythoncom
        pythoncom.CoInitialize()
        try:
            if self.previous is None:
                result = control_service(self.name, self.action)
            else:
                result = change_startup(self.name, self.previous, self.action, self.restore_id)
            self.signals.done.emit(result, "")
        except Exception as exc:
            log_error()
            self.signals.done.emit(None, str(exc))
        finally:
            pythoncom.CoUninitialize()


class DetailsDialog(QDialog):
    def __init__(self, name, parent):
        super().__init__(parent)
        self.name = name
        self.controlling = False
        self.setWindowTitle("Service Details")
        self.resize(760, 610)
        self.setMinimumSize(540, 420)
        self.setStyleSheet(parent.styleSheet())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        title = QLabel(name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet("font-size: 24px; color: white; font-weight: bold;")
        layout.addWidget(title)
        protection = QLabel(protection_reason(name))
        protection.setStyleSheet("color: #FBBF24; font-weight: bold;")
        layout.addWidget(protection)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea {border:0;background:transparent;}")
        body = QWidget()
        self.fields = QVBoxLayout(body)
        self.fields.setContentsMargins(0, 0, 6, 0)
        self.fields.setSpacing(10)
        self.loading = QLabel("Loading details...")
        self.loading.setWordWrap(True)
        self.loading.setTextFormat(Qt.TextFormat.PlainText)
        self.fields.addWidget(self.loading)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        self.action_button = QPushButton("Start / Stop Service")
        self.action_button.setEnabled(False)
        self.action_button.setVisible(allowed_action(name, "start"))
        self.action_button.clicked.connect(self.confirm_control)
        layout.addWidget(self.action_button)
        self.startup_button = QPushButton("Change Startup Type")
        self.startup_button.setVisible(allowed_action(name, "start"))
        self.startup_button.setEnabled(False)
        self.startup_button.clicked.connect(self.confirm_startup)
        layout.addWidget(self.startup_button)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        task = DetailsTask(name)
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        if data is None:
            self.loading.setText("Details unavailable. " + error)
            return
        self.loading.hide()
        self.previous_startup = data.get("Startup type")
        self.startup_button.setEnabled(
            allowed_action(self.name, "start")
            and data.get("Status") == "stopped"
            and self.previous_startup in ("manual", "disabled")
            and data.get("Dependencies") == "None"
            and data.get("Active dependent services") == "None"
        )
        self.startup_button.setToolTip("Stop the service first. Only Manual and Disabled are supported.")
        self.action = "start" if data.get("Status") == "stopped" else "stop"
        self.action_button.setText(self.action.title() + " Service")
        self.action_button.setEnabled(
            allowed_action(self.name, self.action)
            and data.get("Status") in ("running", "stopped")
            and data.get("Dependencies") == "None"
            and data.get("Active dependent services") == "None"
            and (self.action == "stop" or data.get("Startup type") in ("manual", "automatic"))
        )
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        row = col = 0
        for label in ("Display name", "Internal name", "Process ID", "Status", "Startup type", "Account", "Executable command", "Description",
                      "Permission to start", "Permission to stop", "Permission to change startup",
                      "Dependencies", "Active dependent services"):
            value = data.get(label, "Unavailable")
            if label == "Protection":
                continue
            wide = label in ("Display name", "Executable command", "Description", "Dependencies", "Active dependent services")
            if wide and col:
                row += 1
                col = 0
            caption = QLabel(label)
            caption.setStyleSheet("color:#A78BFA; font-weight:bold;")
            content = QLabel(value.title() if label in ("Status", "Startup type") else value)
            content.setTextFormat(Qt.TextFormat.PlainText)
            content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            content.setWordWrap(True)
            from PySide6.QtWidgets import QSizePolicy
            content.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            color = "#6EE7B7" if label == "Status" and value.lower() == "running" else "white"
            content.setStyleSheet(f"background:#211D33;color:{color};border-radius:8px;padding:10px;")
            span = 2 if wide else 1
            grid.addWidget(caption, row * 2, col, 1, span)
            grid.addWidget(content, row * 2 + 1, col, 1, span)
            if wide or col:
                row += 1
                col = 0
            else:
                col = 1
        self.fields.addLayout(grid)
        self.fields.addStretch()

    def confirm_control(self):
        if self.controlling or not self.action_button.isEnabled():
            return
        answer = QMessageBox.question(self, "Confirm service change",
            f"{self.action.title()} {self.name}? "
            + service_warning(self.name) + " "
            "Windows may ask for administrator permission.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.controlling = True
        self.startup_button.setEnabled(False)
        self.action_button.setEnabled(False)
        self.action_button.setText("Waiting for Windows...")
        task = ControlTask(self.name, self.action)
        task.signals.done.connect(self.control_finished)
        QThreadPool.globalInstance().start(task)

    def confirm_startup(self):
        if self.controlling or not self.startup_button.isEnabled():
            return
        target = "disabled" if self.previous_startup == "manual" else "manual"
        answer = QMessageBox.question(self, "Change startup type",
            f"Change {self.name} from {self.previous_startup} to {target}? "
            + service_warning(self.name) + " Windows may ask for administrator permission.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.controlling = True
        self.action_button.setEnabled(False)
        self.startup_button.setEnabled(False)
        self.startup_button.setText("Waiting for Windows...")
        task = ControlTask(self.name, target, self.previous_startup)
        task.signals.done.connect(self.control_finished)
        QThreadPool.globalInstance().start(task)

    def reject(self):
        if not self.controlling:
            super().reject()

    def accept(self):
        if not self.controlling:
            super().accept()

    @Slot(object, str)
    def control_finished(self, status, error):
        self.controlling = False
        if error:
            QMessageBox.warning(self, "Service control", error)
        else:
            QMessageBox.information(self, "Service control", f"Service is now {status}.")
        self.accept()


class HistoryDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Service History")
        self.setStyleSheet("""
            QDialog {background:#151322;}
            QLabel {color:#B5B1C9;font-size:13px;}
            QTableWidget {background:#171522;color:#F4F4F5;border:1px solid #393348;border-radius:8px;gridline-color:#292537;selection-background-color:#39245E;selection-color:white;}
            QHeaderView::section {background:#211D33;color:#D8B4FE;padding:12px;border:0;font-weight:bold;}
            QPushButton {background:#7C3AED;color:white;border:0;border-radius:8px;padding:10px 18px;font-weight:bold;}
            QPushButton:hover {background:#8B5CF6;}
            QPushButton:disabled {background:#302748;color:#9891AA;}
            QScrollBar:vertical {background:transparent;width:10px;}
            QScrollBar::handle:vertical {background:#45405C;min-height:35px;border-radius:5px;}
            QScrollBar::handle:vertical:hover {background:#8B5CF6;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
            QScrollBar:horizontal {background:transparent;height:10px;}
            QScrollBar::handle:horizontal {background:#45405C;min-width:35px;border-radius:5px;}
            QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {width:0px;}
            QScrollBar::add-page:horizontal,QScrollBar::sub-page:horizontal {background:transparent;}
        """)
        self.resize(1040, 560)
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        title = QLabel("Service History")
        title.setStyleSheet("font-size:25px;color:white;font-weight:bold;")
        layout.addWidget(title)
        self.summary = QLabel("Last 100 recorded changes. Only startup changes can be restored.")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Date", "Service", "Action", "Previous", "New", "Outcome"])
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.table.setItemDelegate(StableSelectionDelegate(self.table))
        self.table.setStyleSheet("""QTableWidget::item:selected {background:#39245E;border:0;}
            QTableWidget::item:focus {border:0;outline:0;}""")
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(self.table)
        row = QHBoxLayout()
        row.addStretch()
        self.restore = QPushButton("Restore Startup")
        self.restore.clicked.connect(self.restore_selected)
        self.table.itemSelectionChanged.connect(self.update_restore)
        row.addWidget(self.restore)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout.addLayout(row)
        self.reload()

    def reload(self):
        from datetime import datetime
        from PySide6.QtGui import QColor
        self.records = []
        try:
            self.records = service_history()
        except Exception as error:
            log_error()
            self.summary.setText("History unavailable: " + str(error))
        self.table.setRowCount(len(self.records))
        for i, entry in enumerate(self.records):
            stamp = datetime.fromisoformat(entry["stamp"]).astimezone().strftime("%d %b %Y %H:%M")
            for j, value in enumerate((stamp, entry["name"], entry["action"], entry["previous"].title(), entry["target"].title(), entry["outcome"])):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if j >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if j == 5:
                    item.setForeground(QColor({"Verified": "#6EE7B7", "Pending": "#FBBF24", "Unconfirmed": "#F87171"}.get(value, "#B5B1C9")))
                self.table.setItem(i, j, item)
        self.table.clearSelection()
        self.update_restore()

    def selected_record(self):
        if self.busy or not self.table.selectedItems():
            return None
        entry = self.records[self.table.currentRow()]
        latest = next((r for r in self.records if r["name"].casefold() == entry["name"].casefold()
                       and r["target"] in ("manual", "disabled")), None)
        if entry == latest and entry["outcome"] == "Verified" and allowed_action(entry["name"], "start"):
            return entry
        return None

    def update_restore(self):
        self.restore.setEnabled(self.selected_record() is not None)

    def restore_selected(self):
        entry = self.selected_record()
        if not entry:
            return
        answer = QMessageBox.question(self, "Restore startup type",
            f"Restore {entry['name']} to {entry['previous']}? "
            + service_warning(entry["name"]) + " Administrator approval may be required.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.busy = True
        self.update_restore()
        task = ControlTask(entry["name"], entry["previous"], entry["target"], entry["id"])
        task.signals.done.connect(self.finished_restore)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def finished_restore(self, result, error):
        self.busy = False
        if error:
            QMessageBox.warning(self, "Restore", error)
        else:
            QMessageBox.information(self, "Restore", f"Startup restored to {result}.")
        self.reload()

    def reject(self):
        if not self.busy:
            super().reject()
