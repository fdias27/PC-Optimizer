"""Offscreen regression tests for the process table. Never start the live monitor."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ui.processes import MemoryDelegate, Processes


class ProcessTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch.object(Processes, "update_processes"))
        self.page = Processes()
        self.addCleanup(self.close_page)
        self.page.resize(1050, 760)
        self.page.show()
        self.page.timer.stop()
        self.rows = [dict(name=f"demo{i}.exe", pid=i + 10, path=None,
                          created_at=i, cpu=0.0, memory=i + 1.0) for i in range(600)]
        self.page.populate_table(self.rows)
        self.app.processEvents()
        self.bar = self.page.table.verticalScrollBar()

    def close_page(self):
        self.page.close()
        self.page.deleteLater()
        self.app.processEvents()

    def test_sort_and_expand_during_refresh(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        from ui.processes import ProcessSnapshot

        table = self.page.table
        header = table.header()
        rows = [dict(row, name=f"group{i // 3}.exe", cpu=float(i % 11))
                for i, row in enumerate(self.rows)]
        self.page.populate_table(ProcessSnapshot(rows, "Grouped"))
        self.app.processEvents()
        for col in (2, 3, 2):
            self.page.scroll_idle.stop()
            QTest.mouseClick(header.viewport(), Qt.LeftButton,
                             pos=QPoint(header.sectionViewportPosition(col) + 20, 10))
            self.assertTrue(self.page.scroll_idle.isActive())
            self.assertEqual(header.sortIndicatorSection(), col)
            values = [table.topLevelItem(i).data(col, Qt.DisplayRole)
                      for i in range(table.topLevelItemCount())]
            self.assertEqual(values, sorted(values, reverse=header.sortIndicatorOrder() == Qt.DescendingOrder))
        parent = table.topLevelItem(0)
        for expanded in (True, False, True):
            self.page.scroll_idle.stop()
            parent.setExpanded(expanded)
            self.assertTrue(self.page.scroll_idle.isActive())
            self.page.receive_snapshot(ProcessSnapshot(rows, "Grouped"))
        latest = ProcessSnapshot([dict(row, cpu=2.0) for row in rows], "Grouped")
        self.page.receive_snapshot(latest)
        self.assertIs(self.page.pending_snapshot, latest)
        self.page.scroll_idle.stop()
        self.page.resume_updates()
        self.assertIs(self.page.last_processes, latest)
        self.assertTrue(parent.isExpanded())
        self.assertEqual(parent.data(2, Qt.DisplayRole), 6.0)

    def test_drag_defers_updates_and_keeps_latest(self):
        self.assertGreater(self.bar.maximum(), 100)
        self.bar.setSliderDown(True)
        for i in range(1, 21):
            self.bar.setSliderPosition(5 * i)
            latest = [dict(row, cpu=float(i)) for row in self.rows]
            self.page.receive_snapshot(latest)
            self.assertIs(self.page.last_processes, self.rows)
            self.assertEqual(self.bar.value(), 5 * i)
        self.bar.setSliderDown(False)
        self.assertTrue(self.page.scroll_idle.isActive())
        self.page.scroll_idle.stop()
        self.page.resume_updates()
        self.app.processEvents()
        self.assertIs(self.page.last_processes, latest)
        self.assertEqual(self.bar.value(), 100)
        self.assertIsNone(self.page.pending_snapshot)

    def test_filter_and_clear(self):
        self.page.search.setText("DEMO42.EXE")
        visible = [item.text(0) for item in self.page.group_items.values() if not item.isHidden()]
        self.assertEqual(visible, ["demo42.exe"])
        self.page.search.clear()
        self.assertFalse(any(item.isHidden() for item in self.page.group_items.values()))

    def test_reused_pid_drops_selection(self):
        item = self.page.table.topLevelItem(0)
        self.page.table.setCurrentItem(item)
        pid = self.page.get_selected_process()["pid"]
        self.page.populate_table([dict(row, created_at=-1) if row["pid"] == pid else row
                                  for row in self.rows])
        self.assertIsNone(self.page.get_selected_process())
        self.assertFalse(self.page.end_button.isEnabled())

    def test_group_and_ungroup(self):
        pair = [dict(row, name="demo.exe") for row in self.rows[:2]]
        self.page.populate_table(pair)
        group = self.page.table.topLevelItem(0)
        self.assertEqual(group.childCount(), 2)
        self.assertEqual(group.data(3, Qt.DisplayRole), 3.0)
        self.page.change_view("Individual")
        self.assertEqual(self.page.table.topLevelItemCount(), 2)

    def test_hidden_page_discards_pending_data(self):
        self.page.pause_updates()
        self.page.receive_snapshot(self.rows[:10])
        self.page.hide()
        self.assertIsNone(self.page.pending_snapshot)
        self.assertFalse(self.page.scroll_idle.isActive())

    def test_memory_labels(self):
        delegate = MemoryDelegate(self.page)
        self.assertEqual(delegate.displayText(512, None), "512.0 MB")
        self.assertEqual(delegate.displayText(2048, None), "2.00 GB")

    def test_prepared_snapshot_after_view_change(self):
        from ui.processes import ProcessSnapshot
        pending = ProcessSnapshot(self.rows, "Grouped")
        self.page.change_view("Individual")
        self.page.receive_snapshot(pending)
        self.page.scroll_idle.stop()
        self.page.resume_updates()
        self.assertIn("pid:10", self.page.group_items)

    def test_group_reused_when_another_process_exits(self):
        from ui.processes import ProcessSnapshot
        rows = [dict(r, name="demo.exe") for r in self.rows[:3]] + self.rows[3:6]
        self.page.populate_table(ProcessSnapshot(rows, "Grouped"))
        parent = self.page.group_items["demo.exe"]
        child = parent.children_by_pid[10]
        rows[0] = dict(rows[0], memory=77.)
        self.page.populate_table(ProcessSnapshot(rows[:-1], "Grouped"))
        self.assertIs(parent.children_by_pid[10], child)
        self.assertEqual(child.data(3, Qt.DisplayRole), 1.)
        parent.setExpanded(True)
        self.assertEqual(child.data(3, Qt.DisplayRole), 77.)
        self.assertEqual(parent.data(3, Qt.DisplayRole), 82.)

    def test_closed_group_uses_latest_sample_on_expansion(self):
        rows = [dict(r, name="demo.exe") for r in self.rows[:4]]
        self.page.populate_table(rows)
        parent = self.page.group_items["demo.exe"]
        child = parent.children_by_pid[10]
        for cpu in (5., 12.):
            rows[0] = dict(rows[0], cpu=cpu, memory=cpu * 2)
            self.page.populate_table(rows)
        self.assertEqual(parent.data(2, Qt.DisplayRole), 12.)
        self.assertEqual(child.data(2, Qt.DisplayRole), 0.)
        parent.setExpanded(True)
        self.assertEqual(child.data(2, Qt.DisplayRole), 12.)
        self.assertEqual(child.data(3, Qt.DisplayRole), 24.)
        parent.setExpanded(False)
        self.page.populate_table([dict(r, cpu=8.) for r in rows])
        self.page.populate_table(rows[1:])
        parent.setExpanded(True)
        self.assertNotIn(10, parent.children_by_pid)
        self.assertEqual(parent.childCount(), 3)

    def test_expanded_group_stays_live_during_pid_churn(self):
        rows = [dict(r, name="demo.exe") for r in self.rows[:30]]
        self.page.populate_table(rows)
        group = self.page.group_items["demo.exe"]
        group.setExpanded(True)
        self.page.table.sortItems(2, Qt.DescendingOrder)
        for k in range(5):
            rows = [dict(row, cpu=float(k)) for row in rows[1:]] + [
                dict(rows[0], pid=5000+k, created_at=100+k, cpu=90.)]
            self.page.populate_table(rows)
            self.app.processEvents()
            self.assertEqual(set(group.children_by_pid), {r["pid"] for r in rows})
            self.assertEqual(group.childCount(), len(rows))
            self.assertEqual(group.child(0).data(1, Qt.DisplayRole), 5000+k)
            self.assertEqual(group.children_by_pid[39].data(2, Qt.DisplayRole), k)

    def test_icon_fetch_waits_for_completion_without_polling(self):
        from PySide6.QtGui import QImage
        self.page.pending_icons = {"first": [], "second": []}
        self.page.scroll_idle.stop()
        self.page.icon_timer.start()
        with patch("ui.processes.QThreadPool") as pool:
            self.page.load_next_icon()
            pool.globalInstance.return_value.start.assert_called_once()
            self.assertFalse(self.page.icon_timer.isActive())
            self.page.icon_loaded("first", QImage())
            self.assertTrue(self.page.icon_timer.isActive())
            self.page.load_next_icon()
            self.page.icon_loaded("second", QImage())
            self.assertFalse(self.page.icon_timer.isActive())

    def test_brief_dashboard_revisit_does_not_restart_workers(self):
        from ui.dashboard import Dashboard
        with patch.object(Dashboard, "update_metrics") as refresh:
            page = Dashboard()
            self.addCleanup(page.deleteLater)
            page.show()
            refresh.assert_called_once()
            page.hide()
            page.show()
            self.assertTrue(page.resume_timer.isActive())
            page.hide()
            self.assertFalse(page.resume_timer.isActive())
            self.assertFalse(page.timer.isActive())
            refresh.assert_called_once()
