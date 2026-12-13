from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout,
)

from core.error_log import log_error
from core.game_profiles import GOALS, save_profile


class GameProfile(QDialog):
    def __init__(self, game, profile, parent):
        super().__init__(parent)
        self.game = game
        self.setWindowTitle("Game Details")
        self.resize(640, 380)
        self.setStyleSheet(parent.styleSheet() + "QDialog {background:#151322;}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        title = QLabel(game["name"], objectName="heading")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        location = QLabel(game["launcher"] + " | " + game["path"])
        location.setTextFormat(Qt.TextFormat.PlainText)
        location.setWordWrap(True)
        layout.addWidget(location)
        layout.addWidget(QLabel("Power plan preference"))
        self.goal = QComboBox()
        self.goal.addItems(GOALS)
        self.goal.setCurrentText(profile.get("goal", GOALS[0]))
        layout.addWidget(self.goal)
        layout.addWidget(QLabel("Game executable (optional for detected games)"))
        row = QHBoxLayout()
        self.exe = QLineEdit(profile.get("executable") or game.get("executable", ""))
        self.exe.setReadOnly(True)
        row.addWidget(self.exe, 1)
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        if game["launcher"] != "Manual":
            clear = QPushButton("Clear")
            clear.clicked.connect(self.exe.clear)
            row.addWidget(clear)
        else:
            browse.setEnabled(False)
        layout.addLayout(row)
        info = QLabel("Profiles are saved for future Gaming Mode sessions. Saving does not change Windows settings.")
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addStretch()
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton("Save Profile")
        save.clicked.connect(self.save)
        actions.addWidget(save)
        layout.addLayout(actions)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose game executable", self.game["path"], "Executables (*.exe)")
        if path:
            self.exe.setText(path)

    def save(self):
        try:
            save_profile(self.game, self.goal.currentText(), self.exe.text())
        except Exception as error:
            log_error()
            QMessageBox.warning(self, "Game Profile", str(error))
            return
        self.accept()
