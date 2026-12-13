from pathlib import Path
from PySide6.QtGui import QIcon, QTransform
import subprocess
from html import escape

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.gpu_monitor import get_all_gpu_specs
from core.system_info import (
    get_memory_specs,
    get_motherboard_specs,
    get_os_specs,
    get_processor_specs,
    get_storage_specs,
)


class HardwareSignals(QObject):

    finished = Signal(dict)
    error = Signal(str)


class HardwareWorker(QRunnable):

    def __init__(self, component):
        super().__init__()

        self.component = component
        self.signals = HardwareSignals()

    def run(self):

        try:
            if self.component == "Memory":
                data = get_memory_specs()

            elif self.component == "Graphics":
                data = get_all_gpu_specs()

            else:
                data = get_storage_specs()

            self.signals.finished.emit(data)

        except subprocess.CalledProcessError as error:
            self.signals.error.emit((error.stderr or str(error)).strip())
        except Exception as error:
            log_error()
            self.signals.error.emit(str(error))


class ComponentDetails(QWidget):

    def __init__(self, component):
        super().__init__()

        self.component = component
        self.data = None
        self.loading = False
        self.columns = 0
        self.cards = []

        layout = QVBoxLayout(self)
        layout.setSizeConstraints(
            QLayout.SizeConstraint.SetNoConstraint,
            QLayout.SizeConstraint.SetDefaultConstraint
        )
        layout.setContentsMargins(10, 5, 10, 15)
        layout.setSpacing(15)

        self.summary = QLabel()

        self.summary.setStyleSheet("""
            color: #F4F4F5;
            font-size: 14px;
            padding: 8px;
        """)

        layout.addWidget(self.summary)

        self.grid = QGridLayout()
        self.grid.setSpacing(14)

        layout.addLayout(self.grid)

    def reload_details(self):

        if self.loading:
            return

        self.data = None

        self.load_details()

    def load_details(self):

        if self.data is not None or self.loading:
            return

        self.loading = True

        self.summary.setText(
            f"Loading {self.component.lower()} information..."
        )

        worker = HardwareWorker(self.component)

        worker.signals.finished.connect(self.display_details)
        worker.signals.error.connect(self.loading_error)

        QThreadPool.globalInstance().start(worker)

    @Slot(str)
    def loading_error(self, error):

        self.loading = False
        self.display_details({"total": None, "count": 0, "modules": []})
        self.data = None
        self.summary.setText("Unable to load hardware information.")
        self.summary.setToolTip(error)

    @Slot(dict)
    def display_details(self, data):

        self.loading = False

        for card in self.cards:

            self.grid.removeWidget(card)

            card.hide()
            card.deleteLater()

        self.cards.clear()
        self.columns = 0

        self.data = data
        self.summary.setToolTip("")

        total = self.data["total"]
        count = self.data["count"]

        if self.component == "Graphics":
            self.summary.setText(f"Detected Graphics Adapters: {count}")
        elif not count:
            self.summary.setText(f"{self.component} information unavailable. Try refreshing.")
            self.data = None
            return
        else:
            memory = self.component == "Memory"
            unit = "GB"
            label = "Total Installed Memory" if memory else "Total Storage"
            devices = "Detected Modules" if memory else "Detected Drives"
            if total is None:
                known = data.get("known_total", 0)
                amount = f"{known:,.2f} {unit} known (partial)" if known else "Unknown"
            else:
                amount = f"{total:,.2f}".rstrip("0").rstrip(".") + " " + unit
            self.summary.setText(f"{label}: {amount}     |     {devices}: {count}")
            self.summary.setWordWrap(True)

        for index, module in enumerate(self.data["modules"]):

            card = QFrame()
            card.setObjectName("memoryCard")

            card.setStyleSheet("""
                QFrame#memoryCard {
                    background-color: rgba(35, 31, 52, 170);
                    border: 1px solid rgba(167, 139, 250, 35);
                    border-radius: 12px;
                }
            """)

            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(20, 18, 20, 18)
            card_layout.setSpacing(12)

            if self.component == "Memory":
                title = QLabel(f"MODULE {index + 1}")

            elif self.component == "Graphics":
                title = QLabel(f"GPU {index + 1}")

            else:
                title = QLabel(f"DISK {module['Disk Number']}")

            title.setStyleSheet("""
                color: #A78BFA;
                font-size: 14px;
                font-weight: bold;
                padding: 0px;
                background: transparent;
            """)

            card_layout.addWidget(title)

            specs_layout = QGridLayout()
            specs_layout.setHorizontalSpacing(18)
            specs_layout.setVerticalSpacing(14)

            for row, (key, value) in enumerate(module.items()):
                if key == "Disk Number":
                    continue

                label = QLabel(key)

                label.setStyleSheet("""
                    color: # A1A1B5;
                    font-size: 13px;
                    padding: 0px;
                    background: transparent;
                """.replace("# A1A1B5", "#A1A1B5"))

                data = QLabel(str(value))
                data.setWordWrap(True)

                data.setStyleSheet("""
                    color: #F4F4F5;
                    font-size: 13px;
                    padding: 0px;
                    background: transparent;
                """)

                specs_layout.addWidget(label, row, 0)
                specs_layout.addWidget(data, row, 1)

            specs_layout.setColumnStretch(1, 1)

            card_layout.addLayout(specs_layout)
            card_layout.addStretch()

            self.cards.append(card)

        self.refresh_layout()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_layout()

    def refresh_layout(self):

        if not self.cards:
            return

        width = self.width()

        if width >= 1360:
            columns = 4

        elif width >= 1020 and self.component == "Storage":
            columns = 3

        elif width >= 680:
            columns = 2

        else:
            columns = 1

        columns = min(columns, len(self.cards))

        if columns == self.columns:
            return

        self.columns = columns

        for card in self.cards:
            self.grid.removeWidget(card)

        for column in range(4):
            self.grid.setColumnStretch(
                column, 1 if column < columns else 0
            )

        for index, card in enumerate(self.cards):

            self.grid.addWidget(
                card,
                index // columns,
                index % columns
            )


