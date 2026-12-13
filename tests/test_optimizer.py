"""Regression tests. Never change real power plans or delete user files."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from core import cleaner, performance_manager as power, system_info, gpu_manager
from core.startup_manager import get_startup_protection
from ui.file_review import FileReview


class CleanerTests(unittest.TestCase):
    def test_missing_and_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertTrue(cleaner.scan_directory(root)["available"])
            self.assertEqual(cleaner.scan_directory(root / "absent")["reason"], "missing")

    def test_denied(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(os, "scandir", side_effect=PermissionError()):
                self.assertEqual(cleaner.scan_directory(Path(folder))["reason"], "denied")

    def test_outside_folder(self):
        ok, _ = cleaner.validate_cleanup_file("Temporary Files", {"path": "C:/outside.tmp"})
        self.assertFalse(ok)

    def test_filtered_selection(self):
        app = QApplication.instance() or QApplication([])
        files = [dict(name=x, path=x, size=i) for i, x in enumerate(["a.tmp", "b.tmp"], 1)]
        dialog = FileReview("Test", dict(files=2, size=3, file_list=files))
        dialog.deselect_button.click()
        dialog.filter_files("B.tmp")
        dialog.select_button.click()
        dialog.filter_files("")
        self.assertEqual(dialog.model.selected_paths, {"b.tmp"})
        dialog.reject()


class HardwareTests(unittest.TestCase):
    def test_missing_memory(self):
        with patch.object(system_info, "run_powershell", return_value="null"):
            self.assertIsNone(system_info.get_memory_specs()["total"])

    def test_partial_storage(self):
        with patch.object(system_info, "run_powershell", return_value='[{"Size":1000000000},{"Size":null}]'):
            data = system_info.get_storage_specs()
            self.assertEqual(data["known_total"], 1)
            self.assertIsNone(data["total"])

    def test_integrated_gpu(self):
        card = dict(luid="test", name="Integrated", manufacturer="Intel",
                    dedicated_memory=0, shared_memory=1000, software_adapter=False)
        with patch.object(gpu_manager, "get_dxgi_adapters", return_value=[card]), patch.object(
            gpu_manager, "get_windows_gpu_sensors", return_value={}
        ):
            result = gpu_manager.get_universal_gpu_metrics(dict(metrics=[], memory={}))
            self.assertIsNone(result[0]["usage"])


class ProtectionTests(unittest.TestCase):
    def test_run_once(self):
        self.assertTrue(get_startup_protection({"source": "RunOnce"}))

    def test_power_restore(self):
        a, b = "0" * 8 + "-0000-0000-0000-000000000001", "0" * 8 + "-0000-0000-0000-000000000002"
        data = dict(active_guid=a, plans=[dict(guid=g, display_name=g) for g in (a, b)])
        def switch(cmd, guid):
            self.assertEqual(cmd, "/setactive")
            data["active_guid"] = guid
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder), patch.object(
            power, "get_power_plans", return_value=data
        ), patch.object(power, "run_powercfg", side_effect=switch):
            self.assertFalse(power.set_power_plan(a)["changed"])
            power.set_power_plan(b)
            record = power.power_history()[0]
            power.set_power_plan(a, restore_id=record["id"])
            self.assertEqual(data["active_guid"], a)
            with self.assertRaises(ValueError):
                power.set_power_plan(a, restore_id=record["id"])


if __name__ == "__main__":
    unittest.main()
