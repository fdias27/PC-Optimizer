from pathlib import Path

from PySide6.QtCore import (
    QFileInfo,
    QSignalBlocker,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Slot,
)
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.game_profiles import list_profiles
from core.gaming_session import current_session
from core.manual_games import add_game, list_games, remove_game
from core.workers.gaming_tasks import ActivityTask, GameScan, MetricsTask, SessionTask
from ui.game_profile_dialog import GameProfile
from ui.table_selection import style_table_selection


class Gaming(QWidget):
    def __init__(self):
        super().__init__()
        self.busy = False
        self.games = []
        self.errors = []
        self.profiles = {}
        self.session_busy = False
        self.session = None
        self.metrics_busy = False
        self.auto_game = None
        self.auto_pids = set()
        self.auto_misses = 0
        self.auto_operation = None
        self.icons = {}
        self.activity = {}
        self.activity_known = False
        self.activity_busy = False
        self.generation = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 18, 26, 16)
        layout.setSpacing(8)
        layout.addWidget(QLabel("SYSTEM OPTIMIZATION", objectName="tag"))
        layout.addWidget(QLabel("Gaming", objectName="heading"))
        layout.addWidget(QLabel("Discover installed games and applications from supported launchers."))
        metrics = QHBoxLayout()
        self.counters = {}
        for name in ("Library entries", "Launchers", "Hidden components", "Active entries"):
            card = QFrame(objectName="metric")
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 10, 16, 10)
            box.addWidget(QLabel(name))
            value = QLabel("--")
            value.setStyleSheet("font-size:24px;font-weight:bold;color:#C4B5FD;")
            box.addWidget(value)
            metrics.addWidget(card, 1)
            self.counters[name] = value
        layout.addLayout(metrics)
        session_card = QFrame(objectName="metric")
        session_row = QHBoxLayout(session_card)
        session_row.setContentsMargins(16, 12, 16, 12)
        self.session_label = QLabel("Gaming Mode inactive")
        self.session_label.setTextFormat(Qt.TextFormat.PlainText)
        self.session_label.setWordWrap(True)
        session_row.addWidget(self.session_label, 1)
        self.session_button = QPushButton("Start Session")
        self.session_button.setEnabled(False)
        self.session_button.clicked.connect(self.toggle_session)
        session_row.addWidget(self.session_button)
        self.boost_button = QPushButton("Boost Priority")
        self.boost_button.setEnabled(False)
        self.boost_button.clicked.connect(self.boost_priority)
        session_row.addWidget(self.boost_button)
        layout.addWidget(session_card)
        self.session_peaks = {}
        self.metrics_label = QLabel("Session metrics: inactive")
        self.metrics_label.setWordWrap(True)
        layout.addWidget(self.metrics_label)
        self.auto_mode = QCheckBox("Automatic Gaming Mode")
        self.auto_mode.toggled.connect(self.toggle_auto)
        layout.addWidget(self.auto_mode)
        self.auto_note = QLabel("Automatic mode off. Enable to monitor exact game executables.")
        self.auto_note.setWordWrap(True)
        layout.addWidget(self.auto_note)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by game or launcher...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.render)
        bar.addWidget(self.search, 1)
        self.launcher_filter = QComboBox()
        self.launcher_filter.addItem("All launchers")
        self.launcher_filter.currentTextChanged.connect(self.render)
        bar.addWidget(self.launcher_filter)
        self.refresh = QPushButton("Scan Games")
        self.refresh.clicked.connect(self.scan)
        bar.addWidget(self.refresh)
        self.add_button = QPushButton("Add Game")
        self.add_button.clicked.connect(self.add_manual)
        bar.addWidget(self.add_button)
        layout.addLayout(bar)
        self.show_components = QCheckBox("Show auxiliary components")
        self.show_components.toggled.connect(self.render)
        layout.addWidget(self.show_components)
        self.status = QLabel("Steam, Epic, Riot, Ubisoft, EA, Battle.net and GOG")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 4)
        self.table.setMinimumHeight(212)
        self.table.setHorizontalHeaderLabels(["Game / Application", "Launcher", "Install Location", "Activity"])
        self.table.setColumnWidth(3, 125)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(52)
        self.table.setIconSize(QSize(76, 38))
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 130)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        style_table_selection(self.table)
        layout.addWidget(self.table, 1)
        self.error_button = QPushButton("Scan Details")
        self.error_button.setEnabled(False)
        self.error_button.clicked.connect(self.show_errors)
        actions = QHBoxLayout()
        actions.addStretch()
        history = QPushButton("Session History")
        history.clicked.connect(self.open_session_history)
        actions.addWidget(history)
        self.profile_button = QPushButton("Game Details")
        self.profile_button.setEnabled(False)
        self.profile_button.clicked.connect(self.open_profile)
        self.table.itemDoubleClicked.connect(lambda * _: self.open_profile())
        actions.addWidget(self.profile_button)
        self.remove_button = QPushButton("Remove Entry")
        self.remove_button.setEnabled(False)
        self.remove_button.clicked.connect(self.remove_manual)
        self.table.itemSelectionChanged.connect(self.update_remove)
        actions.addWidget(self.remove_button)
        actions.addWidget(self.error_button)
        layout.addLayout(actions)
        self.setStyleSheet("""
            QLabel {color:#B5B1C9;font-size:13px;}
            QLabel#tag {color:#A78BFA;font:bold 11px 'Segoe UI';}
            QLabel#heading {color:white;font:bold 28px 'Segoe UI';}
            QFrame#metric {background:#211D33;border:1px solid #393348;border-radius:10px;}
            QComboBox {background:#211D33;color:white;border:1px solid #51436B;border-radius:8px;padding:11px 30px 11px 11px;}
            QComboBox:hover {border-color:#A78BFA;}
            QComboBox::drop-down {subcontrol-origin:padding;subcontrol-position:top right;width:28px;border:none;background:transparent;}
            QComboBox::down-arrow {image:url("__CHEVRON__");width:16px;height:16px;}
            QComboBox QAbstractItemView {background:#211D33;color:white;selection-background-color:#533B86;}
            QCheckBox {color:#B5B1C9;spacing:8px;}
            QLineEdit {background:#211D33;color:white;border:1px solid #51436B;border-radius:8px;padding:12px;}
            QPushButton {background:#7C3AED;color:white;border:0;border-radius:8px;padding:12px 20px;font-weight:bold;}
            QPushButton:hover {background:#8B5CF6;}
            QPushButton:disabled {background:#302748;color:#9891AA;}
            QTableWidget {background:#171522;color:white;border:1px solid #393348;border-radius:8px;gridline-color:#292537;}
            QHeaderView { background: transparent; }
            QHeaderView::section:first { border-top-left-radius: 7px; }
            QHeaderView::section {background:#211D33;color:#D8B4FE;padding:12px;border:0;font-weight:bold;}
            QTableWidget::item:selected {background:#39245E;border:none;}
            QTableWidget::item:focus {outline:none;border:none;}
            QScrollBar:vertical {background:transparent;width:10px;}
            QScrollBar::handle:vertical {background:#45405C;min-height:35px;border-radius:5px;}
            QScrollBar::handle:vertical:hover {background:#8B5CF6;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
        """.replace("__CHEVRON__", (Path(__file__).resolve().parent.parent / "assets/icons/chevron-down.svg").as_posix()))
        self.activity_timer = QTimer(self)
        self.activity_timer.setInterval(3000)
        self.activity_timer.timeout.connect(self.request_activity)
        self.metrics_timer = QTimer(self)
        self.metrics_timer.setInterval(5000)
        self.metrics_timer.timeout.connect(self.request_metrics)
        self.activity_note = QLabel("Activity is based on accessible executable paths.")
        self.activity_note.setWordWrap(True)
        layout.insertWidget(layout.count() - 1, self.activity_note)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_session()
        if not self.games:
            self.scan()
        self.activity_timer.start()
        self.request_activity()

    def hideEvent(self, event):
        if not self.auto_mode.isChecked() and not self.session:
            self.activity_timer.stop()
        super().hideEvent(event)

    def request_activity(self):
        if self.busy or self.session_busy or self.activity_busy or (not self.isVisible() and not self.auto_mode.isChecked() and not self.session) or getattr(self.window(), "closing", False):
            return
        self.activity_busy = True
        task = ActivityTask([dict(g) for g in self.games], self.generation, self.session)
        task.signals.done.connect(self.display_activity)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display_activity(self, data, error):
        self.activity_busy = False
        generation, result, watch = data
        if generation != self.generation or self.busy:
            return
        self.activity_known = result is not None
        self.activity, inaccessible = result or ({}, 0)
        self.activity_note.setText(
            f"Activity based on accessible paths | {inaccessible} processes without a readable path"
            if result is not None else "Activity unavailable. Retrying automatically."
        )
        self.update_activity_cells()
        self.evaluate_auto(watch)

    def toggle_auto(self, enabled):
        if enabled:
            answer = QMessageBox.question(self, "Automatic Gaming Mode",
                "Automatically start a session for one detected game with an exact executable and restore its power plan when it exits? "
                "Monitoring continues while PC Optimizer is open. Priority changes remain manual.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                self.auto_mode.setChecked(False)
                return
            self.auto_note.setText("Automatic mode enabled. Waiting for a configured game.")
            self.activity_timer.start()
            self.request_activity()
        else:
            self.auto_note.setText("Automatic start off. Active sessions still monitor game exit.")
            self.auto_game = None
            self.auto_pids.clear()
            if not self.isVisible() and not self.session:
                self.activity_timer.stop()

    def evaluate_auto(self, watch):
        if self.session_busy or not self.activity_known or getattr(self.window(), "closing", False):
            return
        if QApplication.activeModalWidget() is not None:
            return
        if getattr(self, "session_error", False):
            return
        if self.session:
            if watch is None or watch[0] != self.session["id"] or not watch[1]:
                self.auto_misses = 0
                self.auto_note.setText("Waiting for the session game executable. End Session is also available.")
                return
            if watch[2]:
                self.auto_misses = 0
                self.auto_note.setText("Session game is running or its process is still present.")
                return
            self.auto_misses += 1
            self.auto_note.setText(f"Checking game exit ({self.auto_misses}/3)...")
            if self.auto_misses >= 3:
                self.run_auto(SessionTask(), "end")
            return
        if not self.auto_mode.isChecked():
            return
        candidates = [g for g in self.games if g["id"] in self.profiles and g.get("executable")
                      and not g.get("missing") and self.activity.get(g["id"], {}).get("exact")]
        if len(candidates) != 1:
            configured = [g for g in self.games if g["id"] in self.profiles and g.get("executable") and not g.get("missing")]
            self.auto_note.setText("Multiple games detected. Select a session manually." if candidates else "Waiting for exact executable: " + ", ".join(g["name"] for g in configured[:4]) if configured else "No configured games. Set an executable in Game Details.")
            return
        game = candidates[0]
        self.auto_game = game["id"]
        self.auto_pids = set(self.activity[self.auto_game]["pids"])
        self.auto_misses = 0
        self.run_auto(SessionTask(dict(game), self.profiles[self.auto_game]["goal"]), "start")

    def run_auto(self, task, operation):
        self.session_busy = True
        self.auto_operation = operation
        self.auto_mode.setEnabled(False)
        self.update_session_button()
        task.signals.done.connect(self.auto_finished)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def auto_finished(self, message, error):
        operation = self.auto_operation
        self.auto_operation = None
        self.session_busy = False
        self.refresh_session()
        self.auto_mode.setEnabled(True)
        if error or (operation == "start" and (not self.session or self.session["outcome"] != "Active")):
            self.auto_mode.setChecked(False)
            self.auto_note.setText("Automatic session requires attention: " + str(error or message))
        else:
            if operation == "end":
                self.auto_game = None
                self.auto_pids.clear()
                self.auto_misses = 0
            self.auto_note.setText(str(message))
            self.request_activity()

    def update_activity_cells(self):
        self.counters["Active entries"].setText(str(len(self.activity)) if self.activity_known else "--")
        for row in range(self.table.rowCount()):
            game = self.table.item(row, 0)
            if game is None:
                continue
            activity = self.activity.get(game.data(Qt.ItemDataRole.UserRole))
            text = ("Running" if activity["exact"] else "Activity detected") if activity else ("Not detected" if self.activity_known else "Unknown")
            item = QTableWidgetItem(text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if activity:
                item.setForeground(QColor("#6EE7B7"))
                item.setToolTip("PID: " + ", ".join(map(str, activity["pids"])) + ("\nFolder match may include helper processes." if not activity["exact"] else ""))
            self.table.setItem(row, 3, item)

    def scan(self):
        if self.busy:
            return
        self.busy = True
        self.refresh.setEnabled(False)
        self.add_button.setEnabled(False)
        self.remove_button.setEnabled(False)
        self.error_button.setEnabled(False)
        self.table.setRowCount(0)
        self.status.setText("Scanning supported launchers...")
        task = GameScan()
        task.signals.done.connect(self.display)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display(self, data, error):
        self.busy = False
        self.refresh.setEnabled(True)
        self.add_button.setEnabled(True)
        automatic, self.errors = data or ([], [error])
        self.automatic_games = list(automatic)
        self.merge_manual()

    def merge_manual(self):
        self.generation += 1
        self.activity = {}
        self.activity_known = False
        self.games = [dict(game) for game in getattr(self, "automatic_games", [])]
        try:
            self.games.extend(list_games())
        except Exception as error:
            log_error()
            self.errors = list(self.errors) + [f"Manual library: {error}"]
        self.games.sort(key=lambda game: game["name"].casefold())
        try:
            self.profiles = list_profiles()
        except Exception as error:
            log_error()
            self.profiles = {}
            self.errors = list(self.errors) + [f"Game profiles: {error}"]
        for game in self.games:
            profile = self.profiles.get(game["id"], {})
            if profile.get("executable"):
                game["executable"] = profile["executable"]
                game["missing"] = not Path(game["executable"]).is_file()
        self.icons.clear()
        previous = self.launcher_filter.currentText()
        with QSignalBlocker(self.launcher_filter):
            self.launcher_filter.clear()
            self.launcher_filter.addItems(["All launchers"] + sorted({g["launcher"] for g in self.games}))
            if self.launcher_filter.findText(previous) >= 0:
                self.launcher_filter.setCurrentText(previous)
        self.error_button.setEnabled(bool(self.errors))
        self.render()
        self.request_activity()

    def render(self, *_):
        if self.busy:
            return
        query = self.search.text().casefold().strip()
        visible = [g for g in self.games if self.show_components.isChecked() or not g.get("auxiliary")]
        launcher = self.launcher_filter.currentText()
        rows = [g for g in visible if query in (g["name"] + " " + g["launcher"]).casefold()
                and (launcher == "All launchers" or launcher == g["launcher"])]
        self.counters["Library entries"].setText(str(len(visible)))
        self.counters["Launchers"].setText(str(len({g["launcher"] for g in visible if g["launcher"] != "Manual"})))
        self.counters["Hidden components"].setText(str(len(self.games) - len(visible)))
        self.table.setRowCount(len(rows))
        for i, game in enumerate(rows):
            for j, value in enumerate((game["name"], game["launcher"], game["path"])):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if j == 0:
                    item.setIcon(self.game_icon(game))
                    item.setData(Qt.ItemDataRole.UserRole, game["id"])
                    if game.get("missing"):
                        item.setText(value + " (missing executable)")
                self.table.setItem(i, j, item)
        status = [f"{len(rows):,} shown"]
        hidden = len(self.games) - len(visible)
        if hidden:
            noun = "component" if hidden == 1 else "components"
            status.append(f"{hidden} auxiliary {noun} hidden")
        if len(visible) > len(rows):
            status.append(f"{len(visible) - len(rows)} hidden by filters")
        status.append(f"{len(self.errors)} scan issues")
        if not self.games:
            status.append("No supported entries found")
        self.status.setText(" | ".join(status))
        self.table.clearSelection()
        self.update_remove()
        self.update_activity_cells()

    def selected_manual(self):
        if self.busy or not self.table.selectedItems():
            return None
        item = self.table.item(self.table.currentRow(), 0)
        key = item.data(Qt.ItemDataRole.UserRole) if item else None
        return key if isinstance(key, str) and key.startswith("manual:") else None

    def update_remove(self):
        self.remove_button.setEnabled(self.selected_manual() is not None)
        game = self.selected_game()
        self.profile_button.setEnabled(bool(game and not game.get("auxiliary")))
        self.update_session_button()

    def refresh_session(self):
        try:
            old_id = self.session["id"] if self.session else None
            self.session = current_session()
            if old_id != (self.session["id"] if self.session else None):
                self.auto_misses = 0
                self.session_peaks.clear()
            if self.session:
                self.activity_timer.start()
            elif not self.isVisible() and not self.auto_mode.isChecked():
                self.activity_timer.stop()
            self.session_error = False
            self.session_label.setText("Gaming Mode: " + self.session["name"] if self.session else "Gaming Mode inactive")
            if self.session and self.session["outcome"] == "Active":
                self.metrics_timer.start()
                self.request_metrics()
            else:
                self.metrics_timer.stop()
                self.metrics_label.setText("Session metrics: inactive")
        except Exception as error:
            log_error()
            self.session_error = True
            self.metrics_timer.stop()
            self.session_label.setText("Gaming Mode unavailable: " + str(error))
        self.update_session_button()

    def request_metrics(self):
        if self.metrics_busy or self.session_busy or not self.session or self.session["outcome"] != "Active" or getattr(self.window(), "closing", False):
            return
        self.metrics_busy = True
        task = MetricsTask(self.session["id"])
        task.signals.done.connect(self.display_metrics)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def display_metrics(self, data, error):
        self.metrics_busy = False
        sid, values = data
        if not self.session or self.session["id"] != sid:
            return
        if values is None:
            self.metrics_label.setText("Session metrics unavailable.")
            return
        labels = [f"{metric} {values[metric]:.1f}%" if metric in values else f"{metric} N/A" for metric in ("CPU", "RAM", "GPU")]
        for metric, value in values.items():
            self.session_peaks[metric] = max(value, self.session_peaks.get(metric, 0))
        peaks = [f"{metric} {self.session_peaks[metric]:.0f}%" for metric in ("CPU", "RAM", "GPU")
                 if metric in self.session_peaks]
        self.metrics_label.setText("Now   " + " | ".join(labels) + "     Peak   " + " | ".join(peaks))

    def update_session_button(self):
        game = self.selected_game()
        self.session_button.setText("End Session" if self.session else "Start Session")
        self.session_button.setEnabled(
            not self.session_busy and not getattr(self, "session_error", False)
            and bool(self.session or (game and not game.get("auxiliary") and not game.get("missing"))))
        self.boost_button.setEnabled(bool(not self.session_busy and self.session and game
            and self.session["game_id"] == game["id"] and self.session["outcome"] == "Active"
            and game.get("executable") and not game.get("missing")))

    def boost_priority(self):
        if not self.boost_button.isEnabled():
            return
        game = self.selected_game()
        if not game:
            return
        answer = QMessageBox.question(self, "Boost Priority",
            "Set the matching game process from Normal to Above normal priority? "
            "This does not guarantee better FPS. End Session restores the original priority when possible.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.session_busy = True
        self.update_session_button()
        task = SessionTask(dict(game), boost=True)
        task.signals.done.connect(self.session_finished)
        QThreadPool.globalInstance().start(task)

    def toggle_session(self):
        if self.session_busy:
            return
        game = self.selected_game()
        if self.session:
            question = "End the session and restore the previous power plan if it is still safe to do so?"
            task = SessionTask()
        elif game:
            goal = self.profiles.get(game["id"], {}).get("goal", "Keep current plan")
            question = f"Start a session for {game['name']} using {goal}? The game will not be launched automatically."
            task = SessionTask(dict(game), goal)
        else:
            return
        answer = QMessageBox.question(self, "Gaming Mode", question, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.auto_mode.isChecked():
            self.auto_mode.setChecked(False)
        self.session_busy = True
        self.update_session_button()
        task.signals.done.connect(self.session_finished)
        QThreadPool.globalInstance().start(task)

    @Slot(object, str)
    def session_finished(self, message, error):
        self.session_busy = False
        self.refresh_session()
        if error:
            QMessageBox.warning(self, "Gaming Mode", error)
        else:
            QMessageBox.information(self, "Gaming Mode", str(message))
        self.request_activity()

    def selected_game(self):
        if self.busy or not self.table.selectedItems():
            return None
        item = self.table.item(self.table.currentRow(), 0)
        if item is None:
            return None
        key = item.data(Qt.ItemDataRole.UserRole)
        return next((g for g in self.games if g["id"] == key), None)

    def open_session_history(self):
        from ui.session_history_dialog import SessionHistoryDialog
        dialog = SessionHistoryDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_profile(self):
        game = self.selected_game()
        if not game or game.get("auxiliary"):
            return
        dialog = GameProfile(game, self.profiles.get(game["id"], {}), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.merge_manual()
        dialog.deleteLater()

    def add_manual(self):
        if self.busy:
            return
        file, _ = QFileDialog.getOpenFileName(self, "Choose game executable", "", "Executables (*.exe)")
        if not file:
            return
        name, ok = QInputDialog.getText(self, "Add Game", "Game name", text=Path(file).stem)
        if not ok:
            return
        try:
            add_game(name, file)
            self.merge_manual()
            self.search.clear()
            self.launcher_filter.setCurrentText("Manual")
        except Exception as error:
            log_error()
            QMessageBox.warning(self, "Add Game", str(error))

    def remove_manual(self):
        key = self.selected_manual()
        if not key:
            return
        answer = QMessageBox.question(self, "Remove Entry", "Remove this entry from PC Optimizer? The installed game will not be deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            try:
                remove_game(key)
                self.merge_manual()
            except Exception as error:
                log_error()
                QMessageBox.warning(self, "Remove Entry", str(error))

    def game_icon(self, game):
        key = game["id"]
        if key not in self.icons:
            icon = QIcon()
            if game.get("artwork"):
                pixmap = QPixmap(game["artwork"])
                if not pixmap.isNull():
                    icon = QIcon(pixmap.scaled(76, 38, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            if icon.isNull() and game.get("icon_path"):
                icon = QFileIconProvider().icon(QFileInfo(game["icon_path"]))
            if icon.isNull():
                icon = QIcon(str(Path(__file__).resolve().parent.parent / "assets/icons/gamepad-2-active.svg"))
            if icon.isNull():
                icon = QFileIconProvider().icon(QFileIconProvider.IconType.File)
            self.icons[key] = icon
        return self.icons[key]

    def show_errors(self):
        box = QMessageBox(self)
        box.finished.connect(box.deleteLater)
        box.setWindowTitle("Scan Details")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("\n".join(self.errors[:30]))
        box.exec()
