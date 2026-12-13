"""Regression tests using synthetic processes, services and file metadata."""
import os
import sqlite3
import stat
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from core import cleaner, gaming_session, process_manager, service_manager
from core.network_monitor import rates


class ProcessSafety(unittest.TestCase):
    def setUp(self):
        self.target = Mock()
        self.target.create_time.return_value = 10
        self.target.name.return_value = "notepad.exe"
        self.target.exe.return_value = r"C:\Demo\notepad.exe"
        self.target.username.return_value = "User"
        self.owner = Mock()
        self.owner.username.return_value = "user"
        self.enterContext(patch.object(process_manager.psutil, "Process",
                                       side_effect=lambda pid=None: self.target if pid else self.owner))
        self.snapshot = dict(pid=os.getpid() + 10, created_at=10, path=self.target.exe())

    def blocked(self, **changes):
        with self.assertRaises(PermissionError):
            process_manager.end_process(self.snapshot | changes)
        self.target.terminate.assert_not_called()

    def test_system_and_self_protected(self):
        for pid in (0, 4, os.getpid()):
            self.blocked(pid=pid)

    def test_reused_pid(self):
        self.blocked(created_at=9)

    def test_different_owner(self):
        self.target.username.return_value = "Other"
        self.blocked()

    def test_unsupported_program(self):
        self.target.name.return_value = "unknown.exe"
        self.blocked()

    def test_missing_or_changed_path(self):
        for path in (None, r"D:\Other\notepad.exe"):
            self.blocked(path=path)

    def test_exit_before_termination(self):
        self.target.is_running.return_value = False
        self.blocked()

    def test_inconsistent_executable(self):
        self.target.exe.return_value = r"C:\Demo\other.exe"
        self.blocked(path=self.target.exe())

    def test_verified_target_only(self):
        process_manager.end_process(self.snapshot)
        self.target.terminate.assert_called_once_with()
        self.owner.terminate.assert_not_called()


class CleanupSafety(unittest.TestCase):
    def setUp(self):
        root = Path(r"C:\Sandbox\Cache")
        self.info = SimpleNamespace(st_file_attributes=0, st_mode=stat.S_IFREG,
                                    st_size=5, st_nlink=1, st_mtime_ns=1,
                                    st_mtime=0, st_dev=2, st_ino=3)
        self.enterContext(patch.object(cleaner, "get_cleanup_locations",
                                       return_value={"Temporary Files": root}))
        self.enterContext(patch.object(Path, "lstat", return_value=self.info))
        self.access = self.enterContext(patch.object(cleaner, "check_file_access",
                                                     return_value=(True, "")))
        self.file = dict(path=root / "demo.tmp", size=5, modified=1, device=2, inode=3)

    def check(self, **changes):
        return cleaner.validate_cleanup_file("Temporary Files", self.file | changes)

    def test_protected_files_never_opened(self):
        for flag in (stat.FILE_ATTRIBUTE_SYSTEM, stat.FILE_ATTRIBUTE_OFFLINE,
                     stat.FILE_ATTRIBUTE_READONLY):
            self.info.st_file_attributes = flag
            self.assertEqual(self.check(), (False, "Protected or offline file"))
        self.access.assert_not_called()

    def test_eligible_file(self):
        self.assertEqual(self.check(), (True, "Eligible"))

    def test_replaced_since_scan(self):
        for field in ("size", "modified", "device", "inode"):
            with self.subTest(field=field):
                self.assertEqual(self.check(**{field: 99}), (False, "File changed since scan"))
        self.access.assert_not_called()

    def test_multiple_links(self):
        self.info.st_nlink = 2
        self.assertEqual(self.check(), (False, "Multiple hard links"))

    def test_junction_in_parent(self):
        parent = SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(Path, "lstat", side_effect=[self.info, parent]):
            self.assertEqual(self.check(), (False, "Reparse point detected"))

    def test_recent_file(self):
        self.info.st_mtime = cleaner.time.time()
        self.assertEqual(self.check(), (False, "Recently modified"))

    def test_wrong_extension(self):
        self.assertEqual(self.check(path=self.file["path"].with_suffix(".docx")),
                         (False, "File type excluded"))

    def test_locked_file(self):
        self.access.return_value = False, "Locked"
        self.assertEqual(self.check(), (False, "Locked"))


