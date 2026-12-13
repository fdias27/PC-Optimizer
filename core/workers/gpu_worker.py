from threading import Event
from time import monotonic

from PySide6.QtCore import QThread, Signal

from core.error_log import log_error
from core.gpu_manager import get_universal_gpu_metrics
from core.pdh_gpu_monitor import PDHGPUMonitor
from core.preferences import monitoring_interval


class GPUWorker(QThread):

    data_ready = Signal(object)
    error = Signal(str)

    def __init__(self, parent=None):

        super().__init__(parent)

        self.stop_event = Event()

    def start_monitoring(self):

        if not self.isRunning():

            self.stop_event.clear()
            self.start()

    def stop_monitoring(self):

        self.stop_event.set()

    @staticmethod
    def close_monitor(monitor):
        try:
            monitor.close()
        except OSError:
            log_error()

    def run(self):

        monitor = None

        retry_at = 0
        retry_delay = 10
        try:
            while not self.stop_event.is_set():
                started_at = monotonic()
                if monitor is None and started_at >= retry_at:
                    try:
                        monitor = PDHGPUMonitor()
                    except Exception:
                        log_error()
                        retry_at = monotonic() + retry_delay
                        retry_delay = min(300, retry_delay * 2)
                    else:
                        if self.stop_event.wait(1):
                            return

                try:

                    snapshot = None

                    if monitor is not None:

                        try:

                            snapshot = monitor.get_snapshot()
                            retry_delay = 10

                        except OSError:

                            log_error()
                            self.close_monitor(monitor)
                            monitor = None
                            retry_at = monotonic() + retry_delay
                            retry_delay = min(300, retry_delay * 2)

                    metrics = get_universal_gpu_metrics(
                        snapshot
                    )

                    if not self.stop_event.is_set():

                        self.data_ready.emit(metrics)

                except Exception as error:

                    log_error()
                    self.error.emit(str(error))

                requested_interval = monitoring_interval("overview") / 1000
                interval = max(requested_interval, 1.0 if monitor is not None else 2.5)

                elapsed = monotonic() - started_at

                delay = max(
                    0.1,
                    interval - elapsed
                )

                self.stop_event.wait(delay)

        finally:

            if monitor is not None:
                self.close_monitor(monitor)
