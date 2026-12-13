"""Regression tests for the CPU reader protocol. No real elevation or hardware access."""
import json
import struct
import unittest
from unittest.mock import patch

from core import cpu_sensors as sensors
from core.workers import cpu_worker

TEMP = ["/amdcpu/0/temperature/0", "Core (Tctl/Tdie)", 67.5]
POWER = ["/amdcpu/0/power/0", "Package", 43.2]


def frame(obj, version=2):
    data = json.dumps(obj).encode()
    return struct.pack("<II", version, len(data)) + data


class SensorTests(unittest.TestCase):
    def test_bad_frame(self):
        for raw in (bytes(8), struct.pack("<II", 2, 65536), frame({}, 1),
                    frame([]), frame({"rows": None}), struct.pack("<II", 2, 1) + b"!"):
            self.assertIsNone(sensors.decode_frame(raw))

    def test_corrupt_rows(self):
        data = {"rows": [TEMP, [1, "a", 9], [], ["id", "n", True],
                         ["id", "n", float("nan")], ["id", "n", float("inf")]]}
        self.assertEqual(sensors.decode_frame(frame(data))[1], [TEMP])

    def client(self):
        client = sensors.SensorClient()
        client.enabled = True
        return client

    def test_no_stale_measurements(self):
        client = self.client()
        with patch.object(sensors, "snapshot", side_effect=[
            frame({"rows": [TEMP]}), frame({"rows": [TEMP]}),
            frame({"rows": [POWER]}, 4), frame({"error": "failed"}, 6)
        ]), patch.object(sensors, "monotonic", side_effect=[10, 20, 21, 39, 40]):
            self.assertEqual(client.read()[0], [TEMP])
            self.assertEqual(client.read()[0], [])
            self.assertIn("reconnecting", client.read()[1])
            self.assertEqual(client.read()[0], [POWER])
            self.assertEqual(client.read()[0], [])

    def test_no_opt_in(self):
        with patch.object(sensors.sys, "frozen", True, create=True), \
             patch.object(sensors.Path, "is_file", return_value=False), \
             patch.object(sensors, "snapshot") as poll, \
             patch.object(sensors, "ensure_service") as start:
            sensors.SensorClient().read()
            poll.assert_not_called()
            start.assert_not_called()

    def test_offline_service_is_started_without_elevating(self):
        client = self.client()
        with patch.object(sensors, "snapshot", side_effect=[None, None, frame({"rows": [POWER]})]), \
             patch.object(sensors, "ensure_service") as start:
            self.assertEqual(client.read()[0], [])
            self.assertEqual(client.read()[0], [])
            self.assertEqual(client.read()[0], [POWER])
            start.assert_called_once()

    def test_reconnect_after_idle(self):
        client = self.client()
        with patch.object(sensors, "snapshot", side_effect=[
            frame({"rows": [TEMP]}), None, frame({"rows": [POWER]})
        ]), patch.object(sensors, "ensure_service") as start:
            self.assertEqual(client.read()[0], [TEMP])
            self.assertEqual(client.read()[0], [])
            self.assertEqual(client.read()[0], [POWER])
            start.assert_called_once()

    def test_failed_service_is_rate_limited(self):
        with patch.object(sensors, "snapshot", return_value=None), \
             patch.object(sensors, "ensure_service", side_effect=PermissionError) as start:
            client = self.client()
            for _ in range(3):
                self.assertIn("Setup", client.read()[1])
            start.assert_called_once()

    def test_service_permissions_and_cleanup(self):
        api = sensors.win32service
        for state in (api.SERVICE_RUNNING, api.SERVICE_STOPPED, api.SERVICE_START_PENDING):
            with patch.object(sensors, "win32service", wraps=api) as scm:
                for attr in ("SERVICE_START", "SERVICE_QUERY_STATUS", "SC_MANAGER_CONNECT", "SERVICE_STOPPED"):
                    setattr(scm, attr, getattr(api, attr))
                scm.OpenSCManager.return_value = "manager"
                scm.OpenService.return_value = "service"
                scm.QueryServiceStatus.return_value = (0, state)
                scm.StartService.return_value = None
                scm.CloseServiceHandle.return_value = None
                sensors.ensure_service()
                scm.OpenService.assert_called_once_with("manager", "PCOptimizerCpuReader",
                                                        api.SERVICE_START | api.SERVICE_QUERY_STATUS)
                self.assertEqual(scm.StartService.call_count, int(state == api.SERVICE_STOPPED))
                self.assertEqual(scm.CloseServiceHandle.call_count, 2)

    def test_torn_frame(self):
        self.assertIsNone(sensors.decode_frame(b""))
        self.assertIsNone(sensors.decode_frame(frame({"rows": [TEMP]})[:-1]))

    def test_complete_frame_avoids_wmi(self):
        worker = cpu_worker.CPUWorker()
        with patch.object(worker.reader, "read", return_value=([TEMP, POWER], "")), \
             patch.object(cpu_worker, "query") as query:
            self.assertEqual(worker.read_sensors()[::2], (67.5, 43.2))
            query.assert_not_called()

    def test_partial_frame_preserves_temperature(self):
        worker = cpu_worker.CPUWorker()
        fallback = [[TEMP[0], TEMP[1], 70.0], POWER]
        with patch.object(worker.reader, "read", return_value=([TEMP], "")), \
             patch.object(cpu_worker, "query", return_value=fallback):
            self.assertEqual(worker.read_sensors()[::2], (67.5, 43.2))

    def test_driver_reporting_zero_is_not_a_measurement(self):
        worker = cpu_worker.CPUWorker()
        rows = [[TEMP[0], TEMP[1], 0], [POWER[0], POWER[1], 0]]
        with patch.object(worker.reader, "read", return_value=(rows, "No reading")), \
             patch.object(cpu_worker, "query", return_value=[]):
            self.assertEqual(worker.read_sensors(), (None, "No reading", None, "No reading"))
