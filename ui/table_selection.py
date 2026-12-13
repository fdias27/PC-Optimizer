from PySide6.QtGui import QFont
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem


class StableSelectionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        clean = QStyleOptionViewItem(option)
        clean.state &= ~QStyle.StateFlag.State_HasFocus
        super().paint(painter, clean, index)


def style_table_selection(table):
    table.setItemDelegate(StableSelectionDelegate(table))
    font = QFont(table.font())
    font.setPixelSize(13)
    font.setBold(False)
    table.setFont(font)
    table.setStyleSheet("""
        QTableWidget::item {
            font-size: 13px; font-weight: normal;
            padding: 0px 8px; border: 0px;
        }
        QTableWidget::item:selected {
            background-color: #39245E;
            font-size: 13px; font-weight: normal;
            padding: 0px 8px; border: 0px;
        }
        QTableWidget::item:focus { border: 0px; outline: none; }
    """)
