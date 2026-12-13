import re
from math import isfinite
from pathlib import Path
from time import monotonic

import psutil
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from core.preferences import monitoring_interval
from core.workers.cpu_worker import CPUWorker
from core.workers.gpu_worker import GPUWorker
from ui.performance_graph import PerformanceGraph


class CpuDetails(QLabel):
    """Keep all four readings on one line, abbreviating only on narrow cards."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        cores = psutil.cpu_count(logical=False)
        threads = psutil.cpu_count(logical=True)
        core_text = "Core" if cores == 1 else "Cores"
        thread_text = "Thread" if threads == 1 else "Threads"
        self.topology = f"{cores or '--'} {core_text}  |  {threads or '--'} {thread_text}"
        self.short_topology = f"{cores or '--'}C / {threads or '--'}T"
        self.set_readings("-- GHz", "-- °C")

    def set_readings(self, clock, temperature):
        self.clock = clock
        self.temperature = temperature
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        tail = f"{self.clock}  |  {self.temperature}"
        full = f"{self.topology}  |  {tail}"
        short = f"{self.short_topology}  |  {tail}"
        compact = f"{self.short_topology} | {self.clock} | {self.temperature}".replace(" GHz", "GHz").replace(" °C", "°C")
        for text in (full, short, compact):
            if self.fontMetrics().horizontalAdvance(text) <= self.contentsRect().width():
                break
        self.setText(text)


class DiskWorker(QThread):
    ready = Signal(object)

    def run(self):
        results = {}
        for mount in self.mounts:
            try:
                results[mount] = psutil.disk_usage(mount)
            except OSError:
                results[mount] = None
        self.ready.emit(results)


class GpuSelector(QComboBox):
    """Fit the selected model while keeping full names in the menu."""

    def initStyleOption(self, option):
        super().initStyleOption(option)
        full = option.currentText
        if not full:
            return
        field = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option,
            QStyle.SubControl.SC_ComboBoxEditField, self
        )
        width = max(0, field.width() - 10)
        metrics = self.fontMetrics()
        if metrics.horizontalAdvance(full) <= width:
            return
        model = re.sub(r"^GPU \d+:\s*", "", full)
        model = re.sub(r"^(?:NVIDIA\s+(?:GeForce\s+)?|AMD\s+|Intel(?:\(R\))?\s+)",
                       "", model, flags=re.IGNORECASE)
        option.currentText = metrics.elidedText(model, Qt.TextElideMode.ElideMiddle, width)


class Dashboard(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        self._build_header(layout)
        self._build_resource_cards(layout)
        self._build_storage_cards(layout)
        self._build_activity_graph(layout)
        self._setup_monitoring()

    def _build_header(self, layout):
        # Page header
        category = QLabel("DASHBOARD")
        category.setStyleSheet("""
            color: #A78BFA;
            font-size: 11px;
            font-weight: bold;
        """)

        title = QLabel("System Overview")
        title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 30px;
            font-weight: bold;
        """)

        subtitle = QLabel(
            "Monitor your system performance in real time."
        )

        subtitle.setStyleSheet("""
            color: #9898AC;
            font-size: 14px;
        """)

        layout.addWidget(category)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        layout.addSpacing(20)

    def _build_resource_cards(self, layout):
        # Monitoring cards
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(12)

        self.cpu_card = self.create_card("CPU Usage", "#A78BFA")
        self.ram_card = self.create_card("Memory", "#60A5FA")
        self.gpu_card = self.create_card("GPU Usage", "#A78BFA")
        # Match the GPU selector height so the three value rows share a baseline.
        header_height = self.gpu_selector.sizeHint().height()
        for card in (self.cpu_card, self.ram_card):
            card.findChild(QLabel, "cardTitle").setMinimumHeight(header_height)
        self.ram_details = self.ram_card.findChild(QLabel, "details")
        self.gpu_details = self.gpu_card.findChild(QLabel, "details")

        cards_layout.addWidget(self.cpu_card)
        cards_layout.addWidget(self.ram_card)
        cards_layout.addWidget(self.gpu_card)

        layout.addLayout(cards_layout)

        # Storage cards
        self.disk_cards = {}

    def _build_storage_cards(self, layout):
        storage_layout = QGridLayout()
        storage_layout.setSpacing(15)

        for disk in psutil.disk_partitions():

            if "fixed" not in disk.opts:
                continue

            drive = disk.device.rstrip("\\")

            card = self.create_card(
                f"Drive {drive}",
                "#60A5FA"
            )

            index = len(self.disk_cards)

            storage_layout.addWidget(
                card,
                index // 3,
                index % 3
            )

            self.disk_cards[disk.mountpoint] = card

        layout.addLayout(storage_layout)

    def _build_activity_graph(self, layout):
        # Graph container
        graph_card = QFrame()
        graph_card.setObjectName("graphCard")

        graph_card.setStyleSheet("""
            QFrame#graphCard {
                background-color: rgba(20, 20, 32, 185);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 12px;
            }

            QPushButton {
                background-color: transparent;
                color: #A1A1B5;
                border: none;
                border-radius: 6px;
                padding: 6px 16px;
            }

            QPushButton:hover {
                background-color: #302044;
            }

            QPushButton:checked {
                background-color: #7C3AED;
                color: white;
            }
        """)

        graph_layout = QVBoxLayout(graph_card)
        graph_layout.setContentsMargins(14, 12, 14, 12)

        graph_header = QHBoxLayout()

        graph_title = QLabel("System Activity")
        graph_title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 17px;
            font-weight: bold;
        """)

        graph_header.addWidget(graph_title)
        graph_header.addStretch()

        self.graph = PerformanceGraph()

        self.graph_buttons = QButtonGroup(self)
        self.graph_buttons.setExclusive(True)

        for metric in ["CPU", "RAM", "GPU"]:
            button = QPushButton(metric)
            button.setCheckable(True)

            if metric == "CPU":
                button.setChecked(True)

            button.clicked.connect(
                lambda checked=False, m=metric:
                self.graph.set_metric(m)
            )

            self.graph_buttons.addButton(button)
            graph_header.addWidget(button)

        graph_layout.addLayout(graph_header)
        graph_layout.addWidget(self.graph)
        self.graph.setMinimumHeight(160)

        layout.addWidget(graph_card, 1)

    def _setup_monitoring(self):
        psutil.cpu_percent(interval=None)

        # Start automatic monitoring
        self.timer = QTimer(self)
        self.timer.setInterval(monitoring_interval("overview"))
        self.timer.timeout.connect(self.update_metrics)

        self.gpu_data = {}
        self.gpu_usage = None
        self.gpu_updated_at = 0.0

        self.disk_worker = DiskWorker(self)
        self.disk_worker.mounts = tuple(self.disk_cards)
        self.disk_worker.ready.connect(self.display_disks)
        self.next_disk_update = 0
        self.cpu_worker = CPUWorker(self)
        self.cpu_worker.sample.connect(self.display_cpu_metrics)
        self.gpu_worker = GPUWorker(self)

        self.gpu_worker.data_ready.connect(
            self.update_gpu_data
        )

        self.gpu_worker.error.connect(
            self.gpu_error
        )

        self.resume_timer = QTimer(self)
        self.resume_timer.setSingleShot(True)
        self.resume_timer.setInterval(160)
        self.resume_timer.timeout.connect(self.update_metrics)
        self.first_visit = True

        self.gpu_selector.currentIndexChanged.connect(
            self.change_gpu
        )

    def create_card(self, name, color):

        card = QFrame()
        card.setObjectName("card")
        card.setMinimumHeight(140)

        card.setStyleSheet("""
            QFrame#card {
                background-color: rgba(20, 20, 32, 185);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 12px;
            }
        """)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        icons = {
            "CPU Usage": "cpu",
            "Memory": "memory-stick",
            "GPU Usage": "gpu"
        }

        icon_name = icons.get(name, "hard-drive")

        icons_path = Path(__file__).resolve().parent.parent / "assets" / "icons"

        icon = QIcon(str(icons_path / f"{icon_name}-active.svg"))

        icon_label = QLabel()
        icon_label.setPixmap(icon.pixmap(22, 22))
        icon_label.setFixedSize(22, 22)

        label = QLabel(name)
        label.setObjectName("cardTitle")
        label.setStyleSheet("""
            color: #A1A1B5;
            font-size: 14px;
        """)

        value = QLabel("--%")
        value.setObjectName("value")
        value.setStyleSheet("""
            color: #F4F4F5;
            font-size: 30px;
            font-weight: bold;
        """)

        progress = QProgressBar()
        progress.setObjectName("progress")
        progress.setRange(0, 100)
        progress.setValue(0)
        progress.setTextVisible(False)
        progress.setFixedHeight(6)

        progress.setStyleSheet(f"""
            QProgressBar {{
                background-color: #303044;
                border: none;
                border-radius: 3px;
            }}

            QProgressBar::chunk {{
                background-color: {color};
                border-radius: 3px;
            }}
        """)

        if name == "CPU Usage":
            self.cpu_details = CpuDetails()
            details = self.cpu_details
        else:
            details = QLabel("--")
        details.setObjectName("details")
        details.setStyleSheet("""
            color: #A1A1B5;
            font-size: 13px;
        """)

        layout.setSpacing(6)

        header = QHBoxLayout()
        if name == "GPU Usage":

            self.gpu_selector = GpuSelector()
            self.gpu_selector.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

            self.gpu_selector.addItem("GPU Usage")

            self.gpu_selector.setMinimumWidth(0)

            self.gpu_selector.setStyleSheet("""
                QComboBox {
                    background-color: transparent;
                    color: #C4B5FD;
                    border: none;
                    font-size: 13px;
                    padding: 3px;
                }

                QComboBox:hover {
                    background-color: #302044;
                    border-radius: 5px;
                }

                QComboBox QAbstractItemView {
                    background-color: #211D33;
                    color: #F4F4F5;
                    selection-background-color: #7C3AED;
                    border: 1px solid #363348;
                    outline: none;
                }
            """)

            header.addWidget(self.gpu_selector, 1)

        else:
            header.addWidget(label)
            header.addStretch()

        header.addWidget(icon_label)

        layout.addLayout(header)

        if name in ("CPU Usage", "GPU Usage"):
            power = QLabel()
            power.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            power.setStyleSheet("color: #A1A1B5; font-size: 13px;")
            if name == "CPU Usage":
                card.setMinimumWidth(198)
                power.setMinimumWidth(power.fontMetrics().horizontalAdvance("123.4 W") + 2)
                self.cpu_power = power
                power.setText("-- W")
            else:
                self.gpu_power = power
            value_layout = QHBoxLayout()
            value_layout.addWidget(value)
            value_layout.addStretch()
            value_layout.addWidget(power)
            layout.addLayout(value_layout)
        else:
            layout.addWidget(value)

        layout.addWidget(progress)
        layout.addWidget(details)

        return card

    def update_card(self, card, percentage):

        value = card.findChild(QLabel, "value")
        progress = card.findChild(QProgressBar, "progress")

        value.setText(f"{percentage:.1f}%")
        progress.setValue(round(percentage))

    def request_gpu_update(self):

        if self.isVisible() and not self.window().isMinimized():
            self.gpu_worker.start_monitoring()

    @staticmethod
    def valid_gpu_samples(samples):
        # Keep usable adapters even if a driver returns an incomplete reading.
        cards = {}
        for raw in samples or ():
            if not isinstance(raw, dict):
                continue
            key = raw.get("id")
            if not isinstance(key, (str, int)) or not raw.get("name"):
                continue
            card = dict(raw)
            card.setdefault("manufacturer", "Unknown")
            for field in ("usage", "power", "temperature", "vram_used", "vram_total", "shared_used"):
                value = card.get(field)
                if (type(value) not in (int, float) or not isfinite(value) or (field != "temperature" and value < 0)
                        or (field == "usage" and value > 100)):
                    card[field] = None
            cards[key] = card
        return sorted(cards.values(), key=lambda gpu: str(gpu["id"]))

    def update_gpu_data(self, graphics_cards):
        if not self.isVisible() or getattr(self.window(), "closing", False):
            return
        graphics_cards = self.valid_gpu_samples(graphics_cards)

        current_id = self.gpu_selector.currentData()

        self.gpu_data = {
            gpu["id"]: gpu
            for gpu in graphics_cards
        }

        self.gpu_updated_at = monotonic()

        existing_ids = [
            self.gpu_selector.itemData(index)
            for index in range(self.gpu_selector.count())
        ]

        new_ids = list(self.gpu_data)

        if existing_ids != (new_ids or [None]) or (
            not new_ids and self.gpu_selector.currentText() != "GPU unavailable"
        ):

            with QSignalBlocker(self.gpu_selector):

                self.gpu_selector.clear()

                for index, gpu in enumerate(graphics_cards):

                    self.gpu_selector.addItem(
                        f"GPU {index + 1}: {gpu['name']}",
                        gpu["id"]
                    )

                selected_index = self.gpu_selector.findData(
                    current_id
                )

                if selected_index < 0:

                    selected_index = next(
                        (
                            index
                            for index, gpu in enumerate(graphics_cards)
                            if gpu["usage"] is not None
                        ),
                        0
                    )

                if graphics_cards:
                    self.gpu_selector.setCurrentIndex(
                        selected_index
                    )
                else:
                    self.gpu_selector.addItem(
                        "GPU unavailable"
                    )

        if current_id != self.gpu_selector.currentData():

            self.graph.history["GPU"].clear()

        self.display_gpu_metrics()

    def change_gpu(self, index):

        self.graph.history["GPU"].clear()

        self.display_gpu_metrics()

    def display_gpu_metrics(self):

        self.gpu_selector.setToolTip(self.gpu_selector.currentText())
        gpu_id = self.gpu_selector.currentData()

        gpu = self.gpu_data.get(gpu_id)

        if gpu is None:

            self.gpu_error("GPU data unavailable")
            return

        usage = gpu["usage"]

        self.gpu_usage = usage

        if usage is not None:

            self.update_card(self.gpu_card, usage)

        else:

            self.gpu_card.findChild(
                QLabel, "value"
            ).setText("N/A")

            self.gpu_card.findChild(
                QProgressBar, "progress"
            ).reset()

        used = gpu.get("vram_used")
        total = gpu.get("vram_total")
        temperature = gpu.get("temperature")
        power = gpu.get("power")
        if power is not None:

            self.gpu_power.setText(
                f"{power:.1f} W"
            )

        else:

            self.gpu_power.clear()

        details = []

        if temperature is not None:

            details.append(
                f"{temperature:.0f} °C"
            )

        if used is not None and total is not None and 0 < total < 10.24:
            if total < 0.01:
                details.append("VRAM capacity unavailable")
            else:
                used_text = "<0.01" if 0 < used < 0.01 else f"{used:.2f}"
                details.append(f"{used_text}/{total:.2f} MB VRAM")

        elif used is not None and total is not None and total > 0:

            details.append(
                f"{used / 1024:.2f}/"
                f"{total / 1024:.2f} GB VRAM"
            )

        elif gpu.get("shared_used") is not None:
            details.append(f"{gpu['shared_used'] / 1024:.2f} GB shared")

        if total is None or total <= 0:
            details.append("VRAM unavailable")

        if not details:

            details.append(
                "GPU details unavailable"
            )

        self.gpu_details.setText(
            "  |  ".join(details)
        )

        shared = gpu.get("shared_used")

        shared_text = (
            f"{shared / 1024:.2f} GB"
            if shared is not None
            else "N/A"
        )

        self.gpu_card.setToolTip(
            f"{gpu['name']}\n"
            f"Manufacturer: {gpu['manufacturer']}\n"
            f"Shared memory used: {shared_text}"
        )

    def gpu_error(self, error):
        self.gpu_data.clear()

        self.gpu_usage = None
        self.gpu_power.clear()

        self.gpu_card.findChild(
            QLabel, "value"
        ).setText("N/A")

        self.gpu_card.findChild(
            QProgressBar, "progress"
        ).reset()

        self.gpu_details.setText(
            "GPU data unavailable"
        )

        self.gpu_card.setToolTip(error)

    def display_cpu_metrics(self, speed, clock_source, degrees, sensor, watts, power_source):
        if not self.isVisible():
            return
        clock = f"{speed:.2f} GHz" if speed is not None else "N/A GHz"
        temperature = f"{degrees:.0f} °C" if degrees is not None else "N/A °C"
        self.cpu_details.set_readings(clock, temperature)
        self.cpu_details.setToolTip(f"{self.cpu_details.topology}\n{clock_source}\n{sensor}")
        self.cpu_power.setText(f"{watts:.1f} W" if watts is not None else "N/A W")
        self.cpu_power.setToolTip(power_source)

    def update_metrics(self):
        if (not self.isVisible() or self.window().isMinimized()
                or getattr(self.window(), "closing", False)):
            return
        self.request_gpu_update()
        if not self.cpu_worker.isRunning():
            self.cpu_worker.start()


        # CPU usage
        cpu_usage = psutil.cpu_percent(interval=None)

        # Memory usage
        ram = psutil.virtual_memory()
        ram_usage = ram.percent

        ram_total = ram.total / (1024 ** 3)
        ram_used = (ram.total - ram.available) / (1024 ** 3)

        self.ram_details.setText(
            f"{ram_used:.1f} / {ram_total:.1f} GB"
        )

        if monotonic() >= self.next_disk_update and not self.disk_worker.isRunning():
            self.next_disk_update = monotonic() + 10
            self.disk_worker.start()

        # Update dashboard cards
        self.update_card(self.cpu_card, cpu_usage)
        self.update_card(self.ram_card, ram_usage)

        if monotonic() - self.gpu_updated_at > 6:

            self.gpu_error("Waiting for GPU data")

        gpu_usage = self.gpu_usage

        self.graph.update_data(
            cpu_usage,
            ram_usage,
            gpu_usage
        )

    def display_disks(self, results):
        for mountpoint, card in self.disk_cards.items():

            details = card.findChild(QLabel, "details")

            disk = results.get(mountpoint)
            if disk is not None:

                free = disk.free / (1000 ** 3)
                total = disk.total / (1000 ** 3)

                self.update_card(card, disk.percent)

                details.setText(
                    f"{free:.1f} GB free of {total:.1f} GB"
                )

                if disk.percent >= 90:
                    color = "#EF4444"

                elif disk.percent >= 80:
                    color = "#F59E0B"

                else:
                    color = "#60A5FA"

                progress = card.findChild(
                    QProgressBar, "progress"
                )

                if progress.property("barColor") == color:
                    continue
                progress.setProperty("barColor", color)
                progress.setStyleSheet(f"""
                    QProgressBar {{
                        background-color: #303044;
                        border: none;
                        border-radius: 3px;
                    }}

                    QProgressBar::chunk {{
                        background-color: {color};
                        border-radius: 3px;
                    }}
                """)

            else:
                card.findChild(QLabel, "value").setText("N/A")
                card.findChild(QProgressBar, "progress").reset()
                details.setText("Drive unavailable")

    def showEvent(self, event):

        super().showEvent(event)

        psutil.cpu_percent(interval=None)

        self.gpu_usage = None
        self.gpu_updated_at = 0.0

        self.timer.start(monitoring_interval("overview"))
        # Render the first visit immediately. Skip worker startup on brief revisits.
        if self.first_visit:
            self.first_visit = False
            self.update_metrics()
        else:
            self.resume_timer.start()

    def hideEvent(self, event):

        self.timer.stop()
        self.resume_timer.stop()

        self.gpu_worker.stop_monitoring()

        super().hideEvent(event)
