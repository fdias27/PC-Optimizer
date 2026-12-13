from datetime import datetime
from html import escape

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.performance_manager import get_power_plans, history_state, set_power_plan


def plan_icon(guid):
    styles = {
        "381b4222-f694-41f0-9685-ff5bb260df2e": (
            "#192940", "#60A5FA",
            "M12 3v17 M8 21h8 M3 7l9-2 9 2 M5 7l-4 9q4 4 8 0L5 7 M19 7l-4 9q4 4 8 0L19 7"),
        "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": (
            "#39245E", "#BEA2FF", "M14 2 4 14h7l-1 8 10-12h-7z"),
        "a1841308-3541-4fab-bc81-f71556f20b4a": (
            "#15352F", "#6EE7B7",
            "M5 18C-1 5 13 8 20 3C23 16 15 24 5 18Z M3 21l12-10"),
    }
    bg, color, path = styles.get(guid.lower(), (
        "#302748", "#D8B4FE",
        "M3 7h5m4 0h9M3 17h10m4 0h4M8 5h4v4H8zM13 15h4v4h-4z"))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">
        <rect width="48" height="48" rx="12" fill="{bg}"/>
        <path transform="translate(12 12)" d="{path}" fill="none" stroke="{color}"
              stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>"""
    widget = QSvgWidget()
    widget.setFixedSize(48, 48)
    widget.load(svg.encode("ascii"))
    return widget


class Signals(QObject):
    done = Signal(object, str)


class PlanTask(QRunnable):
    def __init__(self, guid, restore_id):
        super().__init__()
        self.restore_id = restore_id
        self.guid = guid
        self.signals = Signals()

    def run(self):
        messages = []
        if self.guid is not None:
            try:
                result = set_power_plan(self.guid, restore_id=self.restore_id)
                if result.get("warning"):
                    messages.append(result["warning"])
            except Exception as exc:
                log_error()
                messages.append(f"Plan change could not be completed or verified. {exc}")
        try:
            data = get_power_plans()
        except Exception as exc:
            log_error()
            self.signals.done.emit(None, " ".join(messages + [str(exc)]))
            return
        try:
            data["history"], pending = history_state()
            data["restore_safe"] = not pending
            if pending:
                messages.append("History incomplete. Restore is disabled until the next recorded change.")
        except Exception as exc:
            log_error()
            data["history"] = None
            messages.append(f"History unavailable. {exc}")
        self.signals.done.emit(data, "\n".join(messages))


from PySide6.QtCore import QTimer
from core.power_status import read_power_status
from core.power_recommendation import recommend
from PySide6.QtWidgets import QComboBox


class Performance(QWidget):
    def __init__(self):
        super().__init__()
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.setSpacing(14)
        layout.addWidget(QLabel("SYSTEM OPTIMIZATION", objectName="tag"))
        layout.addWidget(QLabel("Performance", objectName="heading"))
        layout.addWidget(QLabel("Choose how Windows balances performance and power usage."))

        supply = QFrame(objectName="card")
        line = QHBoxLayout(supply)
        line.setContentsMargins(22, 16, 22, 16)
        self.source = QLabel(objectName="name")
        self.battery = QLabel()
        self.battery.setWordWrap(True)
        self.battery.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        line.addWidget(self.source)
        line.addWidget(self.battery, 1)
        layout.addWidget(supply)
        self.power_timer = QTimer(self)
        self.power_timer.setInterval(5000)
        self.power_timer.timeout.connect(self.update_supply)
        self.available_plans = []
        recommendation = QFrame(objectName="card")
        recommendation_layout = QVBoxLayout(recommendation)
        recommendation_layout.setContentsMargins(22, 14, 22, 14)
        top = QHBoxLayout()
        top.addWidget(QLabel("Recommended Plan", objectName="name"))
        top.addStretch()
        self.goal = QComboBox()
        self.goal.addItems(["Everyday use", "Performance", "Battery life"])
        self.goal.currentTextChanged.connect(self.update_recommendation)
        top.addWidget(self.goal)
        recommendation_layout.addLayout(top)
        self.advice = QLabel("Loading plans...")
        self.advice.setWordWrap(True)
        self.advice.setTextFormat(Qt.TextFormat.PlainText)
        recommendation_layout.addWidget(self.advice)
        buttons = QHBoxLayout()
        self.apply_recommended = QPushButton("Apply Recommended")
        self.apply_recommended.setEnabled(False)
        self.apply_recommended.clicked.connect(self.confirm_recommended)
        buttons.addWidget(self.apply_recommended)
        buttons.addStretch()
        analyze = QPushButton("Analyze Performance")
        analyze.clicked.connect(self.open_analysis)
        buttons.addWidget(analyze)
        recommendation_layout.addLayout(buttons)
        layout.addWidget(recommendation)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Power Plans", objectName="name"))
        bar.addStretch()
        services = QPushButton("Services")
        services.clicked.connect(self.open_services)
        bar.addWidget(services)
        self.history = QPushButton("History")
        self.history.clicked.connect(self.show_history)
        bar.addWidget(self.history)
        self.restore = QPushButton("Restore Previous")
        self.restore.clicked.connect(self.undo)
        bar.addWidget(self.restore)
        self.refresh = QPushButton("Refresh")
        self.refresh.clicked.connect(lambda: self.load())
        bar.addWidget(self.refresh)
        layout.addLayout(bar)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll)

        self.setStyleSheet("""
            QLabel { color: #B5B1C9; font-size: 13px; }
            QLabel#tag { color: #A78BFA; font: bold 11px 'Segoe UI'; }
            QLabel#heading { color: white; font: bold 28px 'Segoe UI'; }
            QLabel#name { color: white; font: bold 16px 'Segoe UI'; }
            QLabel#active { color: #6EE7B7; font-weight: bold; }
            QFrame#card, QFrame#selected {
                background: #171522; border: 1px solid #393348;
                border-radius: 12px;
            }
            QFrame#selected { background: #251D40; border-color: #A78BFA; }
            QPushButton {
                color: white; background: #302748; border: 1px solid #51436B;
                border-radius: 7px; padding: 9px 18px; font-weight: bold;
            }
            QPushButton:hover { background: #7C3AED; }
            QPushButton:disabled { color: #9891AA; }
            QScrollArea { border: none; }
            QComboBox {
                background: #252039; color: #E8E0FF;
                border: 1px solid #51436B; border-radius: 7px; padding: 7px 12px;
            }
            QComboBox QAbstractItemView {
                background: #201D30; color: white;
                selection-background-color: #533B86;
            }
            QScrollBar:vertical { background: transparent; width: 10px; }
            QScrollBar::handle:vertical {
                background: #45405C; min-height: 35px; border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover { background: #8B5CF6; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
        """)

    def open_services(self):
        from ui.service_dialog import ServiceDialog
        dialog = ServiceDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def update_supply(self):
        source, details = read_power_status()
        self.source.setText(source)
        self.battery.setText(details)
        self.update_recommendation()

    def update_recommendation(self, *_):
        plan, reason = recommend(self.available_plans, self.source.text(), self.goal.currentText())
        self.apply_recommended.setEnabled(bool(plan and not plan["active"] and not self.busy))
        if plan is None:
            self.advice.setText(reason)
        else:
            active = " (already active)" if plan["active"] else ""
            self.advice.setText(f"{plan['display_name']}{active}  |  {reason}")

    def open_analysis(self):
        from ui.analysis_dialog import AnalysisDialog
        dialog = AnalysisDialog(self)
        dialog.exec()
        target = dialog.destination
        dialog.deleteLater()
        if target in ("cleaner", "processes"):
            window = self.window()
            page = window.cleaner_page if target == "cleaner" else window.processes
            index = window.pages.indexOf(page)
            window.button_group.button(index).click()

    def confirm_recommended(self):
        if self.busy:
            return
        plan, _ = recommend(self.available_plans, self.source.text(), self.goal.currentText())
        if not plan or plan["active"]:
            return
        answer = QMessageBox.question(self, "Apply recommended plan",
            f"Activate {plan['display_name']}? You can restore the previous plan from Performance.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            self.load(plan["guid"])

    def hideEvent(self, event):
        self.power_timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.update_supply()
        self.power_timer.start()
        self.load()

    def show_history(self):
        dialog = QDialog(self)
        dialog.finished.connect(dialog.deleteLater)
        dialog.setWindowTitle("Power Plan History")
        dialog.resize(540, 410)
        dialog.setStyleSheet("QDialog {background:#171522;} QTextBrowser {background:#201D30;color:white;border:0;padding:12px;}")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Power Plan History", objectName="name"))
        layout.addWidget(QLabel("Last 100 changes made in PC Optimizer · Local time"))
        view = QTextBrowser()
        lines = []
        for item in self.records:
            stamp = datetime.fromisoformat(item["stamp"]).astimezone().strftime("%d %b %Y · %H:%M:%S")
            lines.append(f'<p style="color:#BBA5FF">{stamp} · {escape(item["action"])}</p>'
                         f'<b>{escape(item["old_name"])} → {escape(item["new_name"])}</b><br><br>')
        view.setHtml("".join(lines) or "No power plan changes recorded yet.")
        layout.addWidget(view)
        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

    def undo(self):
        last = self.records[0]
        box = QMessageBox(self)
        box.finished.connect(box.deleteLater)
        box.setWindowTitle("Restore Previous Plan")
        box.setStyleSheet("QMessageBox {background:#171522;}")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"Switch from {last['new_name']} to {last['old_name']}?")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if box.exec() == QMessageBox.StandardButton.Yes:
            self.load(last["before_id"], last["id"])

    def load(self, guid=None, restore_id=None):
        if self.busy:
            return
        self.busy = True
        self.apply_recommended.setEnabled(False)
        self.history.setEnabled(False)
        self.restore.setEnabled(False)
        self.refresh.setEnabled(False)
        self.scroll.setEnabled(False)
        self.status.setText("Applying plan..." if guid else "Loading plans...")
        task = PlanTask(guid, restore_id)
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    def display(self, data, error):
        self.busy = False
        self.refresh.setEnabled(True)
        if data is None:
            self.available_plans = []
            self.update_recommendation()
            self.status.setText(f"Check the active plan before retrying. {error}")
            self.scroll.hide()
            return

        self.available_plans = data["plans"]
        self.update_recommendation()
        self.records = data["history"] or []
        self.history.setEnabled(data["history"] is not None)
        last = self.records[0] if self.records and data.get("restore_safe") else None
        available = bool(last and last["after_id"] == data["active_guid"] and
                         any(p["guid"] == last["before_id"] for p in data["plans"]))
        self.restore.setEnabled(available)
        self.restore.setToolTip("Restore " + last["old_name"] if available else "No matching previous plan available")
        descriptions = {
            "Balanced": "Adjusts performance to match your workload.",
            "High Performance": "Prioritizes performance and may use more power.",
            "Power Saver": "Reduces power usage and may limit performance."
        }
        body = QWidget()
        cards = QVBoxLayout(body)
        cards.setContentsMargins(0, 0, 6, 0)
        cards.setSpacing(12)

        for plan in data["plans"]:
            active = plan["active"]
            name = plan["display_name"]
            card = QFrame(objectName="selected" if active else "card")
            row = QHBoxLayout(card)
            row.setContentsMargins(22, 20, 22, 20)
            row.setSpacing(16)
            row.addWidget(plan_icon(plan["guid"]))
            labels = QVBoxLayout()
            for value, key in [(name, "name"), (descriptions.get(name, "Windows power plan"), "description")]:
                label = QLabel(value, objectName=key)
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                label.setToolTip(plan["name"])
                labels.addWidget(label)
            row.addLayout(labels, 1)
            if active:
                self.status.setText(f"Active plan: {name}" + ("\n" + error if error else ""))
                row.addWidget(QLabel("●  Active", objectName="active"))
            else:
                button = QPushButton("Activate")
                button.clicked.connect(lambda checked=False, g=plan["guid"]: self.load(g))
                row.addWidget(button)
            cards.addWidget(card)

        cards.addStretch()
        self.scroll.setWidget(body)
        self.scroll.setEnabled(True)
        self.scroll.show()