class ServiceSafety(unittest.TestCase):
    def setUp(self):
        self.details = {"Status": "running", "Dependencies": "None",
                        "Active dependent services": "None", "Startup type": "manual"}
        self.enterContext(patch.object(service_manager, "get_service_details", return_value=self.details))
        self.record = self.enterContext(patch.object(service_manager, "record_change"))
        self.execute = self.enterContext(patch.object(service_manager, "run_elevated_sc"))

    def tearDown(self):
        self.execute.assert_not_called()
        self.record.assert_not_called()

    def test_unknown_service(self):
        with self.assertRaises(PermissionError):
            service_manager.control_service("Unknown", "stop")

    def test_invalid_operation(self):
        with self.assertRaises(PermissionError):
            service_manager.control_service("Spooler", "delete")

    def test_dependencies_block_changes(self):
        for key in ("Dependencies", "Active dependent services"):
            with patch.dict(self.details, {key: "Other"}), self.assertRaises(ValueError):
                service_manager.control_service("Spooler", "stop")

    def test_changed_status(self):
        with self.assertRaises(ValueError):
            service_manager.control_service("Spooler", "start")

    def test_disabled_startup(self):
        self.details.update({"Status": "stopped", "Startup type": "disabled"})
        with self.assertRaises(ValueError):
            service_manager.control_service("Spooler", "start")


class GamePriority(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE priorities(session_id, pid, created, executable, "
                        "boot, original, applied, state)")
        self.db.execute("INSERT INTO priorities VALUES (1, 23, 100, 'demo.exe', 42, 1, 2, 'Applied')")
        self.proc = Mock()
        self.proc.create_time.return_value = 100
        self.proc.exe.return_value = "demo.exe"
        self.enterContext(patch.object(gaming_session.psutil, "Process", return_value=self.proc))
        self.enterContext(patch.object(gaming_session.psutil, "boot_time", return_value=42))

    def restore(self):
        gaming_session.restore_priorities(self.db, 1)
        return self.db.execute("SELECT state FROM priorities").fetchone()[0]

    def test_reused_pid_untouched(self):
        self.proc.create_time.return_value = 200
        self.assertEqual(self.restore(), "Gone")
        self.proc.nice.assert_not_called()

    def test_user_change_preserved(self):
        self.proc.nice.return_value = 3
        self.assertEqual(self.restore(), "External priority kept")
        self.proc.nice.assert_called_once_with()

    def test_verified_restore(self):
        self.proc.nice.side_effect = [2, None, 1]
        self.assertEqual(self.restore(), "Restored")
        self.assertEqual(self.proc.nice.call_args_list, [call(), call(1), call()])

    def test_unconfirmed_restore(self):
        self.proc.nice.side_effect = [2, None, 2]
        with self.assertRaises(RuntimeError):
            self.restore()


class NetworkRates(unittest.TestCase):
    @staticmethod
    def sample(time, received, sent):
        return {"time": time, "adapters": {"LAN": {"received": received, "sent": sent}}}

    def test_megabits_per_second(self):
        self.assertEqual(rates(self.sample(1, 0, 0), self.sample(3, 2500000, 500000), "LAN"), (10, 2))

    def test_counter_reset(self):
        self.assertEqual(rates(self.sample(1, 80, 0), self.sample(2, 0, 125000), "LAN"), (None, 1))

    def test_missing_adapter(self):
        self.assertEqual(rates(self.sample(1, 0, 0), self.sample(2, 0, 0), "WiFi"), (None, None))

    def test_no_elapsed_time(self):
        self.assertEqual(rates(self.sample(1, 0, 0), self.sample(1, 8, 8), "LAN"), (None, None))
