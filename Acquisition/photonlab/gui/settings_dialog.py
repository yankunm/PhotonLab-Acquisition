"""Proposed values are distinct from actual readback; Cancel is default."""
from PyQt5 import QtCore, QtWidgets
from .button_styles import style_button


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, capabilities, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Review and deliberately apply instrument settings')
        self.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        self.resize(800, 580)
        self.capabilities, self.fields = capabilities, {}
        layout = QtWidgets.QVBoxLayout(self)
        title = QtWidgets.QLabel('Actual readback → proposed values')
        title.setStyleSheet('font-size: 20px; font-weight: 600;')
        layout.addWidget(title)
        explanation = QtWidgets.QLabel('Select only the settings you intend to change. Applying may move the laser or alter detector response. '
                                      'By applying, you acknowledge physical laboratory supervision. Hardware write validation is pending. '
                                      'Cancel leaves the instrument unchanged.')
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        body = QtWidgets.QWidget()
        form = QtWidgets.QGridLayout(body)
        for column, text in enumerate(('Change', 'Parameter', 'Actual', 'Proposed')):
            form.addWidget(QtWidgets.QLabel(text), 0, column)
        for row, spec in enumerate(capabilities['editable'], 1):
            selected = QtWidgets.QCheckBox()
            actual = capabilities['actual'][spec.key]
            if spec.kind == 'bool':
                edit = QtWidgets.QCheckBox('Enabled')
                edit.setChecked(bool(actual))
            elif spec.kind == 'int':
                edit = QtWidgets.QSpinBox()
                edit.setRange(int(spec.minimum), int(spec.maximum))
                edit.setValue(int(actual))
            else:
                edit = QtWidgets.QDoubleSpinBox()
                edit.setDecimals(9)
                edit.setRange(spec.minimum if spec.minimum is not None else -1e12,
                              spec.maximum if spec.maximum is not None else 1e12)
                edit.setValue(float(actual))
                edit.setSuffix(' ' + spec.unit if spec.unit else '')
            edit.wheelEvent = lambda event: event.ignore()
            edit.setEnabled(False)
            selected.toggled.connect(edit.setEnabled)
            label = QtWidgets.QLabel(spec.label)
            label.setToolTip(spec.key + '\n' + spec.source)
            actual_label = QtWidgets.QLabel(str(actual) + (' ' + spec.unit if spec.unit else ''))
            actual_label.setTextFormat(QtCore.Qt.PlainText)
            for column, widget in enumerate((selected, label, actual_label, edit)):
                form.addWidget(widget, row, column)
            self.fields[spec.key] = selected, edit, spec
        form.setColumnStretch(3, 1)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        unsupported = QtWidgets.QPlainTextEdit()
        unsupported.setReadOnly(True)
        unsupported.setPlainText('\n'.join(f'{key}: {reason}' for key, reason in capabilities['unavailable'].items()))
        unsupported.setMaximumHeight(90)
        layout.addWidget(unsupported)
        self.error = QtWidgets.QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet('color: #b93c3c;')
        layout.addWidget(self.error)
        buttons = QtWidgets.QHBoxLayout()
        cancel, self.apply_button = QtWidgets.QPushButton('Cancel'), QtWidgets.QPushButton('Apply selected changes')
        style_button(cancel, 'stop')
        style_button(self.apply_button, 'go')
        cancel.setDefault(True)
        self.apply_button.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self.apply_button.clicked.connect(self.validate_and_accept)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(self.apply_button)
        layout.addLayout(buttons)

    def proposed(self):
        return {key: (edit.isChecked() if spec.kind == 'bool' else edit.value())
                for key, (selected, edit, spec) in self.fields.items() if selected.isChecked()}

    def validate_and_accept(self):
        from photonlab.instruments.settings import validate_request
        try:
            validate_request(self.proposed(), self.capabilities['editable'])
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()
