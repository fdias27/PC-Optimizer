from threading import Event, Barrier
from unittest import TestCase
from unittest.mock import patch, Mock
from pathlib import Path

from core import internet_speed as speed
from core import pdh_gpu_monitor as gpu
from core.windows_tools import POWERSHELL, SYSTEM


class ReleaseTests(TestCase):
    def test_windows_tools(self):
        self.assertTrue(SYSTEM.is_absolute())
        self.assertTrue(Path(POWERSHELL).is_file())
        self.assertTrue((SYSTEM / "powercfg.exe").is_file())

    def test_advertised_budget(self):
        size = speed.ROUNDS * speed.STREAMS * (speed.ROUND_DOWNLOAD_MIB + speed.ROUND_UPLOAD_MIB) * 1024**2
        self.assertLessEqual(size, speed.MAX_MB * 1000000)
        self.assertGreater(size, (speed.MAX_MB - 1) * 1000000)

    def test_cancel_before_probe(self):
        event = Event()
        event.set()
        with patch.object(speed, "probe") as probe, self.assertRaises(speed.CancelledError):
            speed.run_speed_test(cancel=event)
        probe.assert_not_called()

    def test_cancel_between_rounds(self):
        event = Event()
        with patch.object(speed, "probe", return_value=5), patch.object(
            speed, "measure", side_effect=lambda *args: event.set() or 15
        ) as measure, self.assertRaises(speed.CancelledError):
            speed.run_speed_test(chosen=speed.SERVERS[0], cancel=event)
        measure.assert_called_once()

    def test_interrupt_streams(self):
        for direction in ("download", "upload"):
            cancel = Event()
            conn = Mock()
            response = conn.getresponse.return_value
            response.status = 200
            response.getheader.return_value = "application/octet-stream"
            response.read1.side_effect = lambda n: cancel.set() or b"x"
            response.read.side_effect = lambda n: cancel.set() or b""
            with patch.object(speed.http.client, "HTTPSConnection", return_value=conn), \
                 self.assertRaises(speed.CancelledError):
                speed.transfer(speed.SERVERS[0], direction, Barrier(1), bytes(speed.UPLOAD_CHUNK + 1), cancel=cancel)
            conn.close.assert_called_once()
            conn.request.assert_called_once()

    def test_unavailable_optional_gpu_counter(self):
        monitor = Mock()
        monitor.add_counter.side_effect = [None, OSError(), None]
        monitor.counters = {"usage": 1, "shared": 2}
        monitor.read_counter.side_effect = [[], OSError()]
        with patch.object(gpu, "PDHMonitor", return_value=monitor):
            reader = gpu.PDHGPUMonitor()
            self.assertEqual(reader.get_snapshot(), {"metrics": [], "memory": {}})
            reader.close()
        monitor.close.assert_called_once()
