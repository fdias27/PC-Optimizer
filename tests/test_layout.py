import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel
from ui.main_window import MainWindow


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch("ui.main_window.startup_page", return_value="Restore"))
        self.window = MainWindow()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.hide)
        self.window.show()

    def test_navigation_resizes_both_ways(self):
        w = self.window
        for width, height in [(900, 600), (853, 400), (683, 304), (1280, 720)]:
            w.resize(width, height)
            self.app.processEvents()
            self.assertEqual(w.width(), width)
            self.assertEqual(w.height(), height)
            for button in w.button_group.buttons():
                self.assertTrue(button.accessibleName())
                self.assertEqual(bool(button.text()), width >= 900)
                self.assertLessEqual(button.geometry().bottom(), w.sidebar.height())
            if width < 760:
                self.assertGreater(w.centralWidget().horizontalScrollBar().maximum(), 0)
            else:
                self.assertEqual(w.centralWidget().horizontalScrollBar().maximum(), 0)

    def test_restore_titles_and_scroll(self):
        w = self.window
        w.resize(900, 600)
        self.app.processEvents()
        self.assertTrue(w.restore.isVisible())
        self.assertGreater(w.restore_page.verticalScrollBar().maximum(), 0)
        titles = w.restore.findChildren(QLabel, "name")
        self.assertEqual(len(titles), 4)
        for label in titles:
            self.assertGreaterEqual(label.height(), label.minimumSizeHint().height())

    def test_cleaner_navigation_during_busy_close(self):
        w = self.window
        with patch.object(w, "cleaner_busy", return_value=True):
            self.assertFalse(w.close())
        self.assertTrue(w.cleaner.isVisible())
        self.assertTrue(w.button_group.button(w.pages.currentIndex()).isChecked())
