import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core import error_log as logs


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.enterContext(patch.object(logs, "log_directory", return_value=self.folder))
        self.enterContext(patch.object(logs._log, "handlers", []))
        self.enterContext(patch.object(logs, "_recent", logs.OrderedDict()))
        self.previous = self.enterContext(patch.object(sys, "excepthook", Mock()))
        self.thread_hook = self.enterContext(patch.object(threading, "excepthook", Mock()))
        self.addCleanup(self.close_handlers)

    def close_handlers(self):
        for handler in logs._log.handlers:
            handler.close()

    def read(self):
        return (self.folder / "errors.log").read_text(encoding="utf-8")

    def test_private_messages_and_repetitions(self):
        self.assertTrue(logs.install_logging())
        self.assertTrue(logs.install_logging())
        for _ in range(10):
            try:
                raise ValueError("private filename and command")
            except ValueError:
                logs.log_error()
        self.assertEqual(self.read().count("ValueError"), 1)
        self.assertNotIn("private", self.read())

    def test_unhandled_error_keeps_default_hook(self):
        logs.install_logging()
        try:
            raise RuntimeError("private")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
        self.previous.assert_called_once()
        self.assertIn("unhandled | RuntimeError", self.read())

    def test_worker_failure(self):
        logs.install_logging()

        def fail():
            raise LookupError("private")

        thread = threading.Thread(target=fail)
        thread.start()
        thread.join()
        self.thread_hook.assert_called_once()
        self.assertIn("thread | LookupError", self.read())

    def test_unwritable_directory(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError):
            self.assertFalse(logs.install_logging())
        self.assertIs(sys.excepthook, self.previous)

    def test_rotation(self):
        with patch.object(logs, "MAX_BYTES", 100), patch.object(logs, "_INTERVAL", 0):
            logs.install_logging()
            for _ in range(15):
                try:
                    raise OSError()
                except OSError:
                    logs.log_error()
        self.assertEqual(len(list(self.folder.glob("errors.log*"))), logs.BACKUPS + 1)
