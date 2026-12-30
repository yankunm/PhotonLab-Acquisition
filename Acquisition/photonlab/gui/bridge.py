from PyQt5.QtCore import QObject, pyqtSignal


from PyQt5.QtCore import Qt
from threading import Lock


class EventBridge(QObject):

    event_received = pyqtSignal(str, object)
    error_received = pyqtSignal(str)
    task_finished = pyqtSignal()
    wake = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._live, self._queued, self._lock = {}, False, Lock()
        self.wake.connect(self._drain, Qt.QueuedConnection)

    def _drain(self):
        with self._lock:
            live = self._live
            self._live, self._queued = {}, False
        for (event, _), details in live.items():
            self.event_received.emit(event, details)

    def publish(self, event, details):
        if event in ('sample', 'monitor_sample', 'monitor_scope', 'scan_progress', 'settling_update'):
            key = event, details.get('instrument', '')
            with self._lock:
                self._live[key] = details
                queued = self._queued
                self._queued = True
            if not queued:
                self.wake.emit()
            return
        self.event_received.emit(event, details)

    def error(self, message):
        self.error_received.emit(str(message))

    def finished(self):
        self.task_finished.emit()
