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

        self.table = QtWidgets.QTableWidget(0, 4)

        self.table.setHorizontalHeaderLabels(
            ["Parameter", "Actual value (read-only)", "Unit", "Group"]
        )

        self.table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch
        )

        for column in (2,3):
            self.table.horizontalHeader().setSectionResizeMode(column, QtWidgets.QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)

        self.table.setEditTriggers(
            QtWidgets.QAbstractItemView.NoEditTriggers
        )

        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(120)
        self.table.setMaximumHeight(220)

        self.settings_window = QtWidgets.QDialog(self)
        self.settings_window.setWindowTitle(title + ' — actual instrument settings')
        self.settings_window.resize(920, 650)
        self.settings_window.setMinimumSize(560, 360)
        self.settings_layout = QtWidgets.QVBoxLayout(self.settings_window)
        info = QtWidgets.QLabel('Read-only actual snapshot. Refresh requests new readback; editing requires a separate deliberate Apply.')
        info.setWordWrap(True)
        self.settings_layout.addWidget(info)
        self.settings_layout.addWidget(self.table, 1)
        self.table.setMaximumHeight(16777215)
        self.table.setWordWrap(True)
        self.details_button.setCheckable(False)

        self.table.hide()
        self.edit_button = QtWidgets.QPushButton('Edit supported settings…')
        style_button(self.edit_button, 'neutral')
        self.edit_button.setToolTip('Read capabilities and actual settings first. No write occurs until Apply.')
        self.edit_button.clicked.connect(self.edit_requested.emit)
        self.edit_button.hide()
        row = QtWidgets.QHBoxLayout()
        self.inspection_refresh = QtWidgets.QPushButton('Refresh actual values')
        style_button(self.inspection_refresh, 'neutral')
        self.inspection_refresh.clicked.connect(self.refresh_button.click)
        close = QtWidgets.QPushButton('Close')
        style_button(close, 'neutral')
        close.clicked.connect(self.settings_window.reject)
        row.addWidget(self.inspection_refresh)
        row.addWidget(self.edit_button)
        row.addStretch()
        row.addWidget(close)
        self.settings_layout.addLayout(row)

        self.details_button.clicked.connect(
            self.toggle_details
        )

        self.set_connected(False)

    def toggle_details(self, expanded):
        self.table.show()
        self.edit_button.show()
        screen = self.screen().availableGeometry()
        self.settings_window.resize(min(960, screen.width()-40), min(700, screen.height()-60))
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def set_connected(self, connected):
        self.connect_button.setEnabled(not connected)
        self.disconnect_button.setEnabled(connected)
        self.refresh_button.setEnabled(connected)
        self.inspection_refresh.setEnabled(connected)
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

        for row, (name, value) in enumerate(sorted(settings.items(), key=lambda item: item[0].split(':')[0])):
            unit = ('nm/s' if name.endswith(':speed') or ':speed-' in name else
                    'nm' if 'wavelength' in name or 'scan-begin' in name or 'scan-end' in name or 'stepsize' in name or name.endswith('_nm') else
                    's' if 'duration' in name or name.endswith('_s') else
                    'A/W' if name.endswith('_A_W') else 'W' if name.endswith('_W') else 'A' if name.endswith('_A') else
                    'native units' if name == 'scope:timescale' else '')
            group = name.split(':')[0] if ':' in name else ('Identity' if 'identity' in name or name in ('firmware','controller') else 'Meter / diagnostics')
            self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(unit))
            self.table.setItem(row, 3, QtWidgets.QTableWidgetItem(group))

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
