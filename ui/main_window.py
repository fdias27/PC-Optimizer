from pathlib import Path

from PySide6.QtCore import QEvent, QElapsedTimer, QSize, QThreadPool, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.preferences import monitoring_interval, restore_window, save_window, startup_page
from ui.cleaner import Cleaner
from ui.dashboard import Dashboard
from ui.gaming import Gaming
from ui.hardware import Hardware
from ui.network_page import Network
from ui.performance import Performance
from ui.processes import Processes
from ui.restore import Restore
from ui.settings import Settings
from ui.startup import Startup


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("PC Optimizer")
        self.resize(1200, 800)
        self.setMinimumSize(620, 280)

        central_widget = QWidget()
        central_widget.setObjectName("background")

        # Only the smallest work areas need to pan the entire layout.
        viewport = QScrollArea()
        viewport.setFrameShape(QFrame.Shape.NoFrame)
        viewport.setWidgetResizable(True)
        central_widget.setMinimumSize(760, 390)
        viewport.setWidget(central_widget)
        self.setCentralWidget(viewport)

        central_widget.setStyleSheet("""
            QWidget#background {
                background: qlineargradient(
                    x1: 0, y1: 1,
                    x2: 1, y2: 0,
                    stop: 0 #08090F,
                    stop: 0.35 #111426,
                    stop: 0.65 #201438,
                    stop: 1 #172B50
                );
            }
        """)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        menu_items = self._build_sidebar(main_layout)
        self._setup_pages(main_layout, menu_items)
        self._setup_shutdown()

    def _build_sidebar(self, main_layout):
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        self.sidebar = sidebar
        sidebar.setFixedWidth(220)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 10, 12, 10)
        sidebar_layout.setSpacing(4)

        main_layout.addWidget(sidebar)

        logo = QLabel("PC Optimizer")
        self.logo = logo
        logo.setObjectName("logo")
        logo.setMaximumHeight(70)
        sidebar_layout.addWidget(logo, 1)

        menu_icons = {
            "Overview": "layout-dashboard",
            "Hardware": "cpu",
            "Processes": "activity",
            "Cleaner": "trash-2",
            "Performance": "zap",
            "Gaming": "gamepad-2",
            "Startup": "power",
            "Network": "wifi",
            "Restore": "history",
            "Settings": "settings"
        }

        icons_path = (
            Path(__file__).resolve().parent.parent
            / "assets" / "icons"
        )

        menu_groups = {
            "MONITOR": [
                "Overview",
                "Hardware",
                "Processes"
            ],
            "OPTIMIZE": [
                "Cleaner",
                "Performance",
                "Gaming",
                "Startup",
                "Network"
            ],
            "SYSTEM": [
                "Restore",
                "Settings"
            ]
        }

        menu_items = []

        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)

        for group, items in menu_groups.items():

            category = QLabel(group)
            category.setObjectName("category")
            sidebar_layout.addWidget(category)

            for item in items:
                index = len(menu_items)
                menu_items.append(item)

                button = QPushButton("  " + item)

                icon = QIcon()

                icon.addFile(
                    str(icons_path / f"{menu_icons[item]}.svg"),
                    QSize(),
                    QIcon.Mode.Normal,
                    QIcon.State.Off
                )

                icon.addFile(
                    str(icons_path / f"{menu_icons[item]}-active.svg"),
                    QSize(),
                    QIcon.Mode.Normal,
                    QIcon.State.On
                )

                button.setIcon(icon)
                button.setIconSize(QSize(18, 18))
                button.setFixedHeight(40)
                button.setAccessibleName(item)
                button.setCheckable(True)

                self.button_group.addButton(button, index)

                button.clicked.connect(
                    lambda checked=False, i=index:
                    self.pages.setCurrentIndex(i)
                )

                sidebar_layout.addWidget(button)

                if index == 0:
                    button.setChecked(True)

        sidebar_layout.addStretch()

        sidebar.setStyleSheet("""
            QWidget#sidebar {
                background-color: rgba(8, 9, 15, 150);
                border-right: 1px solid rgba(255, 255, 255, 20);
            }

            QLabel#logo {
                color: #F4F4F5;
                font-size: 22px;
                font-weight: bold;
                padding: 0px 10px;
            }

            QLabel#category {
                color: #85859B;
                font-size: 10px;
                font-weight: bold;
                padding: 14px 0px 4px 16px;
            }

            QPushButton {
                background-color: transparent;
                color: #B1B1C4;
                border: none;
                border-left: 3px solid transparent;
                border-radius: 7px;
                text-align: left;
                padding: 0px 13px;
                font-size: 14px;
                font-weight: 500;
            }

            QPushButton:hover {
                background-color: rgba(139, 92, 246, 30);
                color: #FFFFFF;
            }

            QPushButton:checked {
                background-color: rgba(139, 92, 246, 65);
                color: #D8B4FE;
                border-left: 3px solid #A78BFA;
            }
        """)
        return menu_items

    def _setup_pages(self, main_layout, menu_items):
        self.pages = QStackedWidget()
        self.pages.setStyleSheet("background: transparent;")

        for item in menu_items:

            if item == "Overview":
                self.dashboard = Dashboard()
                self.add_scrollable_page(self.dashboard)

            elif item == "Hardware":
                self.hardware = Hardware()
                self.pages.addWidget(self.hardware)

            elif item == "Processes":
                self.processes = Processes()
                self.pages.addWidget(self.processes)

            elif item == "Cleaner":
                self.cleaner = Cleaner()
                self.cleaner_page = self.add_scrollable_page(self.cleaner)

            elif item == "Performance":
                self.performance = Performance()
                self.performance_page = self.add_scrollable_page(self.performance)

            elif item == "Gaming":
                self.gaming = Gaming()
                self.add_scrollable_page(self.gaming)

            elif item == "Network":
                self.network = Network()
                self.add_scrollable_page(self.network)

            elif item == "Startup":
                self.startup = Startup()
                self.startup_page = self.add_scrollable_page(self.startup)

            elif item == "Restore":
                self.restore = Restore(self.open_recovery_tool)
                self.restore_page = self.add_scrollable_page(self.restore)

            elif item == "Settings":
                self.settings_page = Settings()
                self.add_scrollable_page(self.settings_page)

            else:
                page = QWidget()
                page_layout = QVBoxLayout(page)

                title = QLabel(item)
                title.setStyleSheet("""
                    color: #F4F4F5;
                    font-size: 28px;
                    font-weight: bold;
                """)

                page_layout.addWidget(title)
                page_layout.addStretch()

                self.pages.addWidget(page)

        main_layout.addWidget(self.pages, 1)
        index = menu_items.index(startup_page())
        self.pages.setCurrentIndex(index)
        self.button_group.button(index).setChecked(True)
        restore_window(self)
        available = self.screen().availableGeometry()
        if self.width() > available.width() or self.height() + 40 > available.height():
            self.resize(min(self.width(), available.width() - 16),
                        min(self.height(), available.height() - 48))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "button_group"):
            return
        icons_only = self.width() < 900
        short = self.height() < 540
        compact = self.height() < 640
        mode = (icons_only, short, compact, self.width() < 1020)
        if mode == getattr(self, "_navigation_mode", None):
            return
        self._navigation_mode = mode
        self.sidebar.setFixedWidth(74 if icons_only else 184 if self.width() < 1020 else 220)
        self.logo.setStyleSheet("font-size: 18px;" if self.width() < 1020 else "")
        self.sidebar.layout().setSpacing(2 if compact else 4)
        for label in self.sidebar.findChildren(QLabel):
            label.setVisible(not icons_only and not short)
        for button in self.button_group.buttons():
            title = button.accessibleName()
            button.setText("" if icons_only else "  " + title)
            button.setToolTip(title if icons_only else "")
            button.setFixedHeight(34 if compact else 40)


    def _setup_shutdown(self):
        self.close_timer = QTimer(self)
        self.close_timer.setInterval(100)
        self.close_timer.timeout.connect(self.check_shutdown)
        self.close_elapsed = QElapsedTimer()
        self.closing = False
        self.cancel_close = QPushButton("Cancel closing", self)
        self.cancel_close.hide()
        self.cancel_close.clicked.connect(self.cancel_shutdown)

    def add_scrollable_page(self, page):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        return scroll

    def cleaner_busy(self):
        cleaner = self.cleaner
        return (
            cleaner.cleanup_worker.plan is not None
            or any(not worker.wait(0) for worker in (
                cleaner.worker, cleaner.plan_worker, cleaner.cleanup_worker
            ))
        )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() != QEvent.Type.WindowStateChange or not hasattr(self, "dashboard"):
            return
        dashboard = self.dashboard
        if self.isMinimized():
            dashboard.timer.stop()
            dashboard.resume_timer.stop()
            dashboard.gpu_worker.stop_monitoring()
        elif dashboard.isVisible() and not getattr(self, "closing", False):
            dashboard.timer.start(monitoring_interval("overview"))
            dashboard.request_gpu_update()

    def shutdown_ready(self):
        workers = (self.dashboard.disk_worker, self.dashboard.cpu_worker, self.dashboard.gpu_worker, self.processes.worker, self.startup.worker)
        return (
            not self.cleaner_busy()
            and all(worker.wait(0) for worker in workers)
            and not self.performance.busy
            and not self.gaming.busy
            and not self.gaming.activity_busy
            and not self.gaming.metrics_busy
            and not self.gaming.session_busy
            and not self.network.busy
            and QThreadPool.globalInstance().activeThreadCount() == 0
            and QApplication.activeModalWidget() is None
        )

    def closeEvent(self, event):
        if not self.closing:
            if self.cleaner_busy():
                self.pages.setCurrentWidget(self.cleaner_page)
                self.button_group.button(self.pages.indexOf(self.cleaner_page)).setChecked(True)
                self.statusBar().showMessage(
                    "Please close again after Cleaner finishes.", 6000
                )
                event.ignore()
                return

            self.closing = True
            self.centralWidget().setEnabled(False)
            self.dashboard.timer.stop()
            self.dashboard.resume_timer.stop()
            self.processes.timer.stop()
            self.processes.icon_timer.stop()
            self.processes.scroll_idle.stop()
            self.processes.pending_snapshot = None
            self.dashboard.gpu_worker.stop_monitoring()
            self.close_elapsed.start()

        if self.shutdown_ready():
            self.close_timer.stop()
            try:
                save_window(self)
            except Exception:
                log_error()
            super().closeEvent(event)
            return

        event.ignore()
        if not self.close_timer.isActive():
            bar = self.statusBar()
            bar.setStyleSheet("QStatusBar { background: #171522; color: white; }")
            bar.addPermanentWidget(self.cancel_close)
            self.cancel_close.show()
            bar.showMessage("Waiting for background tasks to finish...")
            self.close_timer.start()

    def check_shutdown(self):
        if self.shutdown_ready():
            self.close()
        elif self.close_elapsed.elapsed() >= 15000:
            self.cancel_shutdown()
            self.statusBar().showMessage(
                "Still busy. The app stayed open. Please try closing again later.", 10000
            )

    def cancel_shutdown(self):
        if not self.closing:
            return
        self.close_timer.stop()
        self.closing = False
        self.statusBar().removeWidget(self.cancel_close)
        self.statusBar().clearMessage()
        self.centralWidget().setEnabled(True)
        if self.dashboard.isVisible():
            self.dashboard.timer.start()
            self.dashboard.request_gpu_update()
        elif self.processes.isVisible():
            self.processes.timer.start(monitoring_interval("processes"))
            self.processes.resume_updates()
            self.processes.update_processes()

    def open_recovery_tool(self, target, action):
        from PySide6.QtWidgets import QMessageBox
        if action == "Startup History":
            self.startup.open_startup_history()
        elif action == "Service History":
            from ui.service_dialog import HistoryDialog
            dialog = HistoryDialog(self.performance)
            dialog.exec()
            dialog.deleteLater()
        elif action == "Open History":
            self.cleaner.open_cleanup_history()
        elif action == "Restore Previous":
            page = self.performance
            if page.busy or not page.restore.isEnabled():
                QMessageBox.information(self, "Restore Previous", "No verified previous plan is available. Refresh Performance first.")
                return
            # Reuse the original confirmation and validated restore path.
            self.pages.setCurrentWidget(self.performance_page)
            self.button_group.button(self.pages.indexOf(self.performance_page)).setChecked(True)
            page.restore.click()
