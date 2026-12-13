from pathlib import Path


def application_style():
    arrow = (Path(__file__).resolve().parent.parent / "assets" / "icons" / "chevron-down.svg").as_posix()
    tick = (Path(arrow).parent / "check-white.svg").as_posix()
    return """
    QCheckBox::indicator {width:17px;height:17px;border:1px solid #A78BFA;border-radius:3px;background:#211D33;}
    QCheckBox::indicator:checked {background:#6D28D9;border:1px solid #C4B5FD;image:url("__TICK__");}
    QCheckBox::indicator:disabled {background:#302B3D;border-color:#766B88;}
    QMessageBox {background-color:#171423;}
    QMessageBox QLabel {color:#F4F4F5;background:transparent;}
    QMessageBox QPushButton {color:#FFFFFF;background-color:#382D50;border:1px solid #78688E;border-radius:6px;padding:6px 12px;}
    QMessageBox QPushButton:focus {border:2px solid #B69AFF;}
    QComboBox {
        background:#211D33;color:#F4F4F5;border:1px solid #51436B;
        border-radius:8px;padding:7px 28px 7px 10px;
    }
    QComboBox::drop-down {
        subcontrol-origin:padding;subcontrol-position:top right;width:24px;
        border:none;background:transparent;
    }
    QComboBox::down-arrow {image:url("__ARROW__");width:12px;height:12px;}
    QComboBox QAbstractItemView {
        background:#211D33;color:#F4F4F5;selection-background-color:#39245E;
        border:1px solid #51436B;outline:0;
    }
    QScrollBar:vertical {background:transparent;width:10px;margin:0;}
    QScrollBar::handle:vertical {background:#45405C;min-height:30px;border-radius:5px;}
    QScrollBar::handle:vertical:hover {background:#8B5CF6;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
    QScrollBar:horizontal {background:transparent;height:10px;margin:0;}
    QScrollBar::handle:horizontal {background:#45405C;min-width:30px;border-radius:5px;}
    QScrollBar::handle:horizontal:hover {background:#8B5CF6;}
    QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {width:0;}
    QScrollBar::add-page:horizontal,QScrollBar::sub-page:horizontal {background:transparent;}
    QTableWidget::item:focus,QTreeWidget::item:focus {outline:0;border:0;}
    """.replace("__ARROW__", arrow).replace("__TICK__", tick)
