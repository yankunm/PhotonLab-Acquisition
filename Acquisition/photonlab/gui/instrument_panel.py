from .button_styles import style_button
import json
from PyQt5 import QtCore, QtWidgets


class InstrumentPanel(QtWidgets.QGroupBox):
    edit_requested = QtCore.pyqtSignal()

    def __init__(self, title):
        super().__init__(title)

        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding,
            QtWidgets.QSizePolicy.Maximum
        )

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        header = QtWidgets.QHBoxLayout()

        self.status = QtWidgets.QLabel("Disconnected")
        self.status.setWordWrap(True)

        header.addWidget(self.status, 1)

        self.connect_button = QtWidgets.QPushButton("Connect")
        self.disconnect_button = QtWidgets.QPushButton("Disconnect")
        self.refresh_button = QtWidgets.QPushButton("Refresh")

        style_button(self.connect_button, "go")
        style_button(self.disconnect_button, "stop")
        style_button(self.refresh_button, "neutral")


        header.addWidget(self.connect_button)
        header.addWidget(self.disconnect_button)
        header.addWidget(self.refresh_button)

        layout.addLayout(header)

        self.details_button = QtWidgets.QToolButton()
        self.details_button.setText("Actual instrument settings")
        self.details_button.setCheckable(True)
        self.details_button.setChecked(False)
        self.details_button.setArrowType(QtCore.Qt.RightArrow)
        self.details_button.setToolButtonStyle(
            QtCore.Qt.ToolButtonTextBesideIcon
        )

        layout.addWidget(self.details_button)

        self.table = QtWidgets.QTableWidget(0, 2)

        self.table.setHorizontalHeaderLabels(
            ["Parameter", "Actual value"]
        )

        self.table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch
        )

        self.table.verticalHeader().setVisible(False)

        self.table.setEditTriggers(
            QtWidgets.QAbstractItemView.NoEditTriggers
        )

        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(120)
        self.table.setMaximumHeight(220)

        layout.addWidget(self.table)

        self.table.hide()
        self.edit_button = QtWidgets.QPushButton('Edit supported settings…')
        style_button(self.edit_button, 'neutral')
        self.edit_button.setToolTip('Read capabilities and actual settings first. No write occurs until Apply.')
        self.edit_button.clicked.connect(self.edit_requested.emit)
        self.edit_button.hide()
        layout.addWidget(self.edit_button)

        self.details_button.toggled.connect(
            self.toggle_details
        )

        self.set_connected(False)

    def toggle_details(self, expanded):
        self.table.setVisible(expanded)
        self.edit_button.setVisible(expanded)

        self.details_button.setArrowType(
            QtCore.Qt.DownArrow if expanded
            else QtCore.Qt.RightArrow
        )

        self.updateGeometry()

    def set_connected(self, connected):
        self.connect_button.setEnabled(not connected)
        self.disconnect_button.setEnabled(connected)
        self.refresh_button.setEnabled(connected)
        if hasattr(self, 'edit_button'):
            self.edit_button.setEnabled(connected)

        self.status.setText(
            "Connected" if connected else "Disconnected"
        )

        self.status.setStyleSheet(
            "color: #32b878; font-weight: bold;"
            if connected else
            "color: #888888;"
        )

        if not connected:
            self.table.setRowCount(0)

    def update_settings(self, settings):
        self.table.setRowCount(len(settings))

        for row, (name, value) in enumerate(settings.items()):

            if isinstance(value, dict):
                value = json.dumps(value)

            elif isinstance(value, float):
                value = f"{value:.10g}"

            self.table.setItem(
                row, 0,
                QtWidgets.QTableWidgetItem(str(name))
            )

            self.table.setItem(
                row, 1,
                QtWidgets.QTableWidgetItem(str(value))
            )

    def show_error(self, message):
        self.status.setText(str(message))
        self.status.setStyleSheet("color: #e05252;")
        self.table.setRowCount(0)
