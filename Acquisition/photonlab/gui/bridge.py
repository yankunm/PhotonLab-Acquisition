from PyQt5.QtCore import QObject, pyqtSignal


class EventBridge(QObject):

    event_received = pyqtSignal(str, object)
    error_received = pyqtSignal(str)
    task_finished = pyqtSignal()

    def publish(self, event, details):
        self.event_received.emit(event, details)

    def error(self, message):
        self.error_received.emit(str(message))

    def finished(self):
        self.task_finished.emit()
