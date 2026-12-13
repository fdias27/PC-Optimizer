from PySide6.QtCore import QThread, Signal

from core.cleaner import prepare_cleanup, scan_system
from core.cleanup_executor import execute_cleanup
from core.error_log import log_error


class CleanerWorker(QThread):
    results_ready = Signal(object)
    error = Signal(str)

    def run(self):
        try:
            self.results_ready.emit(self.collect_result())
        except Exception as error:
            log_error()
            self.error.emit(str(error))


class ScanWorker(CleanerWorker):
    def collect_result(self):
        return scan_system()


class CleanupPlanWorker(CleanerWorker):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = {}
        self.categories = []

    def collect_result(self):
        return prepare_cleanup(self.results, self.categories)


class CleanupWorker(CleanerWorker):
    progress_changed = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plan = None

    def collect_result(self):
        return execute_cleanup(self.plan, self.progress_changed.emit)
