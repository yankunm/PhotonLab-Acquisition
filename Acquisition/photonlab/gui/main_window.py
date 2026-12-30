from .button_styles import style_button
import time
from datetime import date
from pathlib import Path
from photonlab.local_config import get_config
from collections import deque

import numpy as np
import pyqtgraph as pg

from PyQt5 import QtCore, QtWidgets

from .instrument_panel import InstrumentPanel
from .bridge import EventBridge
from .v3_features import V3Features
from .plotting import plot_native
from .v4_features import V4Features, ElidedPathLabel


class SafeSpinBox(QtWidgets.QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class SafeDoubleSpinBox(QtWidgets.QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class SafeComboBox(QtWidgets.QComboBox):
    def wheelEvent(self, event):
        event.ignore()


class MainWindow(V4Features, V3Features, QtWidgets.QMainWindow):

    connect_requested = QtCore.pyqtSignal(str)
    disconnect_requested = QtCore.pyqtSignal(str)
    refresh_requested = QtCore.pyqtSignal(str)
    start_requested = QtCore.pyqtSignal()
    stop_requested = QtCore.pyqtSignal()
    abort_requested = QtCore.pyqtSignal()
    preflight_requested = QtCore.pyqtSignal()
    pause_requested = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()

        self.setWindowTitle("PhotonLab Acquisition v0.5-dev — laboratory validation required")
        self.resize(1450, 900)

        self.bridge = EventBridge()
        self.panels = {}
        self.power_times = deque(maxlen=20000)
        self.power_values = deque(maxlen=20000)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)

        instruments = QtWidgets.QHBoxLayout()

        for name, title in [
            ("toptica", "TOPTICA DLC pro"),
            ("thorlabs", "Thorlabs PM100D")
        ]:
            panel = InstrumentPanel(title)
            self.panels[name] = panel

            panel.connect_button.clicked.connect(
                lambda checked=False, n=name:
                    self.connect_requested.emit(n)
            )

            panel.disconnect_button.clicked.connect(
                lambda checked=False, n=name:
                    self.disconnect_requested.emit(n)
            )

            panel.refresh_button.clicked.connect(
                lambda checked=False, n=name:
                    self.refresh_requested.emit(n)
            )

            instruments.addWidget(panel)

        layout.addLayout(instruments, 0)

        controls = QtWidgets.QGroupBox("Acquisition")
        self.controls = controls
        form = QtWidgets.QFormLayout(controls)

        self.data_root = Path(get_config()["data_root"])

        self.experiment = QtWidgets.QLineEdit()
        self.subcategory = QtWidgets.QLineEdit()
        self.measurement = QtWidgets.QLineEdit()

        self.experiment.setPlaceholderText("Experiment category")
        self.subcategory.setPlaceholderText("Optional")
        self.measurement.setPlaceholderText("Measurement name")

        destination = QtWidgets.QGridLayout()
        destination.setHorizontalSpacing(10)
        destination.setVerticalSpacing(3)
        destination.setContentsMargins(0, 0, 0, 0)

        for column, (label, widget, stretch) in enumerate([
            ("Experiment", self.experiment, 2),
            ("Subcategory", self.subcategory, 2),
            ("Measurement name", self.measurement, 3)
        ]):
            caption = QtWidgets.QLabel(label)
            caption.setStyleSheet(
                "font-size: 11px; color: #64748b;"
            )

            destination.addWidget(caption, 0, column)
            destination.addWidget(widget, 1, column)
            destination.setColumnStretch(column, stretch)

            widget.setStyleSheet("font-size: 12px;")

        form.addRow(destination)

        self.folder = QtWidgets.QLineEdit()
        self.folder.setReadOnly(True)
        self.folder.hide()

        self.path_preview = ElidedPathLabel()
        self.path_preview.setWordWrap(True)
        self.path_preview.setTextFormat(QtCore.Qt.PlainText)
        self.path_preview.setTextInteractionFlags(
            QtCore.Qt.TextSelectableByMouse
        )
        self.path_preview.setStyleSheet(
            "color: #788596; font-size: 11px;"
            "background: transparent;"
        )

        form.addRow(self.path_preview)

        for widget in (
            self.experiment,
            self.subcategory,
            self.measurement
        ):
            widget.textChanged.connect(
                self.update_output_folder
            )

        self.update_output_folder()

        self.path_timer = QtCore.QTimer(self)
        self.path_timer.timeout.connect(self.refresh_output_date)
        self.path_timer.start(30000)

        self.mode = SafeComboBox()
        self.mode.addItems([
            "Combined Wide Scan",
            "TOPTICA Wide Scan",
            "Combined Signal Display",
            "TOPTICA Signal Display",
            "Thorlabs only",
            "Monitor Only"
        ])

        self.repetitions = SafeSpinBox()
        self.repetitions.setRange(1, 1000)
        self.repetitions.setValue(10)
        self.repetitions.setMinimumWidth(110)

        font = self.repetitions.font()
        font.setPointSize(14)
        font.setBold(True)
        self.repetitions.setFont(font)
        self.repetitions.setStyleSheet('font-size: 20px; font-weight: 600; min-height: 28px;')

        primary = QtWidgets.QHBoxLayout()
        primary.addWidget(QtWidgets.QLabel("Acquisition mode"))
        primary.addWidget(self.mode, 3)
        primary.addSpacing(24)
        primary.addWidget(QtWidgets.QLabel("New sweeps"))
        primary.addWidget(self.repetitions)

        form.addRow(primary)

        self.interval = self.number_box(0.01, 60, 0.1, 3)
        self.duration = self.number_box(1, 86400, 60)
        self.tolerance = self.number_box(0.001, 1, 0.005, 4)
        self.settle = self.number_box(0, 60, 3)
        self.timeout = self.number_box(5, 600, 60)
        self.snapshot_interval = self.number_box(0.1, 60, 1.0)

        form.addRow("Recording duration (s)", self.duration)

        self.advanced = QtWidgets.QToolButton()
        self.advanced.setText("Advanced acquisition settings")
        self.advanced.setCheckable(True)
        self.advanced.setArrowType(QtCore.Qt.RightArrow)
        self.advanced.setToolButtonStyle(
            QtCore.Qt.ToolButtonTextBesideIcon
        )

        form.addRow(self.advanced)

        self.advanced_body = QtWidgets.QWidget()
        self.advanced_form = QtWidgets.QFormLayout(
            self.advanced_body
        )

        for label, widget in [
            ("Logging interval (s)", self.interval),
            ("Scope snapshot interval (s)", self.snapshot_interval),
            ("Wavelength tolerance (nm)", self.tolerance),
            ("Settling duration (s)", self.settle),
            ("Settling timeout (s)", self.timeout)
        ]:
            widget.setMaximumWidth(160)
            self.advanced_form.addRow(label, widget)

        form.addRow(self.advanced_body)
        self.advanced_body.hide()

        # Keep the original fields and form for mode visibility/validation, but move them out of the graph layout.
        form.removeWidget(self.advanced_body)
        self.advanced_body.setParent(None)
        self.advanced.setCheckable(False)
        from .overlays import AdvancedSettingsDialog
        self.advanced_dialog = AdvancedSettingsDialog(self, self.advanced_body)
        self.advanced.clicked.connect(self.advanced_dialog.open_review)

        self.advanced.toggled.connect(
            lambda expanded: self.advanced.setArrowType(
                QtCore.Qt.DownArrow if expanded
                else QtCore.Qt.RightArrow
            )
        )

        self.acquisition_form = form
        self.mode.currentIndexChanged.connect(
            self.update_mode_fields
        )
        self.update_mode_fields()

        self.supervised = QtWidgets.QCheckBox(
            "Operator physically present in lab"
        )

        self.supervised.setParent(central)
        self.supervised.hide()

        buttons = QtWidgets.QHBoxLayout()

        self.start_button = QtWidgets.QPushButton("Start acquisition")
        self.stop_button = QtWidgets.QPushButton(
            "Finish sweep and stop"
        )
        self.abort_button = QtWidgets.QPushButton("Abort")

        self.start_button.clicked.connect(
            self.confirm_start
        )
        self.stop_button.clicked.connect(
            lambda: self.stop_requested.emit()
        )
        self.abort_button.clicked.connect(
            lambda: self.abort_requested.emit()
        )

        self.start_button.setStyleSheet(
            "QPushButton:enabled {background: #286346; "
            "color: white; font-weight: bold;}"
        )

        self.abort_button.setStyleSheet(
            "QPushButton:enabled {background: #71383e; color: white;}"
        )

        style_button(self.start_button, "go")
        style_button(self.stop_button, "stop")
        style_button(self.abort_button, "abort")

        for button in [
            self.start_button,
            self.stop_button,
            self.abort_button
        ]:
            buttons.addWidget(
                button,
                3 if button is self.start_button else
                2 if button is self.stop_button else 1
            )

        form.addRow(buttons)

        layout.addWidget(controls)

        plots = QtWidgets.QHBoxLayout()

        self.spectrum = pg.PlotWidget(
            title="Completed TOPTICA spectra"
        )
        self.spectrum.setLabel(
            "bottom", "Actual wavelength", units="nm"
        )
        self.spectrum.setLabel(
            "left", "Detector voltage", units="V"
        )
        self.spectrum.showGrid(x=True, y=True, alpha=0.2)

        self.power_plot = pg.PlotWidget(
            title="Live digital power"
        )
        self.power_plot.setLabel(
            "bottom", "Elapsed time", units="s"
        )
        self.power_plot.setLabel(
            "left", "Power", units="W"
        )
        self.power_plot.showGrid(x=True, y=True, alpha=0.2)

        self.power_curve = self.power_plot.plot(
            pen=pg.mkPen("#50c878", width=2)
        )


        # Meaningful initial ranges before measurements arrive.
        self.spectrum.setXRange(1510, 1630, padding=0)
        self.spectrum.setYRange(0, 1, padding=0)

        self.power_plot.setXRange(0, 60, padding=0)
        self.power_plot.setYRange(0, 0.025, padding=0)

        for plot in (self.spectrum, self.power_plot):
            plot.setBackground("#10151c")

            for axis in ("bottom", "left"):
                plot.getAxis(axis).enableAutoSIPrefix(False)
                # pyqtgraph 0.13.7 computes a prefix even when disabling it.
                # Reset both the displayed unit and tick multiplier explicitly.
                item = plot.getAxis(axis)
                item.autoSIPrefixScale = 1.0
                item.setLabel(item.labelText, units=item.labelUnits, unitPrefix='')
                plot.getAxis(axis).setPen("#697586")
                plot.getAxis(axis).setTextPen("#b7c1ce")

            plot.showGrid(x=True, y=True, alpha=0.12)

        plots.addWidget(self.spectrum)
        plots.addWidget(self.power_plot)

        self.tabs = QtWidgets.QTabWidget()
        measurement_page = QtWidgets.QWidget()
        measurement_page.setLayout(plots)
        self.tabs.addTab(measurement_page, 'Acquisition')
        layout.addWidget(self.tabs, 1)

        self.convergence = QtWidgets.QLabel(
            "Convergence: no completed sweeps"
        )
        layout.addWidget(self.convergence)

        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        layout.addWidget(self.progress)

        self.message = QtWidgets.QLabel("Disconnected")
        layout.addWidget(self.message)

        self.bridge.event_received.connect(self.handle_event)
        self.bridge.error_received.connect(self.show_error)

        self.set_running(False)
        self.start_button.setEnabled(False)
        self.build_v3(layout)
        from .v4_features import build_v4
        build_v4(self, layout)

    def update_mode_fields(self, *args):
        mode = self.mode.currentText()
        wide = "Wide Scan" in mode
        scope = "Signal Display" in mode
        digital = "Combined" in mode or mode == "Thorlabs only"

        for widget, visible in [
            (self.interval, digital),
            (self.snapshot_interval, scope),
            (self.tolerance, wide),
            (self.settle, wide),
            (self.timeout, wide)
        ]:
            widget.setVisible(visible)
            label = self.advanced_form.labelForField(widget)
            if label is not None:
                label.setVisible(visible)

        self.duration.setVisible(not wide)
        label = self.acquisition_form.labelForField(
            self.duration
        )
        if label is not None:
            label.setVisible(not wide)
        if hasattr(self, 'monitor_interval'):
            self.update_v3_mode()
            self.duration.setVisible(not wide and mode != 'Monitor Only')
            if label is not None:
                label.setVisible(not wide and mode != 'Monitor Only')

    def number_box(self, low, high, value, decimals=2):
        box = SafeDoubleSpinBox()
        box.setDecimals(decimals)
        box.setRange(low, high)
        box.setValue(value)
        return box

    def refresh_output_date(self):
        if self.experiment.isEnabled():
            self.update_output_folder()

    def update_output_folder(self, *args):
        experiment = self.experiment.text().strip()
        subcategory = self.subcategory.text().strip()
        measurement = self.measurement.text().strip()

        parts = [
            experiment,
            *([subcategory] if subcategory else []),
            measurement
        ]

        invalid = '<>:"/|?*' + chr(92)

        reserved = {
            "CON", "PRN", "AUX", "NUL",
            *("COM" + str(i) for i in range(1, 10)),
            *("LPT" + str(i) for i in range(1, 10))
        }

        if any(
            not part
            or part in (".", "..")
            or any(c in part for c in invalid)
            or any(ord(c) < 32 for c in part)
            or part.endswith((".", " "))
            or part.split(".")[0].upper() in reserved
            for part in parts
        ):
            self.folder.clear()
            self.path_preview.setText(
                str(self.data_root / date.today().isoformat())
                + " | Enter experiment and measurement name"
            )
            return

        root = self.data_root.resolve()
        path = root.joinpath(
            date.today().isoformat(), *parts
        ).resolve()

        if root not in path.parents:
            self.folder.clear()
            self.path_preview.setText("Invalid output path.")
            return

        self.folder.setText(str(path))
        self.path_preview.setText(str(path))

    def confirm_start(self):
        if self.mode.currentText() == 'Monitor Only':
            self.start_requested.emit()
            return
        if not getattr(self, '_preflight_ready', False):
            self.preflight_requested.emit()
            return
        self._preflight_ready = False
        self.supervised.setChecked(False)
        self.update_output_folder()

        if not self.folder.text():
            self.show_error("Enter a valid measurement destination.")
            return

        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Confirm acquisition")
        dialog.setWindowFlag(
            QtCore.Qt.WindowContextHelpButtonHint, False
        )
        dialog.setFixedWidth(580)

        dialog.setStyleSheet("""
            QDialog {
                background: #ffffff;
            }
            QLabel {
                background: transparent;
                color: #243247;
                font-family: "Segoe UI";
                font-size: 13px;
            }
        """)

        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(12)

        def caption(text):
            label = QtWidgets.QLabel(text)
            label.setStyleSheet(
                "font-size: 10px; color: #788596;"
                "font-weight: 600;"
            )
            return label

        def separator():
            line = QtWidgets.QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background: #e4e9ef;")
            return line

        heading = QtWidgets.QLabel("Confirm acquisition")
        heading.setStyleSheet(
            "font-size: 23px; font-weight: 600;"
        )
        layout.addWidget(heading)

        subtitle = QtWidgets.QLabel(
            "Review your measurement before starting."
        )
        subtitle.setStyleSheet(
            "font-size: 12px; color: #788596;"
        )
        layout.addWidget(subtitle)

        layout.addSpacing(8)

        mode = self.mode.currentText()
        wide = "Wide Scan" in mode

        summary = QtWidgets.QGridLayout()
        summary.setHorizontalSpacing(24)
        summary.setVerticalSpacing(5)

        summary.addWidget(
            caption("NEW SWEEPS" if wide else "NEW RECORDINGS"),
            0, 0
        )

        summary.addWidget(caption("ACQUISITION MODE"), 0, 1)

        count = QtWidgets.QLabel(str(self.repetitions.value()))
        count.setStyleSheet(
            "font-size: 36px; color: #218653;"
            "font-weight: 600;"
        )

        summary.addWidget(count, 1, 0)

        mode_value = QtWidgets.QLabel(mode)
        mode_value.setStyleSheet(
            "font-size: 15px; font-weight: 600;"
        )
        mode_value.setWordWrap(True)

        summary.addWidget(mode_value, 1, 1)
        summary.setColumnStretch(0, 1)
        summary.setColumnStretch(1, 2)

        layout.addLayout(summary)

        if not wide:
            layout.addWidget(QtWidgets.QLabel(
                f"Duration per recording: {self.duration.value():g} s"
            ))

        actual = self.confirmation_snapshot or {}
        laser = actual.get('toptica', {})
        if wide:
            layout.addWidget(QtWidgets.QLabel(
                f"Actual scan: {laser.get('wide-scan:scan-begin', '?')} → "
                f"{laser.get('wide-scan:scan-end', '?')} nm | "
                f"{laser.get('wide-scan:speed', '?')} nm/s"))
        duration = laser.get('wide-scan:duration') if wide else self.duration.value()
        from photonlab.acquisition.timing import CycleEstimator, timing_signature
        estimator = CycleEstimator(timing_signature(self.confirmation_snapshot or {}, self.mode.currentText(), self.settle.value(), self.interval.value()))
        total, source = estimator.estimate(duration)
        estimate = 'unknown' if total is None else f'{self.repetitions.value()*total:.0f} s total ({total:.1f} s per full cycle)'
        label = QtWidgets.QLabel(f'Native scan / recording duration: {duration} s | Estimated full acquisition: {estimate}\nBasis: {source}')
        label.setWordWrap(True)
        layout.addWidget(label)

        layout.addWidget(separator())

        layout.addWidget(caption("MEASUREMENT DESTINATION"))

        name = QtWidgets.QLabel(self.measurement.text())
        name.setTextFormat(QtCore.Qt.PlainText)
        name.setStyleSheet(
            "font-size: 17px; font-weight: 600;"
        )
        layout.addWidget(name)

        destination = QtWidgets.QLabel(self.folder.text())
        destination.setTextFormat(QtCore.Qt.PlainText)
        destination.setWordWrap(True)
        destination.setStyleSheet(
            "font-size: 11px; color: #788596;"
        )
        layout.addWidget(destination)

        if Path(self.folder.text()).exists():
            warning = QtWidgets.QLabel(
                "Existing measurement folder. Verify that "
                "the new measurements belong to this dataset."
            )
            warning.setWordWrap(True)
            warning.setStyleSheet(
                "color: #946200; background: #fff8e6;"
                "padding: 10px; border-radius: 6px;"
            )
            layout.addWidget(warning)
            warning.setText(warning.text() + f'\nCompatible: {self.history_count}; excluded: {self.exclusion_count}. '
                            'Legacy or ambiguous classification is never inferred. Review Convergence tab exclusions.')
        if getattr(self, 'compatibility_warning', ''):
            warning = QtWidgets.QLabel(self.compatibility_warning)
            warning.setWordWrap(True)
            warning.setStyleSheet('color: #946200;')
            layout.addWidget(warning)

        layout.addWidget(separator())

        needs_supervision = mode != "Thorlabs only"

        if needs_supervision:
            acknowledgment = QtWidgets.QLabel(
                "By starting, you confirm that the optical "
                "setup is ready and you are physically present "
                "to supervise the acquisition."
            )
            acknowledgment.setWordWrap(True)
            acknowledgment.setStyleSheet(
                "font-size: 11px; color: #64748b;"
            )
            layout.addWidget(acknowledgment)

        layout.addSpacing(8)

        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch()

        cancel = QtWidgets.QPushButton("Cancel")
        confirm = QtWidgets.QPushButton("Start acquisition")

        style_button(cancel, "stop")
        style_button(confirm, "go")

        cancel.setMinimumWidth(100)
        confirm.setMinimumWidth(170)

        confirm.setAutoDefault(False)
        confirm.setDefault(False)
        cancel.setDefault(True)
        cancel.setFocus()

        cancel.clicked.connect(dialog.reject)
        confirm.clicked.connect(dialog.accept)

        buttons.addWidget(cancel)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

        if dialog.exec_() == QtWidgets.QDialog.Accepted:
            if self.confirmation_date != date.today() or self.confirmation_folder != self.folder.text():
                self.show_error('Date or destination changed during confirmation. Review and Start again.')
                return
            self.supervised.setChecked(needs_supervision)

            try:
                self.start_requested.emit()
            finally:
                self.supervised.setChecked(False)

    def set_running(self, running):
        self.advanced.setEnabled(not running)
        for panel in self.panels.values():
            panel.inspection_refresh.setEnabled(not running and panel.refresh_button.isEnabled())
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self.abort_button.setEnabled(running)

        for widget in [
            self.folder,
            self.subcategory,
            self.experiment,
            self.measurement,
            self.mode,
            self.repetitions,
            self.interval,
            self.duration,
            self.snapshot_interval,
            self.tolerance,
            self.settle,
            self.timeout,
            self.supervised
        ]:
            widget.setEnabled(not running)

        for panel in self.panels.values():
            for button in (panel.connect_button, panel.disconnect_button, panel.refresh_button, panel.edit_button):
                button.setEnabled(not running and (button is panel.connect_button
                                  if panel.status.text() != 'Connected' else button is not panel.connect_button))
        if hasattr(self, 'relative_threshold'):
            for widget in (self.relative_threshold, self.absolute_threshold, self.coverage_threshold,
                           self.minimum_sweeps, self.roi_enabled, self.roi_low, self.roi_high,
                           self.monitor_interval):
                widget.setEnabled(not running)

        if hasattr(self, 'pause_button'):
            self.history_refresh_button.setEnabled(not running)
            monitoring = self.mode.currentText() == 'Monitor Only'
            self.pause_button.setEnabled(running and monitoring)
            self.monitor_interval.setEnabled(not running or monitoring)

    def show_error(self, message):
        self.last_error = str(message)
        self.message.setText(str(message))
        self.message.setStyleSheet("color: red;")

    def handle_event(self, event, details):
        self.message.setStyleSheet("")

        if event == "sample":
            row = details["data"]

            if "power_W" in row:
                if (not isinstance(row['power_W'], (float, int)) or not np.isfinite(row['power_W'])
                        or not isinstance(row.get('unix_timestamp'), (float, int)) or not np.isfinite(row['unix_timestamp'])):
                    self.show_error('Power reading or host timestamp is unavailable/nonfinite; graph was not updated')
                    return
                self.power_times.append(row["unix_timestamp"])
                self.power_values.append(row["power_W"])

                times = np.asarray(self.power_times)
                times = times - times[0]

                self.power_curve.setData(
                    times, np.asarray(self.power_values)
                )

        elif event == "sweep_started":
            self.progress.setFormat('Current measurement: %p%')
            self.spectrum.enableAutoRange()
            self.power_plot.enableAutoRange()

            self.message.setText(
                f"Sweep {details['repetition']} / "
                f"{details['total']}"
            )
            self.progress.setValue(0)

        elif event == "scan_progress":
            self.message.setText(
                str(details.get("state-txt", "Scanning"))
            )
            self.progress.setValue(
                max(0, min(99, int(details.get("progress", 0))))
            )

        elif event == 'processing':
            self.message.setText(details['message'])
            self.progress.setFormat('Retrieving / validating / finalizing files')

        elif event == "settling_update":
            self.message.setText(
                f"Settling: {details['actual']:.5f} nm | "
                f"Stable: {details['stable_seconds']:.1f} s"
            )

        elif event == "signal_display":
            trace = details["trace"]
            channels = trace["channels"]
            data = trace["data"]

            self.spectrum.clear()
            self.spectrum.setTitle("TOPTICA Signal Display")
            self.spectrum.setLabel(
                "bottom",
                channels["x"]["name"],
                units=channels["x"]["unit"]
            )

            self.spectrum.setLabel(
                "left",
                channels["y"]["name"],
                units=channels["y"]["unit"]
            )

            self.spectrum.plot(
                data["x"], data["y"],
                pen=pg.mkPen("#64a0e6", width=2)
            )

            self.message.setText(
                f"Signal Display | Snapshot "
                f"{details['snapshot']['index']}"
            )

            self.progress.setValue(
                min(99, int(
                    100 * details["elapsed_s"]
                    / details["duration_s"]
                ))
            )

        elif event == "sweep_saved":
            self.spectrum.setTitle("Completed TOPTICA spectra")
            self.spectrum.setLabel(
                "bottom", "Actual wavelength", units="nm"
            )
            self.spectrum.setLabel(
                "left", "Detector voltage", units="V"
            )
            trace = details["trace"]
            channels = trace["channels"]

            x_key = next(
                (
                    k for k, ch in channels.items()
                    if ch["name"] == "CTL Wavelength"
                ), None
            )

            y_key = next(
                (
                    k for k, ch in channels.items()
                    if ch["name"] == "Fine In 1"
                ), None
            )

            if x_key is not None and y_key is not None:
                plot_native(self.spectrum,
                    trace["data"][x_key],
                    trace["data"][y_key],
                    pen=pg.mkPen((100, 160, 230, 100))
                )

        elif event == "sweep_finished":
            self.message.setText(
                f"Sweep {details['acquisition_id']}: "
                f"{details['status']}"
            )

            if details["status"] != "complete":
                self.show_error(
                    details["result"].get(
                        "error", details["status"]
                    )
                )

        elif event == "convergence":
            self.convergence.setText(details["message"])

        elif event == "series_finished":
            self.message.setText("Measurement series ended")
