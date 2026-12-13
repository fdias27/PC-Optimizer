import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QCloseEvent

from core.workers import gpu_worker
from ui.dashboard import Dashboard
from ui.main_window import MainWindow
from ui.processes import Processes


class StabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_bad_readings_and_recovery(self):
        with patch.object(Dashboard, "update_metrics"):
            page = Dashboard()
            self.addCleanup(page.deleteLater)
            self.addCleanup(page.hide)
            page.show()
            card = dict(id="gpu", name="Test", usage=22., power=42.)
            page.update_gpu_data([None, {}, card, dict(id=1, name="Second")])
            page.gpu_selector.setCurrentIndex(page.gpu_selector.findData("gpu"))
            self.assertEqual(page.gpu_usage, 22.)
            page.gpu_error("Disconnected")
            page.change_gpu(0)
            self.assertIsNone(page.gpu_usage)
            page.update_gpu_data([dict(card, usage=float("nan"), power="invalid")])
            self.assertIsNone(page.gpu_usage)
            self.assertEqual(page.gpu_power.text(), "")
            page.update_gpu_data([card])
            self.assertEqual(page.gpu_usage, 22.)

    def test_counter_failure_still_uses_fallback(self):
        worker = gpu_worker.GPUWorker()
        monitor = Mock()
        monitor.get_snapshot.side_effect = OSError()
        monitor.close.side_effect = OSError()
        worker.stop_event = Mock()
        worker.stop_event.is_set.side_effect = [False, False, True]
        worker.stop_event.wait.return_value = False
        with patch.object(gpu_worker, "PDHGPUMonitor", return_value=monitor), patch.object(
                gpu_worker, "get_universal_gpu_metrics", return_value=[]) as fallback, patch.object(
                gpu_worker, "log_error"), patch.object(gpu_worker, "monitoring_interval", return_value=1000):
            worker.run()
            fallback.assert_called_once_with(None)
            monitor.close.assert_called_once()

    @patch("ui.main_window.startup_page", return_value="Processes")
    @patch.object(Processes, "update_processes")
    def test_cancel_pending_close(self, refresh, startup):
        window = MainWindow()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.hide)
        window.show()
        page = window.processes
        refresh.reset_mock()
        page.pending_icons = {"example": []}
        page.pause_updates()
        page.receive_snapshot([{}])
        with patch.object(window, "shutdown_ready", return_value=False):
            event = QCloseEvent()
            window.closeEvent(event)
            self.assertFalse(event.isAccepted())
            self.assertFalse(page.scroll_idle.isActive())
            page.receive_snapshot([{}])
            self.assertIsNone(page.pending_snapshot)
            window.cancel_shutdown()
            self.assertTrue(page.timer.isActive())
            self.assertTrue(page.icon_timer.isActive())
            refresh.assert_called_once()
            self.assertTrue(window.centralWidget().isEnabled())
