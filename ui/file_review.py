from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QSortFilterProxyModel, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
)

from core.cleaner import format_size


class FileModel(QAbstractTableModel):

    def __init__(self, files, parent=None):
        super().__init__(parent)

        self.files = files
        self.selected_paths = {
            file["path"] for file in files
        }

        self.headers = [
            "File Name",
            "Location",
            "Size"
        ]

    def rowCount(self, parent):

        if parent.isValid():
            return 0

        return len(self.files)

    def columnCount(self, parent):

        if parent.isValid():
            return 0

        return len(self.headers)

    def data(self, index, role):

        if not index.isValid():
            return None

        file = self.files[index.row()]
        column = index.column()
        if (
            role == Qt.ItemDataRole.CheckStateRole
            and column == 0
        ):

            if file["path"] in self.selected_paths:
                return Qt.CheckState.Checked

            return Qt.CheckState.Unchecked

        values = [
            file["name"],
            file["path"],
            file["size"]
        ]

        if role == Qt.ItemDataRole.DisplayRole:

            if column == 2:
                return format_size(file["size"])

            return values[column]

        if role == Qt.ItemDataRole.UserRole:
            return values[column]

        if role == Qt.ItemDataRole.ToolTipRole:
            return file["path"]

        return None

    def headerData(self, section, orientation, role):

        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
        ):
            return self.headers[section]

        return None

    def flags(self, index):

        flags = super().flags(index)

        if index.isValid() and index.column() == 0:
            flags |= Qt.ItemFlag.ItemIsUserCheckable

        return flags

    def setData(self, index, value, role):

        if not index.isValid():
            return False

        if (
            role == Qt.ItemDataRole.CheckStateRole
            and index.column() == 0
        ):

            path = self.files[index.row()]["path"]

            if value in (
                Qt.CheckState.Checked,
                Qt.CheckState.Checked.value
            ):
                self.selected_paths.add(path)

            else:
                self.selected_paths.discard(path)

            self.dataChanged.emit(
                index,
                index,
                [Qt.ItemDataRole.CheckStateRole]
            )

            return True

        return False

    def select_paths(self, paths, checked):

        if checked:
            self.selected_paths.update(paths)

        else:
            self.selected_paths.difference_update(paths)

        if self.files:

            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self.files) - 1, 0),
                [Qt.ItemDataRole.CheckStateRole]
            )

    def get_selected_files(self):

        return [
            file for file in self.files
            if file["path"] in self.selected_paths
        ]


class ReviewTable(QTableView):

    def __init__(self):
        super().__init__()

        self.header_fill = QLabel(self)

        self.header_fill.setStyleSheet("""
            background-color: #211D33;
            border: none;
            border-top-right-radius: 7px;
        """)

        self.header_fill.hide()

        self.verticalScrollBar().rangeChanged.connect(
            lambda * _: QTimer.singleShot(
                0, self.update_header_fill
            )
        )

    def showEvent(self, event):
        super().showEvent(event)

        QTimer.singleShot(
            0, self.update_header_fill
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)

        QTimer.singleShot(
            0, self.update_header_fill
        )

    def update_header_fill(self):

        header = self.horizontalHeader()
        scrollbar = self.verticalScrollBar()

        x = header.geometry().right() + 1

        self.header_fill.setGeometry(
            x,
            header.y(),
            self.width() - self.frameWidth() - x,
            header.height()
        )

        self.header_fill.setVisible(
            scrollbar.isVisible()
        )

        self.header_fill.raise_()


