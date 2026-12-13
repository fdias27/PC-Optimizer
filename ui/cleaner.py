import subprocess

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.browser_cleaner import open_browser_cache_settings
from core.cleaner import format_size, summarize_selection
from core.cleanup_history import save_cleanup_history
from core.recycle_bin import empty_recycle_bin
from core.workers.cleaner_worker import CleanupPlanWorker, CleanupWorker, ScanWorker
from ui.cleaner_dialogs import (
    create_browser_details, create_cleanup_confirmation, create_recycle_bin_details,
)
from ui.cleanup_history import CleanupHistory
from ui.cleanup_report import CleanupReport
from ui.file_review import FileReview


class Cleaner(QWidget):

    def __init__(self):
        super().__init__()

        self.results = {}
        self.category_cards = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 30, 35, 30)
        layout.setSpacing(12)

        self._build_header(layout)
        self._build_overview(layout)
        self._build_categories(layout)
        self._apply_styles()
        self._setup_workers()

    def _build_header(self, layout):
        # Page header
        category = QLabel("SYSTEM OPTIMIZATION")
        category.setStyleSheet("""
            color: #A78BFA;
            font-size: 11px;
            font-weight: bold;
        """)

        title = QLabel("Cleaner")
        title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 30px;
            font-weight: bold;
        """)

        subtitle = QLabel(
            "Free up storage space safely."
        )

        subtitle.setStyleSheet("""
            color: #9898AC;
            font-size: 14px;
        """)

        layout.addWidget(category)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(20)

    def _build_overview(self, layout):
        # Cleanup overview
        overview = QFrame()
        overview.setObjectName("cleanerCard")

        overview_layout = QHBoxLayout(overview)
        overview_layout.setContentsMargins(25, 25, 25, 25)

        info_layout = QVBoxLayout()

        size_title = QLabel("Selected cleanup candidates")
        size_title.setStyleSheet("""
            color: #A1A1B5;
            font-size: 14px;
        """)

        self.total_size = QLabel("--")
        self.total_size.setStyleSheet("""
            color: #F4F4F5;
            font-size: 36px;
            font-weight: bold;
        """)

        self.scan_status = QLabel("Ready to scan your system.")

        self.scan_status.setStyleSheet("""
            color: #9898AC;
            font-size: 13px;
        """)

        info_layout.addWidget(size_title)
        info_layout.addWidget(self.total_size)
        info_layout.addWidget(self.scan_status)

        overview_layout.addLayout(info_layout, 1)

        self.scan_button = QPushButton("Scan System")
        self.scan_button.setFixedHeight(44)
        self.scan_button.clicked.connect(self.start_scan)

        self.history_button = QPushButton("History")

        self.history_button.setFixedHeight(44)

        self.history_button.setStyleSheet("""
            QPushButton {
                background-color: #252039;
                color: #C4B5FD;
                border: 1px solid #493563;
                border-radius: 8px;
                padding: 10px 18px;
            }

            QPushButton:hover {
                background-color: #35294B;
                border-color: #A78BFA;
            }
        """)

        self.history_button.clicked.connect(
            self.open_cleanup_history
        )

        overview_layout.addWidget(self.history_button)

        overview_layout.addWidget(self.scan_button)

        layout.addWidget(overview)

        # Loading indicator
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()

        layout.addWidget(self.progress)

    def _build_categories(self, layout):
        section_title = QLabel("Cleanup Categories")

        section_title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 17px;
            font-weight: bold;
        """)

        layout.addSpacing(10)
        layout.addWidget(section_title)

        categories_scroll = QScrollArea()

        categories_scroll.setWidgetResizable(True)
        categories_scroll.setFrameShape(
            QFrame.Shape.NoFrame
        )

        categories_scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }

            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                margin: 0px;
            }

            QScrollBar::handle:vertical {
                background: #45405C;
                min-height: 35px;
                border-radius: 5px;
            }

            QScrollBar::handle:vertical:hover {
                background: #8B5CF6;
            }

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0px;
            }

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background: transparent;
            }
        """)

        categories_container = QWidget()

        categories_container.setStyleSheet(
            "background: transparent;"
        )

        categories_layout = QVBoxLayout(
            categories_container
        )

        categories_layout.setContentsMargins(
            0, 0, 5, 0
        )

        categories_layout.setSpacing(12)

        categories = {

            "Temporary Files":
                "Temporary files created by applications.",

            "Windows Temp":
                "Temporary files created by Windows.",

            "Application Crash Dumps":
                "Diagnostic files created after application crashes.",

            "Thumbnail Cache":
                "Cached image and video thumbnails.",

            "DirectX Shader Cache":
                "Cached shaders managed by Windows.",

            "Browser Cache":
                "Cached website resources from installed browsers.",

            "Windows Error Reports":
                "Archived Windows diagnostic reports.",

            "Recycle Bin":
                "Deleted items managed by Windows."
        }

        for name, description in categories.items():

            card = self.create_category(
                name,
                description
            )

            categories_layout.addWidget(card)

        categories_layout.addStretch()

        categories_scroll.setWidget(
            categories_container
        )

        layout.addWidget(categories_scroll, 1)

        self.clean_button = QPushButton("Clean Selected")
        self.clean_button.setEnabled(False)
        self.clean_button.setFixedHeight(44)
        self.clean_button.clicked.connect(
            self.start_cleanup
        )

        layout.addSpacing(12)
        layout.addWidget(self.clean_button)
        layout.addStretch()

    def _apply_styles(self):
        self.setStyleSheet("""
            QFrame#cleanerCard,
            QFrame#categoryCard {
                background-color: rgba(20, 20, 32, 185);
                border: 1px solid #363348;
                border-radius: 12px;
            }

            QPushButton {
                background-color: #7C3AED;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 10px 24px;
                font-size: 14px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #8B5CF6;
            }

            QPushButton:disabled {
                background-color: #292638;
                color: #77778F;
            }

            QCheckBox {
                spacing: 8px;
                color: #F4F4F5;
                font-size: 15px;
                font-weight: bold;
            }

            QProgressBar {
                background-color: #303044;
                border: none;
                border-radius: 3px;
            }

            QProgressBar::chunk {
                background-color: #A78BFA;
                border-radius: 3px;
            }
        """)

    def _setup_workers(self):
        # Scan worker
        self.worker = ScanWorker(self)

        self.worker.results_ready.connect(
            self.display_results
        )

        self.worker.error.connect(
            self.scan_error
        )

        self.worker.finished.connect(
            self.scan_finished
        )

        self.cleanup_plan = None

        self.plan_worker = CleanupPlanWorker(self)

        self.plan_worker.results_ready.connect(
            self.store_cleanup_plan
        )

        self.plan_worker.error.connect(
            self.scan_error
        )

        self.plan_worker.finished.connect(
            self.plan_finished
        )

        self.last_cleanup_report = None
        self.cleanup_error_message = None

        self.cleanup_worker = CleanupWorker(self)

        self.cleanup_worker.results_ready.connect(
            self.store_cleanup_report
        )

        self.cleanup_worker.progress_changed.connect(
            self.update_cleanup_progress
        )

        self.cleanup_worker.error.connect(
            self.cleanup_failed
        )

        self.cleanup_worker.finished.connect(
            self.cleanup_finished
        )

    def create_category(self, name, description):

        card = QFrame()
        card.setObjectName("categoryCard")
        card.setMinimumHeight(95)

        layout = QHBoxLayout(card)
        layout.setContentsMargins(20, 15, 20, 15)

        info = QVBoxLayout()

        checkbox = QCheckBox(name)
        checkbox.setEnabled(False)

        checkbox.toggled.connect(
            self.update_selected_size
        )

        details = QLabel(description)

        details.setStyleSheet("""
            color: #9898AC;
            font-size: 13px;
        """)

        size = QLabel("--")

        size.setStyleSheet("""
            color: #C4B5FD;
            font-size: 18px;
            font-weight: bold;
        """)

        info.addWidget(checkbox)
        info.addWidget(details)

        layout.addLayout(info, 1)
        layout.addWidget(size)
        review_button = QPushButton("Review Files")
        if name == "Browser Cache":
            review_button.setText("Browser Details")
        if name == "Recycle Bin":
            review_button.setText("Drive Details")
        review_button.setEnabled(False)

        review_button.setStyleSheet("""
            QPushButton {
                background-color: #252039;
                color: #C4B5FD;
                border: 1px solid #493563;
                border-radius: 7px;
                padding: 8px 14px;
                font-size: 12px;
            }

            QPushButton:hover {
                border-color: #A78BFA;
            }

            QPushButton:disabled {
                background-color: #252239;
                color: #77778F;
            }
        """)

        review_button.clicked.connect(
            lambda checked=False, n=name:
            self.review_files(n)
        )

        layout.addWidget(review_button)
        if name == "DirectX Shader Cache":

            windows_button = QPushButton(
                "Windows Cleanup"
            )

            windows_button.setStyleSheet(
                review_button.styleSheet()
            )

            windows_button.clicked.connect(
                self.open_windows_cleanup
            )

            layout.addWidget(windows_button)

        self.category_cards[name] = {
            "checkbox": checkbox,
            "details": details,
            "size": size,
            "review": review_button
        }

        return card

    def start_scan(self):

        if self.worker.isRunning():
            return

        self.results = {}

        self.scan_button.setEnabled(False)
        self.scan_button.setText("Scanning...")

        self.total_size.setText("--")
        self.scan_status.setText(
            "Analyzing temporary files..."
        )

        for card in self.category_cards.values():

            card["checkbox"].setChecked(False)
            card["checkbox"].setEnabled(False)
            card["size"].setText("--")
            card["details"].setText("Scanning...")
            card["review"].setEnabled(False)

        self.progress.show()

        self.worker.start()

    def display_results(self, results):

        self.results = results

        for name, card in self.category_cards.items():

            data = results.get(name)

            if data is None:
                card["details"].setText("Category unavailable")
                card["details"].setToolTip("")
                card["size"].setText("N/A")
                card["checkbox"].setChecked(False)
                card["checkbox"].setEnabled(False)
                card["review"].setEnabled(False)
                continue

            if name == "Recycle Bin":
                card["checkbox"].setChecked(False)
                card["checkbox"].setEnabled(False)
                card["review"].setEnabled(True)
                continue

            available = data["available"]
            size = data["size"]
            files = data["files"]
            skipped = data["skipped"]

            card["size"].setText(
                format_size(size)
            )

            can_select = available and files > 0
            card["review"].setEnabled(
                can_select and bool(data.get("file_list"))
            )

            card["checkbox"].setEnabled(
                can_select
                and name not in (
                    "DirectX Shader Cache",
                    "Browser Cache"
                )
            )
            card["checkbox"].setChecked(
                can_select
                and name not in (
                    "Application Crash Dumps",
                    "Windows Error Reports",
                    "Thumbnail Cache",
                    "DirectX Shader Cache",
                    "Browser Cache"
                )
            )

            card["details"].setToolTip(data.get("error", ""))

        self.update_selected_size()

    def update_selected_size(self):

        displayed_results = {
            name: self.results[name]
            for name in self.category_cards if name in self.results
        }
        checked_categories = {
            name for name, card in self.category_cards.items()
            if card["checkbox"].isChecked()
        }
        categories, files, total = summarize_selection(displayed_results, checked_categories)

        for name, card in self.category_cards.items():

            data = self.results.get(name)

            if not data:
                continue

            if name == "Recycle Bin":

                card["size"].setText(
                    format_size(data["size"])
                    if data["available"]
                    else "N/A"
                )

                card["details"].setText(
                    f"{data['files']:,} items"
                    "  |  Managed by Windows"
                    if data["available"]
                    else "Total unavailable  |  Managed by Windows"
                )

                continue

            if name == "Browser Cache":

                browsers = data.get("browsers", {})

                profiles = sum(
                    info["profiles"]
                    for info in browsers.values()
                )

                card["size"].setText(
                    format_size(data["size"])
                )

                card["details"].setText(
                    f"{len(browsers)} browser{'s' if len(browsers) != 1 else ''} detected"
                    f"  |  {profiles} profile{'s' if profiles != 1 else ''}"
                    f"  |  {data['files']:,} file{'s' if data['files'] != 1 else ''}"
                )

                continue

            if not data["available"]:
                messages = {
                    "missing": "Folder not found on this PC",
                    "denied": "Access denied by Windows",
                    "link": "Skipped for safety: linked folder or reparse point",
                    "invalid": "Expected a folder at this location",
                    "failed": "Could not read this folder",
                }
                card["details"].setText(messages.get(data.get("reason"), "Category unavailable"))
                card["size"].setText("N/A")
                continue

            if not data["files"]:
                skipped = data["skipped"]
                card["details"].setText(
                    f"Partial scan  |  No matching files found  |  {skipped:,} skipped"
                    if skipped else "No matching files found"
                )
                card["size"].setText("N/A" if skipped else format_size(0))
                continue

            if name == "DirectX Shader Cache":

                card["size"].setText(
                    format_size(data["size"])
                )

                card["details"].setText(
                    f"{data['files']:,} file{'s' if data['files'] != 1 else ''}  |  {data['skipped']:,} skipped  |  Managed by Windows"
                )

                continue

            selected_count, selected_size = categories[name]

            card["size"].setText(
                format_size(selected_size)
            )

            if data.get("file_list"):

                card["details"].setText(
                    f"{selected_count if name in checked_categories else 0:,} of "
                    f"{data['files']:,} file{'s' if data['files'] != 1 else ''} selected"
                    f"  |  {data['skipped']:,} skipped"
                )

        self.total_size.setText(format_size(total))

        self.scan_status.setText(
            f"{files:,} file{'s' if files != 1 else ''} selected"
            "  |  No files deleted"
        )

        self.clean_button.setEnabled(
            files > 0
            and not self.worker.isRunning()
            and not self.plan_worker.isRunning()
        )

    def scan_finished(self):

        self.progress.hide()

        self.scan_button.setText("Scan System")
        self.scan_button.setEnabled(True)

        if self.results:
            self.update_selected_size()

    def scan_error(self, error):

        self.scan_status.setText("Scan failed.")
        self.scan_status.setToolTip(error)

        self.total_size.setText("--")

    def review_files(self, name):

        data = self.results.get(name)

        if name == "Recycle Bin" and data:
            self.show_recycle_bin_details(data)
            return

        if name == "Browser Cache" and data:

            self.show_browser_details(data)
            return

        if not data:
            return

        dialog = FileReview(name, data, self)
        dialog.finished.connect(dialog.deleteLater)

        if dialog.exec() == QDialog.DialogCode.Accepted:

            data["selected_paths"] = set(
                dialog.model.selected_paths
            )

            self.update_selected_size()

    def start_cleanup(self):

        if (
            self.worker.isRunning()
            or self.plan_worker.isRunning()
        ):
            return

        selected_categories = [
            name
            for name, card in self.category_cards.items()
            if card["checkbox"].isChecked()
        ]

        if not selected_categories:
            return

        self.cleanup_plan = None

        self.scan_button.setEnabled(False)
        self.clean_button.setEnabled(False)
        self.clean_button.setText("Validating files...")

        for card in self.category_cards.values():
            card["checkbox"].setEnabled(False)
            card["review"].setEnabled(False)

        self.progress.show()

        self.plan_worker.results = self.results
        self.plan_worker.categories = selected_categories
        self.plan_worker.start()

    def store_cleanup_plan(self, plan):

        self.cleanup_plan = plan

    def plan_finished(self):

        self.progress.hide()

        self.scan_button.setEnabled(True)
        self.clean_button.setText("Clean Selected")

        for name, card in self.category_cards.items():

            data = self.results.get(name, {})

            if name == "Recycle Bin":
                card["checkbox"].setEnabled(False)
                card["review"].setEnabled(bool(data))
                continue

            available = (
                data.get("available", False)
                and bool(data.get("file_list"))
            )

            card["checkbox"].setEnabled(
                available
                and name not in (
                    "DirectX Shader Cache",
                    "Browser Cache"
                )
            )
            card["review"].setEnabled(available)

        self.update_selected_size()

        if self.cleanup_plan is None:
            self.scan_status.setText("Validation failed.")
            return

        self.show_cleanup_confirmation(
            self.cleanup_plan
        )

    def show_cleanup_confirmation(self, plan):
        dialog = create_cleanup_confirmation(self, plan)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.execute_selected_cleanup(plan)

    def execute_selected_cleanup(self, plan):

        if self.cleanup_worker.isRunning():
            return

        if not plan["eligible"]:
            return

        self.last_cleanup_report = None
        self.cleanup_error_message = None

        self.scan_button.setEnabled(False)
        self.clean_button.setEnabled(False)

        self.clean_button.setText("Cleaning...")

        self.scan_status.setText(
            "Removing validated temporary files..."
        )

        for card in self.category_cards.values():

            card["checkbox"].setEnabled(False)
            card["review"].setEnabled(False)

        self.progress.setRange(
            0, len(plan["eligible"])
        )

        self.progress.setValue(0)
        self.progress.show()

        self.cleanup_worker.plan = plan
        self.cleanup_worker.start()

    def update_cleanup_progress(self, current, total):

        self.progress.setMaximum(total)
        self.progress.setValue(current)

        self.scan_status.setText(
            f"Processing files: {current:,} / {total:,}"
        )

    def store_cleanup_report(self, report):

        self.last_cleanup_report = report

    def cleanup_failed(self, error):

        self.cleanup_error_message = error

    def cleanup_finished(self):

        self.progress.hide()
        self.progress.setRange(0, 0)

        self.clean_button.setText("Clean Selected")

        report = self.last_cleanup_report

        if report is not None:

            try:

                save_cleanup_history(report)

            except Exception as error:

                log_error()
                QMessageBox.warning(
                    self,
                    "History Error",
                    "Cleanup finished, but the history "
                    "could not be saved.\n\n"
                    f"{error}"
                )

            self.show_cleanup_report(report)

        else:

            QMessageBox.warning(
                self,
                "Cleanup Interrupted",
                "The cleanup did not complete. "
                "Some files may already have been deleted.\n\n"
                f"{self.cleanup_error_message or 'Unknown error'}"
            )

        self.cleanup_plan = None
        self.cleanup_worker.plan = None

        self.start_scan()

    def show_cleanup_report(self, report):

        dialog = CleanupReport(report, self)
        dialog.finished.connect(dialog.deleteLater)

        dialog.exec()

    def open_cleanup_history(self):

        try:

            dialog = CleanupHistory(self)
            dialog.finished.connect(dialog.deleteLater)

            dialog.exec()

        except Exception as error:

            log_error()
            QMessageBox.warning(
                self,
                "History Error",
                f"Unable to load cleanup history.\n\n{error}"
            )

    def open_windows_cleanup(self):

        try:

            subprocess.Popen(["cleanmgr.exe"])

        except OSError as error:

            QMessageBox.warning(
                self,
                "Windows Cleanup",
                str(error)
            )

    def show_browser_details(self, data):
        create_browser_details(self, data, self.open_browser_cleanup).exec()

    def open_browser_cleanup(self, browser):

        QMessageBox.information(
            self,
            "Clear Browser Cache",
            "Select the browser profile you want to clean.\n\n"
            "Select only cached images and files.\n"
            "Leave cookies, passwords and browsing "
            "history unchecked."
        )

        try:

            open_browser_cache_settings(browser)

        except (OSError, ValueError) as error:

            QMessageBox.warning(
                self,
                "Browser Cache",
                str(error)
            )

    def show_recycle_bin_details(self, data):
        create_recycle_bin_details(
            self, data, self.open_recycle_bin, self.confirm_empty_recycle_bin
        ).exec()

    def open_recycle_bin(self):

        import os

        try:

            subprocess.Popen([
                os.path.join(
                    os.environ["SystemRoot"],
                    "explorer.exe"
                ),
                "shell:RecycleBinFolder"
            ])

        except (OSError, KeyError) as error:

            QMessageBox.warning(
                self,
                "Recycle Bin",
                str(error)
            )

    def confirm_empty_recycle_bin(self, dialog):

        answer = QMessageBox.question(
            dialog,
            "Empty Recycle Bin",
            "Permanently delete all items on all drives? "
            "This cannot be undone.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:

            status = empty_recycle_bin(
                int(dialog.winId())
            )

            if status != 0:

                QMessageBox.warning(
                    dialog,
                    "Recycle Bin",
                    "Operation cancelled or not completed "
                    f"(0x{status:08X})."
                )

        except OSError as error:

            QMessageBox.warning(
                dialog,
                "Recycle Bin",
                str(error)
            )

        finally:

            dialog.accept()
            self.start_scan()
