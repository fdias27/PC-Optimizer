from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class Restore(QWidget):
    def __init__(self, navigate):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.setSpacing(14)
        layout.addWidget(QLabel("SYSTEM RECOVERY", objectName="tag"))
        layout.addWidget(QLabel("Restore", objectName="heading"))
        note = QLabel("Review changes made by PC Optimizer and access the original recovery tools.")
        note.setWordWrap(True)
        layout.addWidget(note)
        for title, desc, target, action in (
            ("Power Plans", "Restore the previous supported power plan after confirmation.", "Performance", "Restore Previous"),
            ("Startup Applications", "Review startup changes and restore eligible entries from Startup History.", "Startup", "Startup History"),
            ("Windows Services", "Review service history and restore supported startup changes.", "Performance", "Service History"),
            ("Cleanup History", "Review cleanup reports. Permanently deleted files cannot be recovered here.", "Cleaner", "Open History"),
        ):
            card = QFrame(objectName="card")
            row = QHBoxLayout(card)
            row.setContentsMargins(20, 16, 20, 16)
            labels = QVBoxLayout()
            labels.addWidget(QLabel(title, objectName="name"))
            text = QLabel(desc)
            text.setWordWrap(True)
            labels.addWidget(text)
            row.addLayout(labels, 1)
            button = QPushButton(action)
            button.setMinimumWidth(152)
            button.clicked.connect(lambda checked=False, t=target, a=action:navigate(t, a))
            row.addWidget(button)
            layout.addWidget(card)
        points = QPushButton("System Restore Points")
        points.clicked.connect(self.open_points)
        layout.addWidget(points)
        history = QPushButton("Activity History")
        history.clicked.connect(self.open_activity)
        layout.addWidget(history)
        layout.addStretch()
        self.setStyleSheet("""
            QLabel {color:#B5B1C9;font-size:13px;}
            QLabel#tag {color:#A78BFA;font:bold 11px 'Segoe UI';}
            QLabel#heading {color:white;font:bold 28px 'Segoe UI';}
            QLabel#name {color:white;font:bold 16px 'Segoe UI';}
            QFrame#card {background:#171522;border:1px solid #393348;border-radius:12px;}
            QPushButton {background:#302841;color:white;border:1px solid #51436B;border-radius:8px;padding:10px 16px;font-weight:bold;}
            QPushButton:hover {background:#49376A;}
        """)

    def open_activity(self):
        from ui.activity_dialog import ActivityDialog
        dialog = ActivityDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_points(self):
        from ui.restore_points_dialog import RestorePointsDialog
        dialog = RestorePointsDialog(self)
        dialog.exec()
        dialog.deleteLater()
