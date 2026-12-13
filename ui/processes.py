import os
from collections import OrderedDict

import psutil
from PySide6.QtCore import (
    QObject,
    QRectF,
    QRunnable,
    QSize,
    Qt,
    QThread,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.error_log import log_error
from core.preferences import monitoring_interval
from core.process_manager import ALLOWED_APPS, end_process, get_processes, group_processes


class ResourceDelegate(QStyledItemDelegate):

    def get_percentage(self, value):
        return 0

    def get_color(self, percentage):
        return QColor("#A78BFA")

    def paint(self, painter, option, index):

        super().paint(painter, option, index)

        value = index.data(Qt.ItemDataRole.DisplayRole)

        if not isinstance(value, (int, float)):
            return

        percentage = self.get_percentage(value)

        percentage = max(0, min(100, percentage))

        painter.save()

        painter.setPen(Qt.PenStyle.NoPen)

        x = option.rect.x() + 10
        y = option.rect.bottom() - 7

        width = max(0, option.rect.width() - 20)
        height = 3

        # Background bar
        painter.setBrush(QColor("#303044"))

        painter.drawRoundedRect(
            QRectF(x, y, width, height),
            1.5,
            1.5
        )

        # Usage bar
        painter.setBrush(self.get_color(percentage))

        painter.drawRoundedRect(
            QRectF(
                x,
                y,
                width * percentage / 100,
                height
            ),
            1.5,
            1.5
        )

        painter.restore()


class MemoryDelegate(ResourceDelegate):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.total_memory = (
            psutil.virtual_memory().total / (1024 ** 2)
        )

    def get_percentage(self, value):

        return value / self.total_memory * 100

    def get_color(self, percentage):

        return QColor("#60A5FA")

    def displayText(self, value, locale):

        if isinstance(value, (int, float)):

            if value >= 1024:
                return f"{value / 1024:.2f} GB"

            return f"{value:.1f} MB"

        return super().displayText(value, locale)


class CPUDelegate(ResourceDelegate):

    def get_percentage(self, value):

        return value

    def get_color(self, percentage):

        if percentage >= 80:
            return QColor("#EF4444")

        elif percentage >= 50:
            return QColor("#F59E0B")

        return QColor("#A78BFA")

    def displayText(self, value, locale):

        if isinstance(value, (int, float)):
            return f"{value:.1f}%"

        return super().displayText(value, locale)


class IconResults(QObject):
    ready = Signal(str, QImage)


class ReadIcon(QRunnable):
    def __init__(self, path, results):
        super().__init__()
        self.path = path
        self.results = results

    def run(self):
        import ctypes as c
        image = QImage()
        handle = c.c_void_p()
        try:
            extract = c.windll.shell32.ExtractIconExW
            extract.argtypes = [c.c_wchar_p, c.c_int, c.c_void_p, c.POINTER(c.c_void_p), c.c_uint]
            extract.restype = c.c_uint
            if extract(self.path, 0, None, c.byref(handle), 1) == 1 and handle.value:
                image = QImage.fromHICON(handle.value)
        except (OSError, ValueError, TypeError):
            pass
        finally:
            if handle.value:
                c.windll.user32.DestroyIcon(handle)
            self.results.ready.emit(self.path, image)


def prepare_rows(processes, mode):
    if mode == "Grouped":
        groups = group_processes(processes)
    else:
        groups = [
            {
                "key": f"pid:{process['pid']}",
                "name": process["name"],
                "path": process.get("path"),
                "cpu": process["cpu"],
                "memory": process["memory"],
                "count": 1,
                "processes": [process]
            }
            for process in processes
        ]
    structure = (mode, {g["key"]: (g["name"], g.get("path"),
        frozenset((r["pid"], r["created_at"], r["name"], r.get("path"))
                  for r in g["processes"])) for g in groups})
    return groups, structure


class ProcessSnapshot(list):
    """Prepare plain data in the worker. Qt items stay on the GUI thread."""

    def __init__(self, processes, mode):
        super().__init__(processes)
        self.mode = mode
        self.prepared = prepare_rows(self, mode)


class ProcessWorker(QThread):

    mode = "Grouped"
    data_ready = Signal(object)
    error = Signal(str)

    def run(self):

        try:
            processes = get_processes()
            self.data_ready.emit(ProcessSnapshot(processes, self.mode))

        except Exception as error:
            log_error()
            self.error.emit(str(error))


class Processes(QWidget):

    def __init__(self):
        self.view_mode = "Grouped"
        self.last_processes = []
        super().__init__()

        self.icon_results = IconResults(self)
        self.icon_results.ready.connect(self.icon_loaded, Qt.ConnectionType.QueuedConnection)
        self.loading_path = None
        self.structure = None
        self.icon_cache = OrderedDict()
        self.max_cached_icons = 512

        self.default_icon = self.style().standardIcon(
            QStyle.StandardPixmap.SP_FileIcon
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 30, 35, 30)
        layout.setSpacing(12)

        self._build_header(layout)
        self._build_toolbar(layout)
        self._build_actions(layout)
        self._build_process_table(layout)
        self._apply_table_styles()
        self._setup_monitoring()

    def _build_header(self, layout):
        # Page header
        category = QLabel("SYSTEM MONITOR")
        category.setStyleSheet("""
            color: #A78BFA;
            font-size: 11px;
            font-weight: bold;
        """)

        title = QLabel("Processes")
        title.setStyleSheet("""
            color: #F4F4F5;
            font-size: 30px;
            font-weight: bold;
        """)

        subtitle = QLabel(
            "Monitor running processes and resource usage."
        )

        subtitle.setStyleSheet("""
            color: #9898AC;
            font-size: 14px;
        """)

        layout.addWidget(category)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(20)

    def _build_toolbar(self, layout):
        # Search bar
        self.search = QLineEdit()

        self.search.setPlaceholderText(
            "Search by process name or PID..."
        )

        self.search.setClearButtonEnabled(True)

        self.search.setStyleSheet("""
            QLineEdit {
                background-color: #171523;
                color: #F4F4F5;
                border: 1px solid #363348;
                border-radius: 9px;
                padding: 12px 16px;
                font-size: 14px;
            }

            QLineEdit:focus {
                border: 1px solid #A78BFA;
            }
        """)

        self.search.textChanged.connect(self.filter_processes)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)

        toolbar.addWidget(self.search, 1)

        self.view_buttons = QButtonGroup(self)
        self.view_buttons.setExclusive(True)

        for mode in ["Grouped", "Individual"]:

            button = QPushButton(mode)

            button.setCheckable(True)
            button.setFixedHeight(44)
            button.setMinimumWidth(100)

            button.setStyleSheet("""
                QPushButton {
                    background-color: #171523;
                    color: #A1A1B5;
                    border: 1px solid #363348;
                    border-radius: 8px;
                    padding: 8px 14px;
                    font-size: 13px;
                }

                QPushButton:hover {
                    background-color: #302044;
                    color: #FFFFFF;
                }

                QPushButton:checked {
                    background-color: #7C3AED;
                    color: #FFFFFF;
                    border: 1px solid #A78BFA;
                }
            """)

            self.view_buttons.addButton(button)

            button.clicked.connect(
                lambda checked=False, m=mode:
                self.change_view(m)
            )

            if mode == "Grouped":
                button.setChecked(True)

            toolbar.addWidget(button)

        layout.addLayout(toolbar)


        # Process counter
        self.process_count = QLabel("Loading processes...")

        self.process_count.setStyleSheet("""
            color: #9898AC;
            font-size: 13px;
        """)

    def _build_actions(self, layout):
        actions_layout = QHBoxLayout()

        actions_layout.addWidget(self.process_count, 1)

        self.end_button = QPushButton("End Process")
        self.end_button.setEnabled(False)
        self.end_button.setFixedHeight(36)

        self.end_button.setStyleSheet("""
            QPushButton {
                background-color: rgba(239, 68, 68, 25);
                color: #FCA5A5;
                border: 1px solid #75404A;
                border-radius: 8px;
                padding: 8px 16px;
                font-size: 13px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #991B1B;
                color: #FFFFFF;
            }

            QPushButton:disabled {
                background-color: #222032;
                color: #626275;
                border: 1px solid #363348;
            }
        """)

        self.end_button.clicked.connect(
            self.end_selected_process
        )

        actions_layout.addWidget(self.end_button)

        layout.addLayout(actions_layout)

    def _build_process_table(self, layout):
        # Process table
        self.table = QTreeWidget()
        self.table.setUniformRowHeights(True)
        self.table.setIndentation(22)
        self.group_items = {}

        self.table.setIconSize(QSize(16, 16))

        self.table.setColumnCount(4)

        self.table.setHeaderLabels([
            "Application / Process",
            "PID",
            "CPU",
            "Memory"
        ])

        self.table.setItemDelegateForColumn(
            2, CPUDelegate(self.table)
        )

        self.table.setItemDelegateForColumn(
            3, MemoryDelegate(self.table)
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        header = self.table.header()

        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft |
            Qt.AlignmentFlag.AlignVCenter
        )

        header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        self.table.setColumnWidth(1, 90)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 135)

        header.setStretchLastSection(False)

        self.table.setSortingEnabled(True)

        self.table.sortItems(
            3, Qt.SortOrder.DescendingOrder
        )

        layout.addWidget(self.table)
        self.table.currentItemChanged.connect(
            self.update_end_button
        )

        self.table.itemSelectionChanged.connect(
            self.update_end_button
        )

        self.table.itemCollapsed.connect(
            self.update_end_button
        )

        self.table.itemExpanded.connect(
            self.update_end_button
        )

    def _apply_table_styles(self):
        self.table.setStyleSheet("""
            QTreeWidget {
                background-color: #171523;
                color: #E4E4E7;
                border: 1px solid #302D42;
                border-radius: 12px;
                font-size: 14px;
                outline: none;
            }

            QHeaderView { background: transparent; }
            QHeaderView::section:first { border-top-left-radius: 11px; }

            QHeaderView::section {
                background-color: #211D33;
                color: #C4B5FD;
                border: none;
                padding: 12px;
                font-weight: bold;
            }

            QTreeWidget::item {
                padding: 8px;
                border-bottom: 1px solid rgba(255, 255, 255, 12);
            }

            QTreeWidget::item:hover {
                background-color: rgba(139, 92, 246, 25);
            }

            QTreeWidget::item:selected {
                background-color: rgba(139, 92, 246, 65);
                color: #FFFFFF;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                margin: 0px;
            }

            QScrollBar::handle:vertical {
                background: #45405C;
                min-height: 30px;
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

    def _setup_monitoring(self):
        # Automatic refresh
        self.worker = ProcessWorker(self)
        self.worker.data_ready.connect(self.receive_snapshot)
        self.pending_snapshot = None
        self.pending_icons = {}
        self.scroll_idle = QTimer(self)
        self.scroll_idle.setSingleShot(True)
        self.scroll_idle.setInterval(350)
        self.scroll_idle.timeout.connect(self.resume_updates)
        bar = self.table.verticalScrollBar()
        # Keep the rows stable from header press through the final sort.
        header = self.table.header()
        header.sectionPressed.connect(self.pause_updates)
        header.sectionClicked.connect(self.pause_updates)
        header.sortIndicatorChanged.connect(self.pause_updates)
        self.table.itemExpanded.connect(self.pause_updates)
        self.table.itemExpanded.connect(self.refresh_expanded_children)
        self.table.itemCollapsed.connect(self.pause_updates)
        bar.valueChanged.connect(self.pause_updates)
        bar.sliderPressed.connect(self.pause_updates)
        bar.sliderReleased.connect(self.pause_updates)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.worker.error.connect(self.process_count.setText)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_processes)
        # Progressive icon loading
        self.icon_timer = QTimer(self)
        self.icon_timer.setInterval(12)
        self.icon_timer.timeout.connect(self.load_next_icon)

    def pause_updates(self, *_):
        if not self.isVisible() or not self.table.updatesEnabled():
            return
        self.icon_timer.stop()
        self.scroll_idle.start()

    def receive_snapshot(self, processes):
        if not self.isVisible() or getattr(self.window(), "closing", False):
            return
        if self.table.verticalScrollBar().isSliderDown() or self.scroll_idle.isActive():
            self.pending_snapshot = processes
        else:
            self.populate_table(processes)

    def resume_updates(self):
        if getattr(self.window(), "closing", False):
            return
        if not self.isVisible() or self.table.verticalScrollBar().isSliderDown():
            return
        if self.pending_snapshot is not None:
            rows, self.pending_snapshot = self.pending_snapshot, None
            self.populate_table(rows)
        elif self.pending_icons:
            self.icon_timer.start()

    def update_processes(self):

        if self.scroll_idle.isActive() or self.table.verticalScrollBar().isSliderDown():
            return
        if self.isVisible() and not getattr(self.window(), "closing", False) and not self.worker.isRunning():
            self.worker.mode = self.view_mode
            self.worker.start()

    def populate_table(self, processes):

        if not self.isVisible() or getattr(self.window(), "closing", False):
            return

        selected_process = self.get_selected_process()

        selected_identity = None

        if selected_process is not None:
            selected_identity = (
                selected_process["pid"],
                selected_process["created_at"]
            )

        self.last_processes = processes

        table = self.table
        if isinstance(processes, ProcessSnapshot) and processes.mode == self.view_mode:
            groups, structure = processes.prepared
        else:
            groups, structure = prepare_rows(processes, self.view_mode)
        previous = self.structure[1] if self.structure and self.structure[0] == self.view_mode else {}
        if structure == self.structure:
            for group in groups:
                self.refresh_group(self.group_items[group["key"]], group)
            if self.pending_icons:
                self.icon_timer.start()
            return
        self.structure = None
        self.pending_icons.clear()

        active_keys = {group["key"] for group in groups}

        table.setUpdatesEnabled(False)
        table.setSortingEnabled(False)

        try:

            # Remove finished groups
            for key in list(self.group_items):

                if key not in active_keys:

                    item = self.group_items.pop(key)

                    index = table.indexOfTopLevelItem(item)

                    table.takeTopLevelItem(index)

            # Update existing groups
            for group in groups:

                key = group["key"]

                if key not in self.group_items:

                    parent = QTreeWidgetItem(table)

                    self.group_items[key] = parent

                else:
                    parent = self.group_items[key]

                if previous.get(key) == structure[1][key]:
                    self.refresh_group(parent, group, queue_icons=True)
                    continue

                parent.deferred_rows = None
                name = group["name"]
                count = group["count"]

                if count > 1:
                    display_name = f"{name} ({count})"
                    pid = None

                else:
                    display_name = name
                    pid = group["processes"][0]["pid"]

                parent.setData(
                    0,
                    Qt.ItemDataRole.UserRole,
                    count
                )

                parent.setData(
                    0,
                    Qt.ItemDataRole.UserRole + 1,
                    group["processes"][0]["name"]
                )

                values = [
                    display_name,
                    pid,
                    group["cpu"],
                    group["memory"]
                ]

                self.update_tree_item(
                    parent,
                    values,
                    group.get("path")
                )

                if count > 1:

                    self.update_group_children(
                        parent,
                        group["processes"]
                    )

                else:
                    if parent.childCount() > 0:
                        parent.takeChildren()

                    parent.children_by_pid = {}
                    parent.setExpanded(False)

        finally:

            table.setSortingEnabled(True)
            table.setUpdatesEnabled(True)

        self.structure = structure
        self.filter_processes()

        current_process = self.get_selected_process()

        current_identity = None

        if current_process is not None:
            current_identity = (
                current_process["pid"],
                current_process["created_at"]
            )

        if selected_identity != current_identity:
            self.table.clearSelection()
            self.table.setCurrentItem(None)

        self.update_end_button()



        if self.pending_icons and not self.scroll_idle.isActive() and not self.table.verticalScrollBar().isSliderDown():
            self.icon_timer.start()

    def refresh_group(self, item, group, queue_icons=False):
        self.update_counters(item, group)
        if queue_icons and item.pending_path:
            self.pending_icons.setdefault(item.pending_path, []).append(item)
        if group["count"] <= 1:
            return

        # A change in another group invalidates the icon queue, but
        # does not make the counters of these hidden children visible.
        if queue_icons:
            for child in item.children_by_pid.values():
                if child.pending_path:
                    self.pending_icons.setdefault(child.pending_path, []).append(child)

        item.deferred_rows = group["processes"]
        if item.isExpanded():
            self.refresh_expanded_children(item)

    def refresh_expanded_children(self, parent):
        rows = getattr(parent, "deferred_rows", None)
        if rows is not None:
            parent.deferred_rows = None
            for row in rows:
                self.update_counters(parent.children_by_pid[row["pid"]], row)

    @staticmethod
    def update_counters(item, sample):
        cpu, memory = sample["cpu"], sample["memory"]
        old_cpu, old_memory = item.counters
        if cpu != old_cpu:
            item.setData(2, Qt.DisplayRole, cpu)
        if memory != old_memory:
            item.setData(3, Qt.DisplayRole, memory)
        item.counters = (cpu, memory)

    def update_tree_item(self, item, values, path):

        item.counters = tuple(values[2:])
        new_item = item.data(0, Qt.ItemDataRole.DisplayRole) is None
        for column, value in enumerate(values):

            if item.data(
                column, Qt.ItemDataRole.DisplayRole
            ) != value:

                item.setData(
                    column,
                    Qt.ItemDataRole.DisplayRole,
                    value
                )

            if new_item:
                item.setTextAlignment(column, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        path = path or ""

        if item.icon(0).isNull() or item.toolTip(0) != path:

            item.setIcon(
                0,
                self.get_process_icon(path)
            )

            item.setToolTip(0, path)

            item.setData(
                0,
                Qt.ItemDataRole.UserRole + 2,
                not path or path in self.icon_cache
            )

        item.pending_path = None
        if path and not item.data(0, Qt.ItemDataRole.UserRole + 2):
            item.pending_path = path
            self.pending_icons.setdefault(path, []).append(item)

    def update_group_children(self, parent, processes):

        active_pids = {
            process["pid"] for process in processes
        }

        # Reuse the PID index even when the user has sorted the children.
        existing_children = getattr(parent, "children_by_pid", {})
        for pid in existing_children.keys() - active_pids:
            parent.removeChild(existing_children.pop(pid))
        parent.children_by_pid = existing_children

        # Update or add processes
        for process in processes:

            pid = process["pid"]

            if pid in existing_children:
                child = existing_children[pid]

            else:
                child = QTreeWidgetItem(parent)
                existing_children[pid] = child

            values = [
                process["name"],
                pid,
                process["cpu"],
                process["memory"]
            ]

            self.update_tree_item(
                child,
                values,
                process.get("path")
            )

    def filter_processes(self):

        search = self.search.text().strip().lower()

        visible_groups = 0
        total_processes = 0

        skip_filter = not search and not getattr(self, "_filtered", False)
        self._filtered = bool(search)
        if skip_filter:
            visible_groups = len(self.group_items)
            total_processes = len(self.last_processes)

        for parent in (() if skip_filter else self.group_items.values()):

            original_name = parent.data(
                0, Qt.ItemDataRole.UserRole + 1
            ) or ""

            group_match = (
                search in parent.text(0).lower()
                or search in parent.text(1)
                or search in original_name.lower()
            )

            child_match = False

            for index in range(parent.childCount()):

                child = parent.child(index)

                name = child.text(0).lower()
                pid = child.text(1)

                match = (
                    group_match
                    or search in name
                    or search in pid
                )

                child.setHidden(not match)

                if match:
                    child_match = True

            show_group = group_match or child_match

            parent.setHidden(not show_group)

            if show_group:
                visible_groups += 1

            if search and child_match and not group_match:
                parent.setExpanded(True)

            total_processes += parent.data(
                0, Qt.ItemDataRole.UserRole
            ) or 0

        if self.view_mode == "Grouped":

            self.process_count.setText(
                f"Showing {visible_groups} of "
                f"{len(self.group_items)} groups"
                f"  |  {total_processes} processes"
            )

        else:

            self.process_count.setText(
                f"Showing {visible_groups} of "
                f"{total_processes} processes"
            )

        self.update_end_button()

    def showEvent(self, event):
        super().showEvent(event)

        self.update_processes()
        self.timer.start(monitoring_interval("processes"))

    def hideEvent(self, event):
        super().hideEvent(event)

        self.timer.stop()
        self.icon_timer.stop()
        self.scroll_idle.stop()
        self.pending_snapshot = None

    def get_process_icon(self, path):

        if path in self.icon_cache:

            self.icon_cache.move_to_end(path)

            return self.icon_cache[path]

        return self.default_icon

    def load_next_icon(self):

        if not self.isVisible() or getattr(self.window(), "closing", False):
            self.icon_timer.stop()
            return

        if not self.pending_icons or self.table.verticalScrollBar().isSliderDown() or self.scroll_idle.isActive():
            self.icon_timer.stop()
            return

        if self.loading_path is not None:
            self.icon_timer.stop()
            return
        path = next(iter(self.pending_icons))
        if path in self.icon_cache:
            self.apply_icon(path)
            return
        self.icon_timer.stop()
        self.loading_path = path
        QThreadPool.globalInstance().start(ReadIcon(path, self.icon_results))

    def icon_loaded(self, path, image):
        self.loading_path = None
        if getattr(self.window(), "closing", False):
            return
        self.icon_cache[path] = self.default_icon if image.isNull() else QIcon(QPixmap.fromImage(image))
        if len(self.icon_cache) > self.max_cached_icons:
            self.icon_cache.popitem(last=False)
        if self.isVisible() and not self.scroll_idle.isActive() and not self.table.verticalScrollBar().isSliderDown():
            self.apply_icon(path)
            if self.pending_icons:
                self.icon_timer.start()

    def apply_icon(self, path):
        for item in self.pending_icons.pop(path, ()):
            if item.toolTip(0) == path:
                item.pending_path = None
                item.setIcon(0, self.icon_cache[path])
                item.setData(0, Qt.ItemDataRole.UserRole + 2, True)

    def change_view(self, mode):

        if mode == self.view_mode:
            return

        self.view_mode = mode

        self.populate_table(self.last_processes)

    def get_selected_process(self):

        item = self.table.currentItem()

        if item is None or not item.isSelected():
            return None

        current = item

        while current is not None:

            if current.isHidden():
                return None

            parent = current.parent()

            if parent is not None and not parent.isExpanded():
                return None

            current = parent

        pid = item.data(
            1, Qt.ItemDataRole.DisplayRole
        )

        if not isinstance(pid, int):
            return None

        for process in self.last_processes:

            if process["pid"] == pid:
                return process

        return None

    def update_end_button(self):

        process = self.get_selected_process()

        allowed = (
            process is not None
            and process["pid"] > 4
            and process["pid"] != os.getpid()
            and process["name"].lower() in ALLOWED_APPS
            and bool(process.get("path"))
        )

        self.end_button.setEnabled(allowed)

    def end_selected_process(self):

        process = self.get_selected_process()

        if process is None:
            return

        snapshot = process.copy()

        dialog = QDialog(self)
        dialog.finished.connect(dialog.deleteLater)
        dialog.setObjectName("endProcessDialog")
        dialog.setWindowTitle("End Process")
        dialog.setMinimumWidth(420)
        dialog.setStyleSheet("""
            QDialog#endProcessDialog { background-color: #171522; }
            QLabel { color: #F4F4F5; background: transparent; font-size: 13px; }
            QPushButton { background-color: #382D50; color: #FFFFFF;
                border: 1px solid #51436B; border-radius: 8px;
                padding: 9px 18px; min-width: 72px; }
            QPushButton:hover { background-color: #51436B; }
            QPushButton:focus { border: 2px solid #B69AFF; }
            QPushButton#confirmEnd { background-color: #7838E8; }
            QPushButton#confirmEnd:hover { background-color: #8951EF; }
        """)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(12)
        title = QLabel("End Process")
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        layout.addWidget(title)
        message = QLabel(f"End {snapshot['name']} (PID {snapshot['pid']})?")
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setWordWrap(True)
        layout.addWidget(message)
        layout.addWidget(QLabel("Unsaved work may be lost."))
        buttons = QHBoxLayout()
        buttons.addStretch()
        confirm = QPushButton("Yes", objectName="confirmEnd")
        cancel = QPushButton("No")
        confirm.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        confirm.setAutoDefault(False)
        cancel.setDefault(True)
        buttons.addWidget(confirm)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        cancel.setFocus()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            end_process(snapshot)

            self.update_processes()

        except (psutil.Error, OSError) as error:

            QMessageBox.warning(
                self,
                "Unable to End Process",
                str(error)
            )
