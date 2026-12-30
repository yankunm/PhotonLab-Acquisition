"""Additional views preserve the approved main measurement layout."""
import json
from datetime import date
from pathlib import Path
import numpy as np
import pyqtgraph as pg
from PyQt5 import QtCore, QtWidgets
from photonlab.local_config import get_config, save_preferences
from photonlab.acquisition.progress import hms
from .button_styles import style_button
from .plotting import plot_native, band_envelope, render_overlays


class V3Features:
    def build_v3(self, layout):
        self.actual_settings = {}
        self.confirmation_snapshot = None
        self.confirmation_date = None
        self.series_progress = None
        self.last_statistics = None
        self.history_count = 0
        self.exclusion_count = 0
        self.monitor_readout = QtWidgets.QLabel('Optical power: —')
        self.monitor_readout.setStyleSheet('font-size: 28px; font-weight: 600; color: #218653;')
        self.monitor_details = QtWidgets.QLabel('Current: — | Actual / set wavelength: — | Saturation: unsupported')
        self.monitor_channels = QtWidgets.QLabel('Signal Display: unavailable')
        layout.insertWidget(2, self.monitor_readout)
        layout.insertWidget(3, self.monitor_details)
        layout.insertWidget(4, self.monitor_channels)
        self.monitor_interval = self.number_box(.2, 60, 1, 2)
        self.advanced_form.addRow('Monitor refresh interval (s)', self.monitor_interval)

        self.stats_page = QtWidgets.QWidget()
        body = QtWidgets.QVBoxLayout(self.stats_page)
        options = QtWidgets.QHBoxLayout()
        self.relative_threshold = self.number_box(0, 100, .5, 3)
        self.coverage_threshold = self.number_box(.1, 100, 95, 1)
        self.minimum_sweeps = QtWidgets.QSpinBox()
        self.minimum_sweeps.setRange(2, 100000)
        self.minimum_sweeps.setValue(5)
        self.minimum_sweeps.wheelEvent = lambda event: event.ignore()
        self.absolute_threshold = self.number_box(0, 1e9, 0, 9)
        for label, widget in [('Relative CI (%)', self.relative_threshold),
                              ('Coverage (%)', self.coverage_threshold),
                              ('Minimum N', self.minimum_sweeps),
                              ('Absolute CI (V)', self.absolute_threshold)]:
            options.addWidget(QtWidgets.QLabel(label))
            options.addWidget(widget)
        body.addLayout(options)
        region = QtWidgets.QHBoxLayout()
        self.roi_enabled = QtWidgets.QCheckBox('Wavelength ROI (nm)')
        self.roi_low = self.number_box(0, 100000, 1510, 5)
        self.roi_high = self.number_box(0, 100000, 1630, 5)
        self.show_sd = QtWidgets.QCheckBox('Sample SD')
        self.show_ci = QtWidgets.QCheckBox('Pointwise 95% CI')
        self.show_ci.setChecked(True)
        for widget in (self.roi_enabled, self.roi_low, self.roi_high, self.show_sd, self.show_ci):
            region.addWidget(widget)
        body.addLayout(region)
        self.stats_spectrum = self.dark_plot('Compatible sweeps and mean', 'Actual wavelength', 'nm', 'Raw detector voltage', 'V')
        self.relative_plot = self.dark_plot('Relative pointwise 95% CI half-width', 'Actual wavelength', 'nm', 'Relative CI', '%')
        self.coverage_plot = self.dark_plot('Convergence coverage (can decrease)', 'Total compatible sweeps', '', 'Coverage', '%')
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.relative_plot)
        row.addWidget(self.coverage_plot)
        body.addWidget(self.stats_spectrum, 2)
        body.addLayout(row, 1)
        self.stats_summary = QtWidgets.QLabel('No compatible sweeps')
        self.stats_summary.setWordWrap(True)
        body.addWidget(self.stats_summary)
        note = QtWidgets.QLabel('Pointwise Student-t intervals describe repeatability of independent sweeps. '
                               'They are not simultaneous bands or total instrument uncertainty. '
                               'Analog signal remains uncalibrated volts. Estimates assume stationary mean and variance.')
        note.setWordWrap(True)
        note.setStyleSheet('font-size: 11px; color: #64748b;')
        body.addWidget(note)
        self.tabs.addTab(self.stats_page, 'Convergence')
        self.tabs.currentChanged.connect(lambda index: self.controls.setVisible(index == 0))

        self.counts = QtWidgets.QLabel()
        layout.addWidget(self.counts)
        self.series_bar = QtWidgets.QProgressBar()
        layout.addWidget(self.series_bar)
        self.timing = QtWidgets.QLabel('Elapsed 00:00:00 | Remaining unknown | Estimated total unknown')
        layout.addWidget(self.timing)
        self.connection_summary = QtWidgets.QLabel('No instruments connected')
        layout.addWidget(self.connection_summary)
        self.excluded_details = QtWidgets.QPlainTextEdit()
        self.excluded_details.setReadOnly(True)
        self.excluded_details.setMaximumHeight(85)
        body.addWidget(self.excluded_details)

        self.preferences = QtCore.QTimer(self)
        self.preferences.setSingleShot(True)
        self.preferences.timeout.connect(self.persist_destination)
        config = get_config()
        self.experiment.setText(config.get('experiment', ''))
        self.subcategory.setText(config.get('subcategory', ''))
        for widget in (self.experiment, self.subcategory):
            widget.textEdited.connect(lambda: self.preferences.start(700))
        self.update_autocomplete()
        for widget in (self.experiment, self.subcategory):
            widget.editingFinished.connect(self.update_autocomplete)
        self.repetitions.valueChanged.connect(self.update_counts)
        self.show_ci.toggled.connect(self.redraw_statistics)
        self.show_sd.toggled.connect(self.redraw_statistics)
        self.bridge.event_received.connect(self.handle_v3_event)
        self.clock_timer = QtCore.QTimer(self)
        self.clock_timer.timeout.connect(self.update_timing)
        self.clock_timer.start(250)
        menu = self.menuBar().addMenu('Configuration')
        menu.addAction('Local instrument and storage settings…', self.configure_local)
        self.update_counts()
        self.update_v3_mode()

    def dark_plot(self, title, bottom, bottom_unit, left, left_unit):
        plot = pg.PlotWidget(title=title)
        plot.setBackground('#10151c')
        plot.setLabel('bottom', bottom, units=bottom_unit)
        plot.setLabel('left', left, units=left_unit)
        for axis in ('bottom', 'left'):
            plot.getAxis(axis).enableAutoSIPrefix(False)
            item = plot.getAxis(axis)
            item.autoSIPrefixScale = 1.0
            item.setLabel(item.labelText, units=item.labelUnits, unitPrefix='')
            plot.getAxis(axis).setTextPen('#b7c1ce')
        plot.showGrid(x=True, y=True, alpha=.12)
        return plot

    def convergence_options(self):
        return dict(relative_tolerance=self.relative_threshold.value() / 100,
                    absolute_tolerance=self.absolute_threshold.value(),
                    coverage_target=self.coverage_threshold.value() / 100,
                    minimum_sweeps=self.minimum_sweeps.value(),
                    roi=(self.roi_low.value(), self.roi_high.value()) if self.roi_enabled.isChecked() else None)

    def classification(self):
        return dict(experiment=self.experiment.text().strip(), subcategory=self.subcategory.text().strip(),
                    measurement=self.measurement.text().strip())

    def persist_destination(self):
        try:
            save_preferences({k: v for k, v in self.classification().items() if k != 'measurement'})
        except OSError as exc:
            self.show_error(f'Could not save preferences: {exc}')

    def update_autocomplete(self):
        root = self.data_root / date.today().isoformat()
        folders = [root, root / self.experiment.text().strip()]
        if self.subcategory.text().strip():
            folders.append(folders[-1] / self.subcategory.text().strip())
        else:
            folders.append(folders[-1])
        for widget, folder in zip((self.experiment, self.subcategory, self.measurement), folders):
            try:
                base = root.resolve()
                resolved = folder.resolve()
                inside = resolved == base or base in resolved.parents
                values = sorted(p.name for p in folder.iterdir() if p.is_dir()) if inside and folder.is_dir() else []
            except OSError:
                values = []
            completer = QtWidgets.QCompleter(values, widget)
            completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
            widget.setCompleter(completer)

    def update_v3_mode(self):
        monitor = self.mode.currentText() == 'Monitor Only'
        self.monitor_readout.setVisible(monitor)
        self.monitor_details.setVisible(monitor)
        self.monitor_channels.setVisible(monitor)
        for widget in (self.convergence, self.progress, self.counts, self.series_bar, self.timing):
            widget.setVisible(not monitor)
        self.monitor_interval.setVisible(monitor)
        self.advanced_form.labelForField(self.monitor_interval).setVisible(monitor)
        self.start_button.setText('Start monitoring' if monitor else 'Start acquisition')
        self.stop_button.setText('Stop monitoring' if monitor else 'Finish sweep and stop')
        self.repetitions.setEnabled(not monitor and self.mode.isEnabled())
        if hasattr(self, 'spectrum'):
            self.spectrum.clear()
            self._monitor_configuration = None
            self.spectrum.setTitle('TOPTICA Signal Display' if 'Signal Display' in self.mode.currentText() or monitor else 'Completed TOPTICA spectra')
            if 'Wide Scan' in self.mode.currentText():
                self.spectrum.setLabel('bottom', 'Actual wavelength', units='nm')
                self.spectrum.setLabel('left', 'Detector voltage', units='V')
            self.spectrum.enableAutoRange()
            self.power_plot.enableAutoRange()

    def update_counts(self):
        completed = self.series_progress.completed if self.series_progress else getattr(self, 'completed_new', 0)
        self.counts.setText(f'Discovered: {getattr(self, "history_discovered", self.history_count + self.exclusion_count)} | Existing compatible: {self.history_count} | Requested new: {self.repetitions.value()} | '
                            f'Completed new: {completed} | Combined compatible: '
                            f'{self.last_statistics[0]["count"] if self.last_statistics else self.history_count} | Excluded: {self.exclusion_count}')

    def update_timing(self):
        if not self.series_progress:
            return
        state = self.series_progress.snapshot()
        self.series_bar.setRange(0, state['requested'])
        self.series_bar.setValue(state['completed'])
        self.series_bar.setFormat(f"{state['completed']} / {state['requested']} finalized new measurements")
        self.timing.setText(f"Elapsed {hms(state['elapsed'])} | Remaining estimate {hms(state['remaining'])} | "
                            f"Estimated total {hms(state['estimated_total'])} | {state['phase']}" + (' — estimate exceeded; still active' if state['overrun'] else ''))
        if self.mode.currentText() == 'Thorlabs only':
            elapsed_cycle = self.series_progress.clock() - self.series_progress.last
            self.progress.setValue(min(99, int(100 * elapsed_cycle / self.duration.value())))

    def redraw_statistics(self, *args):
        if not self.last_statistics:
            return
        if hasattr(self, 'show_overlays') and self.tabs.currentIndex() != 1:
            return
        result, history = self.last_statistics
        for plot in (self.stats_spectrum, self.relative_plot, self.coverage_plot):
            plot.clear()
        if not result['count']:
            self.stats_summary.setText('No compatible sweeps')
            return
        x, mean = result['wavelength'], result['mean']
        native = result.get('native_sweeps', tuple((x, sweep) for sweep in result['spectra']))
        render_overlays(self, native, not hasattr(self, 'show_overlays') or self.show_overlays.isChecked())
        for field, enabled, color in [('std', self.show_sd.isChecked(), (100, 160, 230, 40)),
                                      ('ci95', self.show_ci.isChecked(), (80, 200, 120, 65))]:
            if enabled and field in result:
                # Transparent pens retain curve paths in pyqtgraph 0.13.7;
                # pen=None hides the curves and produces an empty fill path.
                invisible = pg.mkPen(0, 0, 0, 0)
                band_x, band_low, band_high = band_envelope(x, mean - result[field], mean + result[field])
                low = self.stats_spectrum.plot(band_x, band_low, pen=invisible)
                high = self.stats_spectrum.plot(band_x, band_high, pen=invisible)
                self.stats_spectrum.addItem(pg.FillBetweenItem(low, high, brush=pg.mkBrush(*color)), ignoreBounds=True)
        if not hasattr(self, 'show_mean') or self.show_mean.isChecked():
            plot_native(self.stats_spectrum, x, mean, pen=pg.mkPen('#50c878', width=3), name='Mean')
        if self.roi_enabled.isChecked():
            region = pg.LinearRegionItem((self.roi_low.value(), self.roi_high.value()), movable=False, brush=pg.mkBrush(100, 160, 230, 18))
            self.stats_spectrum.addItem(region, ignoreBounds=True)
        if 'relative_ci95' in result:
            plot_native(self.relative_plot, x, 100 * result['relative_ci95'], pen=pg.mkPen('#64a0e6', width=2))
        self.relative_plot.addItem(pg.InfiniteLine(pos=self.relative_threshold.value(), angle=0, pen='#50c878'))
        self.coverage_plot.plot(history[0], 100 * np.asarray(history[1]), pen=pg.mkPen('#50c878', width=2), symbol='o')
        self.coverage_plot.addItem(pg.InfiniteLine(pos=self.coverage_threshold.value(), angle=0, pen='#64a0e6'))
        coverage = 'N/A' if result['coverage'] is None else f"{result['coverage']:.2%}"
        estimate = result['additional_estimate']
        self.stats_summary.setText(f"N = {result['count']} | Coverage: {coverage} | Converged: {result['converged']} | "
                                   f"Estimated additional sweeps: {estimate if estimate is not None else 'unavailable / >1,000,000 total'} "
                                   '(stationary independent sweeps assumed)')

    def handle_v3_event(self, event, details):
        if event == 'statistics':
            self.last_statistics = details['result'], details['history']
            self.redraw_statistics()
            coverage = details['result'].get('coverage')
            self.convergence.setText(f"N = {details['result']['count']} | Coverage: {'N/A' if coverage is None else format(coverage, '.2%')} | Converged: {details['result']['converged']}")
            self.update_counts()
        elif event == 'history':
            self.history_count = details['count']
            self.history_discovered = details['count'] + len(details['excluded'])
            self.exclusion_count = len(details['excluded'])
            self.excluded_details.setPlainText('\n'.join(f"{p['path']}: {p['reason']}" for p in details['excluded']))
            self.update_counts()
        elif event == 'phase':
            if self.series_progress:
                self.series_progress.phase = details['name']
                self.series_progress.device_remaining = None
                self.update_timing()
        elif event == 'scan_progress':
            if self.series_progress:
                value = details.get('remaining-time')
                self.series_progress.device_remaining = float(value) if isinstance(value,(float,int)) and np.isfinite(value) and value >= 0 else None
                self.series_progress.phase = 'Wavelength return' if 'return' in str(details.get('state-txt', '')).lower() else 'Native scan / controller cycle'
        elif event == 'sweep_finished':
            self.progress.setFormat('Raw measurement finalized: %p%')
            self.progress.setValue(100 if details['status'] == 'complete' else 0)
            if self.series_progress:
                cycle_seconds = self.series_progress.clock() - self.series_progress.last
                self.series_progress.finalized(details['status'])
                qc = details.get('result', {}).get('scientific_qc', {})
                if qc.get('accepted') is False:
                    self.series_progress.status = 'quality_rejected'
                    warning = 'Raw acquisition saved; excluded from convergence: ' + qc.get('reason', 'QC did not pass')
                    self.compatibility_warning = (getattr(self, 'compatibility_warning', '') + '\n' + warning).strip()
                estimator = getattr(self, 'cycle_estimator', None)
                if estimator and details['status'] == 'complete' and qc.get('accepted', True):
                    try:
                        estimator.observe(cycle_seconds)
                    except (OSError, ValueError) as exc:
                        self.message.setText('Acquisition saved; local timing history unavailable: ' + str(exc))
                self.update_timing()
                self.update_counts()
        elif event == 'monitor_sample':
            row = details['data']
            import time
            from .v4_features import quantity
            self.monitor_last_seen[details['instrument']] = details.get('received_monotonic', time.monotonic())
            if 'power_W' in row:
                value = row['power_W']
                self.monitor_readout.setText('Optical power: ' + quantity(value))
                self._monitor_current = quantity(row.get('current_A'), 'A')
                self._monitor_quality = row.get('measurement_quality', 'quality register unsupported')
                if row.get('power_driver_overflow_warning'):
                    self._monitor_quality = 'Driver overflow warning | ' + self._monitor_quality
                self.handle_event('sample', {'data': dict(row, unix_timestamp=row.get('power_timestamp', __import__('time').time()))})
            if 'wavelength_actual_nm' in row:
                self._monitor_wavelength = f"{row['wavelength_actual_nm']:.6f} / {row['wavelength_set_nm']:.6f} nm"
            self.monitor_details.setText(f"Current: {getattr(self, '_monitor_current', 'unavailable')} | "
                                         f"Actual / set wavelength: {getattr(self, '_monitor_wavelength', 'unavailable')} | {getattr(self, '_monitor_quality', 'quality register unsupported')} | Saturation: unsupported")
        elif event == 'monitor_scope':
            trace = details['trace']
            self.monitor_channels.setText('Signal Display: ' + ' | '.join(
                f"{channel['name']}: {trace['data'][key][-1]:.6g} {channel['unit']}"
                for key, channel in trace['channels'].items()
                if key != 'x' and len(trace['data'].get(key, []))))
            configuration = tuple((key, tuple(channel.items())) for key, channel in trace['channels'].items())
            if getattr(self, '_monitor_configuration', None) != configuration:
                self.spectrum.clear()
                self._monitor_curves = {}
                self._monitor_configuration = configuration
            x = trace['channels']['x']
            self.spectrum.setLabel('bottom', x['name'], units=x['unit'])
            for key, color in [('y', '#64a0e6'), ('Y', '#50c878')]:
                if key in trace['data']:
                    channel = trace['channels'][key]
                    # Differing units must not share a numerical axis.
                    if key == 'Y' and channel['unit'] != trace['channels']['y']['unit']:
                        continue
                    if key not in self._monitor_curves:
                        self._monitor_curves[key] = self.spectrum.plot(pen=color)
                    self._monitor_curves[key].setData(trace['data']['x'], trace['data'][key])
            ch = trace['channels']['y']
            self.spectrum.setLabel('left', ch['name'], units=ch['unit'])
            self.spectrum.setTitle('Signal Display | ' + ' | '.join(f"{c['name']} ({c['unit']})" for c in trace['channels'].values()))

    def completion_popup(self, status, state, coverage):
        previous = getattr(self, 'completion_dialog', None)
        if previous is not None:
            try:
                previous.close()
            except RuntimeError:
                pass
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle('Acquisition completed')
        dialog.setStyleSheet('QDialog {background: white;} QLabel {background: transparent;}')
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)
        heading = QtWidgets.QLabel('Series ' + status)
        heading.setStyleSheet('font-size: 22px; font-weight: 600; color: #243247;')
        layout.addWidget(heading)
        text = QtWidgets.QLabel(f"Final status: {status}\nRequested: {state['requested']} | Completed: {state['completed']}\n"
                               f"Existing compatible: {self.history_count} | Total compatible: {self.last_statistics[0]['count'] if self.last_statistics else self.history_count}\n"
                               f"Elapsed: {hms(state['elapsed'])}\nOutput: {self.folder.text()}\nConvergence coverage: {coverage}")
        text.setTextFormat(QtCore.Qt.PlainText)
        text.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        text.setWordWrap(True)
        layout.addWidget(text)
        warnings = [getattr(self, 'compatibility_warning', '')]
        if status != 'failed':
            warnings.append(getattr(self, 'last_error', ''))
        warnings = list(dict.fromkeys(value for value in warnings if value))
        if warnings:
            warning_label = QtWidgets.QLabel('Warnings:\n' + '\n'.join(warnings))
            warning_label.setTextFormat(QtCore.Qt.PlainText)
            warning_label.setWordWrap(True)
            warning_label.setStyleSheet('color: #946200;')
            layout.addWidget(warning_label)
        if status == 'failed' and getattr(self, 'last_error', ''):
            error = QtWidgets.QLabel(self.last_error)
            error.setTextFormat(QtCore.Qt.PlainText)
            error.setWordWrap(True)
            error.setStyleSheet('color: #b93c3c;')
            layout.addWidget(error)
        dismiss = QtWidgets.QPushButton('Dismiss')
        style_button(dismiss, 'go' if status == 'successful' else 'stop')
        dismiss.clicked.connect(dialog.accept)
        layout.addWidget(dismiss)
        actions = QtWidgets.QHBoxLayout()
        open_folder = QtWidgets.QPushButton('Open output folder')
        view_convergence = QtWidgets.QPushButton('View convergence')
        output = self.folder.text()
        open_folder.setEnabled(bool(output) and Path(output).is_dir())
        def reveal():
            from PyQt5.QtGui import QDesktopServices
            QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(output))
        open_folder.clicked.connect(reveal)
        view_convergence.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        for button in (open_folder, view_convergence):
            style_button(button, 'neutral')
            actions.addWidget(button)
        layout.addLayout(actions)
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        dialog.setMinimumWidth(540)
        self.completion_dialog = dialog
        dialog.show()

    def configure_local(self):
        controller = getattr(self, 'controller', None)
        if controller and (controller.running or controller.pending or controller.connected):
            self.show_error('Stop acquisition and disconnect instruments before editing configuration.')
            return
        config = get_config()
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle('Local configuration — no instrument operations')
        layout = QtWidgets.QFormLayout(dialog)
        fields = {}
        for name, label in [('data_root', 'Storage root'), ('toptica_address', 'TOPTICA address'),
                            ('thorlabs_resource', 'Thorlabs VISA resource'), ('thorlabs_driver_path', 'Vendor driver folder')]:
            edit = QtWidgets.QLineEdit(str(config.get(name, '')))
            fields[name] = edit
            if name in ('data_root', 'thorlabs_driver_path'):
                row = QtWidgets.QHBoxLayout()
                row.addWidget(edit)
                button = QtWidgets.QPushButton('Browse…')
                def browse(checked=False, target=edit):
                    selected = QtWidgets.QFileDialog.getExistingDirectory(dialog, 'Select folder', target.text())
                    if selected:
                        target.setText(selected)
                button.clicked.connect(browse)
                row.addWidget(button)
                layout.addRow(label, row)
            else:
                layout.addRow(label, edit)
        save, cancel = QtWidgets.QPushButton('Save'), QtWidgets.QPushButton('Cancel')
        style_button(save, 'go')
        style_button(cancel, 'stop')
        cancel.setDefault(True)
        save.setAutoDefault(False)
        save.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        layout.addRow(cancel, save)
        if dialog.exec_() == QtWidgets.QDialog.Accepted:
            changes = {name: edit.text().strip() for name, edit in fields.items()}
            if not changes['data_root'] or not Path(changes['data_root']).is_absolute():
                self.show_error('Storage root must be an absolute path')
                return
            try:
                save_preferences(changes)
            except OSError as exc:
                self.show_error(str(exc))
                return
            self.data_root = Path(changes['data_root'])
            self.update_output_folder()
            self.update_autocomplete()
