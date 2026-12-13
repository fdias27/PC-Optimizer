import unittest
from unittest.mock import patch, Mock
from core.workers import gpu_worker as gpu
from core import cpu_sensors, cleaner
from ui.dashboard import DiskWorker


class CandidateTests(unittest.TestCase):
    def test_gpu_reopens_after_counter_failure(self):
        worker = gpu.GPUWorker()
        first, second = Mock(), Mock()
        first.get_snapshot.side_effect = OSError("counter")
        second.get_snapshot.return_value = {"metrics": []}
        clock = [0]
        def advance(delay):
            clock[0] += delay
            if clock[0] > 22:
                worker.stop_monitoring()
            return worker.stop_event.is_set()
        with patch.object(gpu, "PDHGPUMonitor", side_effect=[first,second]), \
             patch.object(gpu,"monotonic",side_effect=lambda: clock[0]), \
             patch.object(worker.stop_event,"wait",side_effect=advance), \
             patch.object(gpu,"get_universal_gpu_metrics",return_value=[]) as collect, \
             patch.object(gpu,"log_error"), patch.object(gpu,"monitoring_interval",return_value=1000):
            worker.run()
        collect.assert_any_call(None)
        collect.assert_any_call(second.get_snapshot.return_value)
        first.close.assert_called_once()
        second.close.assert_called_once()

    def test_disconnected_drive_does_not_hide_others(self):
        worker=DiskWorker()
        worker.mounts=("A","B")
        output=[]
        worker.ready.connect(output.append)
        with patch("ui.dashboard.psutil.disk_usage",side_effect=[OSError(),42]):
            worker.run()
        self.assertEqual(output,[{"A":None,"B":42}])

    def test_development_can_use_service(self):
        with patch.object(cpu_sensors.sys,"frozen",False,create=True):
            self.assertTrue(cpu_sensors.SensorClient().enabled)

    def test_decimal_units(self):
        self.assertEqual(cleaner.format_size(1000000000),"1.00 GB")
        self.assertEqual(cleaner.format_size(1000000),"1.00 MB")
