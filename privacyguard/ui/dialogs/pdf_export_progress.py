"""Cooperative PDF export progress without sharing MuPDF objects with threads."""

import time

from PyQt6.QtCore import QEventLoop, Qt
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QProgressBar, QVBoxLayout


class PdfExportProgress(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("正在导出 PDF")
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(320)
        layout = QVBoxLayout(self)
        self.label = QLabel()
        self.bar = QProgressBar()
        layout.addWidget(self.label)
        layout.addWidget(self.bar)
        self._started = time.monotonic()
        self._last_update = 0.0

    def reject(self):
        """The final write and verification are an indivisible operation."""

    def advance(self, message, completed=0, total=0):
        now = time.monotonic()
        if now - self._last_update < .04 and self.label.text() == message:
            return
        self._last_update = now
        self.label.setText(message)
        self.bar.setRange(0, total)
        self.bar.setValue(completed)
        if now - self._started >= .35 and not self.isVisible():
            self.show()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
                                   | QEventLoop.ProcessEventsFlag.ExcludeSocketNotifiers)
