import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.error_log import install_logging


def main():
    install_logging()
    from ui.main_window import MainWindow
    from ui.theme import application_style

    app = QApplication(sys.argv)
    app.setStyleSheet(application_style())
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / 'assets' / 'pc_optimizer.ico')))

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