class Hardware(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 30, 35, 30)
        layout.setSpacing(12)

        # Page header
        category = QLabel("SYSTEM INFORMATION")
        category.setStyleSheet("""
            color: #A78BFA;
            font-size: 11px;
            font-weight: bold;
        """)

        title = QLabel("Hardware")
        title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 30px;
            font-weight: bold;
        """)

        subtitle = QLabel(
            "Explore your computer's hardware and system specifications."
        )

        subtitle.setStyleSheet("""
            color: #9898AC;
            font-size: 14px;
        """)

        header = QHBoxLayout()

        header.addWidget(title)
        header.addStretch()

        self.refresh_button = QPushButton(
            "Refresh Hardware"
        )

        self.refresh_button.setFixedHeight(40)

        self.refresh_button.setStyleSheet("""
            QPushButton {
                background-color: #7C3AED;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 10px 18px;
                font-size: 13px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #8B5CF6;
            }

            QPushButton:pressed {
                background-color: #6D28D9;
            }
        """)

        self.refresh_button.clicked.connect(
            self.refresh_hardware
        )

        header.addWidget(self.refresh_button)

        layout.addWidget(category)
        layout.addLayout(header)
        layout.addWidget(subtitle)
        layout.addSpacing(20)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()

        self.cards_layout = QVBoxLayout(container)
        self.cards_layout.setContentsMargins(0, 0, 8, 0)
        self.cards_layout.setSpacing(12)
        self.component_details = {}
        self.static_details = {}
        self.loaded_static = set()

        # Hardware categories
        components = [
            "Processor",
            "Graphics",
            "Memory",
            "Storage",
            "Motherboard",
            "Operating System"
        ]

        for component in components:
            card = self.create_card(component)
            self.cards_layout.addWidget(card)

        self.cards_layout.addStretch()

        scroll.setWidget(container)
        layout.addWidget(scroll)

    def create_card(self, name):

        card = QFrame()
        card.setObjectName("hardwareCard")

        card.setStyleSheet("""
            QFrame#hardwareCard {
                background-color: rgba(20, 20, 32, 185);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 12px;
            }

            QPushButton {
                background-color: transparent;
                color: #F4F4F5;
                border: none;
                text-align: left;
                font-size: 16px;
                font-weight: bold;
                padding: 10px;
            }

            QPushButton:hover {
                color: #C4B5FD;
            }

            QPushButton:checked {
                color: #A78BFA;
            }
        """)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 8, 12, 8)

        button = QPushButton("  " + name)
        button.setCheckable(True)
        arrow = QIcon(str(Path(__file__).resolve().parents[1] / "assets/icons/chevron-down.svg"))
        collapsed = QIcon(arrow.pixmap(32, 32).transformed(QTransform().rotate(-90)))
        button.setIcon(collapsed)

        if name in ("Memory", "Storage", "Graphics"):
            details = ComponentDetails(name)

            self.component_details[name] = details

        else:
            details = QLabel()
            self.static_details[name] = details

        static_loaders = {
            "Processor": get_processor_specs,
            "Motherboard": get_motherboard_specs,
            "Operating System": get_os_specs,
        }
        if name in static_loaders:
            details.setText("Expand to load hardware information.")

        if isinstance(details, QLabel):

            details.setStyleSheet("""
                color: #B4B4C8;
                font-size: 14px;
                padding: 10px;
            """)

            details.setWordWrap(True)

        details.hide()

        def toggle_details(checked):

            if checked:
                button.setIcon(arrow)

                if name in ("Memory", "Storage", "Graphics"):
                    details.load_details()
                elif name in static_loaders and name not in self.loaded_static:
                    details.setText(self.safe_load_specs(static_loaders[name]))
                    self.loaded_static.add(name)

            else:
                button.setIcon(collapsed)

            details.setVisible(checked)

        button.toggled.connect(toggle_details)

        layout.addWidget(button)
        layout.addWidget(details)

        return card

    def safe_load_specs(self, loader):

        try:
            specs = loader()

            if not specs:
                return "Hardware information unavailable."

            return self.create_table(specs)

        except Exception as error:

            log_error()
            print(
                f"Hardware error ({loader.__name__}): "
                f"{error}"
            )

            return "Unable to retrieve hardware information."

    def create_table(self, specs):

        rows = ""

        for key, value in specs.items():
            rows += f"""
                <tr>
                    <td style="color: #9898AC;" width="180">
                        {escape(str(key))}
                    </td>
                    <td style="color: #F4F4F5;">
                        {escape(str(value))}
                    </td>
                </tr>
            """

        return f"""
            <table cellspacing="10" cellpadding="3">
                {rows}
            </table>
        """

    def refresh_hardware(self):

        loaders = {
            "Processor": get_processor_specs,
            "Motherboard": get_motherboard_specs,
            "Operating System": get_os_specs
        }

        for name, loader in loaders.items():

            label = self.static_details.get(name)

            if label is not None and name in self.loaded_static:

                label.setText(
                    self.safe_load_specs(loader)
                )

        for component in self.component_details.values():

            component.reload_details()
