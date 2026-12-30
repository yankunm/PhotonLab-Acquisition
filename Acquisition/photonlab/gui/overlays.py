"""Window-modal transactional advanced configuration; no hardware operations."""
from PyQt5 import QtCore, QtWidgets
from .button_styles import style_button


class AdvancedSettingsDialog(QtWidgets.QDialog):
    def __init__(self, parent, body):
        super().__init__(parent)
        self.owner = parent
        self.setWindowTitle('Advanced acquisition settings')
        self.setWindowModality(QtCore.Qt.WindowModal)
        self.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        self.resize(680, 470)
        layout = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel('Review acquisition parameters. Apply / Done keeps changes; Cancel restores every original value. No instrument command is sent.')
        note.setWordWrap(True)
        layout.addWidget(note)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        body.show()
        layout.addWidget(scroll, 1)
        self.fields = body.findChildren(QtWidgets.QAbstractSpinBox)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Apply | QtWidgets.QDialogButtonBox.Cancel)
        self.buttons.button(self.buttons.Apply).setText('Apply / Done')
        style_button(self.buttons.button(self.buttons.Apply), 'go')
        style_button(self.buttons.button(self.buttons.Cancel), 'stop')
        self.buttons.button(self.buttons.Apply).clicked.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.original = {}

    def open_review(self):
        controller = getattr(self.owner, 'controller', None)
        if controller and (controller.running or controller.confirming or controller.editing or controller.shutting_down):
            return
        if self.isVisible():
            self.raise_()
            return
        self.original = {field: field.value() for field in self.fields}
        screen = self.screen().availableGeometry()
        self.resize(min(720, screen.width()-40), min(500, screen.height()-60))
        self.open()

    def reject(self):
        for field, value in self.original.items():
            field.setValue(value)
        super().reject()
