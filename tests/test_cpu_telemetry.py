import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.workers import cpu_worker as cpu


class CpuTelemetryTests(unittest.TestCase):
    def test_ryzen(self):
        rows = [("/amdcpu/0/temperature/2", "Core (Tctl/Tdie)", 62.5)]
        self.assertEqual(cpu.temperature(rows)[0], 62.5)

    def test_prefers_package(self):
        rows = [("/intelcpu/0/temperature/0", "CPU Core #1", 71),
                ("/intelcpu/0/temperature/4", "CPU Package", 64)]
        self.assertEqual(cpu.temperature(rows)[0], 64)

    def test_ignores_unrelated_and_invalid_sensors(self):
        rows = [("/gpu/0/temperature/0", "CPU Package", 55),
                ("/amdcpu/0/temperature/1", "Core (Tdie)", float("nan")),
                ("/amdcpu/0/temperature/2", "SoC", 60)]
        self.assertIsNone(cpu.temperature(rows)[0])

    def test_speed_includes_boost(self):
        with patch.object(cpu, "query", return_value=[(120,)]), patch.object(
            cpu.psutil, "cpu_freq", return_value=SimpleNamespace(max=3500)
        ):
            self.assertAlmostEqual(cpu.read_frequency()[0], 4.2)

    def test_power_manager_fallback(self):
        with patch.object(cpu, "query", side_effect=OSError), patch.object(
            cpu, "power_frequency", return_value=2.7
        ):
            self.assertEqual(cpu.read_frequency()[0], 2.7)

    @patch.object(cpu.SensorClient, "read", return_value=([], "No service data"))
    def test_second_provider(self, _reader):
        rows = [("/intelcpu/0/temperature/1", "CPU Package", 48)]
        with patch.object(cpu, "query", side_effect=[OSError(), rows]):
            self.assertEqual(cpu.CPUWorker().read_sensors()[0], 48)

    def test_package_power_ignores_gpu_and_individual_cores(self):
        rows = [("/gpu/0/power/0", "Package", 160),
                ("/amdcpu/0/power/1", "Core #1", 6),
                ("/amdcpu/0/power/0", "Package", 53.75)]
        self.assertEqual(cpu.package_power(rows)[0], 53.75)

    def test_invalid_package_power(self):
        for value in (float("nan"), float("inf"), None, -1):
            self.assertIsNone(cpu.package_power([("/intelcpu/0/power/0", "CPU Package", value)])[0])

    @patch.object(cpu.SensorClient, "read", return_value=([], "No service data"))
    def test_sensor_sources_can_differ(self, _reader):
        temp = [("/amdcpu/0/temperature/1", "Core (Tdie)", 60)]
        power = [("/amdcpu/0/power/0", "CPU Package", 29.5)]
        with patch.object(cpu, "query", side_effect=[temp, power]):
            degrees, _, watts, _ = cpu.CPUWorker().read_sensors()
        self.assertEqual((degrees, watts), (60, 29.5))

    @patch.object(cpu.SensorClient, "read", return_value=([], "No service data"))
    def test_combined_read(self, _reader):
        rows = [("/intelcpu/0/temperature/0", "CPU Package", 51),
                ("/intelcpu/0/power/0", "CPU Package", 33.2)]
        with patch.object(cpu, "query", return_value=rows) as query:
            degrees, _, watts, _ = cpu.CPUWorker().read_sensors()
        self.assertEqual((degrees, watts), (51, 33.2))
        query.assert_called_once()

    @patch.object(cpu.SensorClient, "read", return_value=([], "No service data"))
    def test_missing_sensor_retry_delay(self, _reader):
        with patch.object(cpu, "query", side_effect=OSError) as query:
            worker = cpu.CPUWorker()
            for _ in range(2):
                degrees, _, watts, _ = worker.read_sensors()
                self.assertIsNone(degrees)
                self.assertIsNone(watts)
            self.assertEqual(query.call_count, 2)
