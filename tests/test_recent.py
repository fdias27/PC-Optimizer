import base64
import pathlib
import re
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings

from core import internet_speed, preferences, restore_activity, restore_points


class RecentRegressionTests(unittest.TestCase):
    def test_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(pathlib.Path(folder) / "prefs.ini")
            with patch.object(preferences, "storage", side_effect=lambda:QSettings(path, QSettings.Format.IniFormat)):
                preferences.save_preferences("Network", False)
                preferences.save_monitoring_profile("Low resource")
                self.assertEqual(preferences.startup_page(), "Network")
                self.assertFalse(preferences.remember_window())
                self.assertEqual(preferences.monitoring_interval("processes"), 10000)
                with self.assertRaises(ValueError):
                    preferences.save_monitoring_profile("invalid")

    def test_restore_empty(self):
        with patch.object(restore_points, "run_powershell", return_value="[]"):
            self.assertEqual(restore_points.read_restore_points(), [])

    def test_restore_description_is_data(self):
        label = []
        def execute(command, **kwargs):
            encoded = re.search(r"FromBase64String\('([^']+)'\)", command).group(1)
            label.append(base64.b64decode(encoded).decode("utf-8"))
            self.assertNotIn("quoted; text", command)
        with patch.object(restore_points, "read_restore_points", side_effect=lambda: [{"Sequence":2, "Description":label[0]}] if label else []), patch.object(restore_points, "run_powershell", side_effect=execute):
            self.assertEqual(len(restore_points.create_restore_point("quoted; text ’ '")), 1)

    def test_restore_unverified(self):
        with patch.object(restore_points, "read_restore_points", return_value=[]), patch.object(restore_points, "run_powershell"):
            with self.assertRaises(RuntimeError):
                restore_points.create_restore_point("test")

    def test_restore_invalid(self):
        with patch.object(restore_points, "run_powershell") as run:
            with self.assertRaises(ValueError):
                restore_points.create_restore_point("")
            run.assert_not_called()

    def test_speed_median(self):
        with patch.object(internet_speed, "probe", return_value=20), patch.object(internet_speed, "measure", side_effect=[100, 500, 200, 40, 90, 50]):
            result, _, _, server = internet_speed.run_speed_test(chosen=internet_speed.SERVERS[0])
            self.assertEqual(result, {"download": 200, "upload": 50})
            self.assertEqual(server, internet_speed.SERVERS[0])

    def test_speed_unreachable(self):
        with patch.object(internet_speed, "probe", return_value=None):
            with self.assertRaises(OSError):
                internet_speed.select_server()

    def test_history_partial_failure(self):
        with patch.object(restore_activity, "power_history", side_effect=OSError("test")), patch.object(restore_activity, "get_startup_history", return_value=[]), patch.object(restore_activity, "service_history", return_value=[]), patch.object(restore_activity, "get_cleanup_history", return_value=[]):
            rows, warnings = restore_activity.read_activity()
            self.assertEqual(rows, [])
            self.assertEqual(len(warnings), 1)

if __name__ == "__main__":
    unittest.main()