class FileReview(QDialog):

    def __init__(self, name, data, parent=None):
        super().__init__(parent)

        self.setWindowTitle(f"Review Files - {name}")
        self.resize(950, 600)
        self.setMinimumSize(650, 400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(15)

        title = QLabel(name)
        title.setObjectName("reviewTitle")

        summary = QLabel(
            f"{data['files']:,} files found"
            f"  |  {format_size(data['size'])}"
            "  |  No files deleted"
        )

        layout.addWidget(title)
        layout.addWidget(summary)
        self.selection_summary = QLabel()

        self.selection_summary.setStyleSheet("""
            color: #C4B5FD;
            font-size: 14px;
            font-weight: bold;
        """)

        layout.addWidget(self.selection_summary)

        self._build_file_filter(layout, data)
        self._build_file_table(layout)
        self._build_actions(layout)
        check_icon = self._apply_table_styles()
        self._apply_control_styles(check_icon)

    def _build_file_filter(self, layout, data):
        # Search
        search = QLineEdit()
        search.setPlaceholderText("Search by name or location...")
        search.setClearButtonEnabled(True)

        layout.addWidget(search)

        # File model
        self.model = FileModel(
            data.get("file_list", []),
            self
        )

        if data.get("selected_paths") is not None:
            self.model.selected_paths.intersection_update(data["selected_paths"])

        self.model.dataChanged.connect(
            self.update_selection_summary
        )

        selection_layout = QHBoxLayout()

        select_all = QPushButton("Select All")
        deselect_all = QPushButton("Deselect All")

        select_all.clicked.connect(
            lambda: self.model.select_paths(self.visible_paths, True)
        )

        deselect_all.clicked.connect(
            lambda: self.model.select_paths(self.visible_paths, False)
        )

        self.select_button = select_all
        self.deselect_button = deselect_all

        selection_layout.addWidget(select_all)
        selection_layout.addWidget(deselect_all)
        selection_layout.addStretch()

        layout.addLayout(selection_layout)

        self.proxy = QSortFilterProxyModel(self)

        self.proxy.setSourceModel(self.model)

        self.proxy.setSortRole(
            Qt.ItemDataRole.UserRole
        )

        self.proxy.setFilterKeyColumn(-1)

        self.proxy.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )

        search.textChanged.connect(self.filter_files)
        self.filter_files("")
        self.selection_summary.setWordWrap(True)

    def _build_file_table(self, layout):
        # File table
        table = ReviewTable()
        table.setModel(self.proxy)

        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(36)

        table.setShowGrid(False)

        table.setSortingEnabled(True)

        table.sortByColumn(
            2, Qt.SortOrder.DescendingOrder
        )

        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        header = table.horizontalHeader()
        header.setFixedHeight(44)
        header.setStretchLastSection(False)

        header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        table.setColumnWidth(0, 230)
        table.setColumnWidth(2, 120)

        layout.addWidget(table, 1)

    def _build_actions(self, layout):
        actions_layout = QHBoxLayout()

        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)

        apply_button = QPushButton("Apply Selection")
        apply_button.clicked.connect(self.apply_selection)

        cancel_button.setStyleSheet("""
            QPushButton {
                background-color: #252039;
                color: #C4B5FD;
                border: 1px solid #493563;
                border-radius: 8px;
                padding: 12px;
            }

            QPushButton:hover {
                background-color: #302044;
            }
        """)

        actions_layout.addStretch()
        actions_layout.addWidget(cancel_button)
        actions_layout.addWidget(apply_button)

        layout.addLayout(actions_layout)

    def _apply_table_styles(self):
        check_icon = (
            Path(__file__).resolve().parent.parent
            / "assets" / "icons" / "check-white.svg"
        ).as_posix()

        self.setStyleSheet("""
            QDialog {
                background-color: #151322;
            }

            QLabel {
                color: #B4B4C8;
                font-size: 14px;
            }

            QLabel#reviewTitle {
                color: #F4F4F5;
                font-size: 25px;
                font-weight: bold;
            }

            QLineEdit {
                background-color: #211D33;
                color: #F4F4F5;
                border: 1px solid #363348;
                border-radius: 8px;
                padding: 12px;
            }

            QLineEdit:focus {
                border-color: #A78BFA;
            }

            QTableView {
                background-color: #191724;
                color: #E4E4E7;
                border: 1px solid #363348;
                border-radius: 8px;
                font-size: 13px;
            }

            QHeaderView::section {
                background-color: #211D33;
                color: #C4B5FD;
                border: none;
                padding: 10px;
                font-weight: bold;
            }

            QTableView::item {
                padding: 6px;
                border-bottom: 1px solid #292738;
            }

            QTableView::item:selected {
                background-color: #412E65;
                color: #FFFFFF;
            }

            QPushButton {
                background-color: #7C3AED;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 12px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #8B5CF6;
            }

            QHeaderView {
                background-color: #211D33;
                border: none;
            }

            QTableView QTableCornerButton::section {
                background-color: #211D33;
                border: none;
            }
        """)
        return check_icon

    def _apply_control_styles(self, check_icon):
        self.setStyleSheet(
            self.styleSheet() + """

            QTableView::indicator {
                width: 18px;
                height: 18px;
                border-radius: 4px;
            }

            QTableView::indicator:unchecked {
                background-color: #211D33;
                border: 1px solid #8B849F;
                image: none;
            }

            QTableView::indicator:unchecked:hover {
                background-color: #34234D;
                border: 1px solid #C4B5FD;
            }

            QTableView::indicator:checked {
                background-color: #7C3AED;
                border: 1px solid #A78BFA;
                image: url("__CHECK_ICON__");
            }

            QTableView::indicator:checked:hover {
                background-color: #8B5CF6;
                border: 1px solid #DDD6FE;
            }

            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                margin: 44px 1px 4px 1px;
                border: none;
            }

            QScrollBar::handle:vertical {
                background-color: #45405C;
                min-height: 35px;
                border-radius: 4px;
            }

            QScrollBar::handle:vertical:hover {
                background-color: #8B5CF6;
            }

            QScrollBar::handle:vertical:pressed {
                background-color: #A78BFA;
            }

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0px;
            }

            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background: transparent;
            }

            """.replace("__CHECK_ICON__", check_icon)
        )

    def filter_files(self, text):
        self.proxy.setFilterFixedString(text)
        if text:
            self.visible_paths = {
                self.model.files[self.proxy.mapToSource(self.proxy.index(i, 0)).row()]["path"]
                for i in range(self.proxy.rowCount())
            }
        else:
            self.visible_paths = {f["path"] for f in self.model.files}
        self.select_button.setText("Select Visible" if text else "Select All")
        self.deselect_button.setText("Deselect Visible" if text else "Deselect All")
        for button in (self.select_button, self.deselect_button):
            button.setEnabled(bool(self.visible_paths))
        self.update_selection_summary()

    def apply_selection(self):
        hidden = len(self.model.selected_paths - self.visible_paths)
        if hidden:
            answer = QMessageBox.question(
                self, "Hidden selections",
                f"The current search hides {hidden:,} selected file(s). "
                "Include them in the selection? Cancel to review.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.accept()

    def update_selection_summary(self, *args):

        selected = self.model.get_selected_files()

        total_size = sum(
            file["size"] for file in selected
        )

        hidden = len(self.model.selected_paths - self.visible_paths)
        warning = f"  |  {hidden:,} selected but hidden by search" if hidden else ""
        self.selection_summary.setText(
            f"{len(selected):,} of "
            f"{len(self.model.files):,} files selected"
            f"  |  {format_size(total_size)}"
            + warning
        )
