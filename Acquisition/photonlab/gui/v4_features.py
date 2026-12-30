"""Small, measured refinements of the approved interface."""
import math
import time
from PyQt5 import QtCore, QtGui, QtWidgets
import pyqtgraph as pg
from .button_styles import style_button


def quantity(value, unit='W'):
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return 'unavailable'
    factor, prefix = ((1e9, 'n') if abs(value) < 1e-6 else
                      (1e6, 'µ') if abs(value) < .001 else
                      (1e3, 'm') if abs(value) < 1 else (1., ''))
    return f'{value * factor:.6g} {prefix}{unit}'


class ElidedPathLabel(QtWidgets.QLabel):
    def __init__(self):
        super().__init__()
        self.full_text = ''
        self.setMinimumWidth(0)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)

    def setText(self, text):
        self.full_text = str(text)
        self.setToolTip(self.full_text)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(self.full_text, QtCore.Qt.ElideMiddle, max(100, self.width())))

    def resizeEvent(self, event):
        self._elide()
        super().resizeEvent(event)


class V4Features:
    def update_monitor_freshness(self):
        if not hasattr(self, 'monitor_quality') or self.mode.currentText() != 'Monitor Only':
            return
        controller = getattr(self, 'controller', None)
        running = bool(controller and controller.running)
        paused = bool(controller and controller.monitor_paused.is_set())
        now = time.monotonic()
        interval = self.monitor_interval.value()
        if not running:
            text = 'Stopped — displayed readings are historical or unavailable'
        elif paused:
            text = 'Paused — readings are stale; no new read commands are submitted'
        else:
            entries = []
            for name in ('toptica', 'thorlabs'):
                timestamp = self.monitor_last_seen.get(name)
                if name not in controller.connected:
                    entries.append(name.upper() + ': unavailable/disconnected')
                elif timestamp is None:
                    entries.append(name.upper() + ': waiting for first reading')
                else:
                    age = max(0, now - timestamp)
                    entries.append(f"{name.upper()}: {'STALE' if age > max(2., 3 * interval) else 'live'} ({age:.1f} s old)")
            text = ' | '.join(entries)
        self.monitor_quality.setText(text)
        power_time = self.monitor_last_seen.get('thorlabs')
        power_stale = not controller or 'thorlabs' not in controller.connected or power_time is None or now - power_time > max(2., 3 * interval)
        self.monitor_readout.setStyleSheet('font-size: 28px; font-weight: 600; color: ' +
                                         ('#788596;' if not running or paused or power_stale else '#218653;'))

    def resize_top_area(self):
        if not hasattr(self, 'top_scroll'):
            return
        self.top_content.layout().activate()
        wanted = self.top_content.sizeHint().height() + 4
        self.top_scroll.setMinimumHeight(0)
        self.top_scroll.setMaximumHeight(min(wanted, max(140, int(self.height() * .4))))
        columns = 4 if self.width() >= 1320 else 2
        for i, widget in enumerate(self.convergence_option_widgets):
            pair, offset = divmod(i, 2)
            self.convergence_option_grid.addWidget(widget, pair // columns, 2 * (pair % columns) + offset)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resize_top_area()

    def closeEvent(self, event):
        self._closing = True
        super().closeEvent(event)

    def export_graph(self, graph):
        if self.mode.currentText() == 'Monitor Only':
            self.show_error('Monitor Only never saves experimental files. Graph export is available in acquisition views.')
            return
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Export graph', '', 'PNG image (*.png)')
        if not filename:
            return
        try:
            from pyqtgraph.exporters import ImageExporter
            exporter = ImageExporter(graph.getPlotItem())
            exporter.parameters()['width'] = 1800
            exporter.export(filename)
            self.message.setText('Exported graph: ' + filename)
        except Exception as exc:
            self.show_error('Graph export failed: ' + str(exc))

    def update_cursor(self, event):
        if self.tabs.currentIndex() != 1:
            return
        position = event[0]
        if self.stats_spectrum.sceneBoundingRect().contains(position):
            point = self.stats_spectrum.getViewBox().mapSceneToView(position)
            self.cursor_readout.setText(f'Cursor: {point.x():.7g} nm | {point.y():.7g} V (visual coordinate)')


def build_v4(window, layout):
    layout.setSpacing(3)
    layout.setContentsMargins(8, 6, 8, 6)
    for progress in (window.progress, window.series_bar):
        progress.setMaximumHeight(18)
    window.monitor_last_seen = {}
    window.monitor_details.setWordWrap(True)
    window.monitor_channels.setWordWrap(True)
    window.monitor_quality = QtWidgets.QLabel('Stopped — no live monitoring')
    window.monitor_quality.setWordWrap(True)
    window.pause_button = QtWidgets.QPushButton('Pause monitoring')
    style_button(window.pause_button, 'stop')
    window.pause_button.setEnabled(False)
    window.pause_button.clicked.connect(window.pause_requested.emit)
    window.advanced_form.addRow(window.pause_button)
    window.advanced_form.addRow(window.monitor_quality)
    def monitoring_visibility(*args):
        active = window.mode.currentText() == 'Monitor Only'
        window.pause_button.setVisible(active)
        window.monitor_quality.setVisible(active)
        QtCore.QTimer.singleShot(0, window.resize_top_area)
    window.mode.currentIndexChanged.connect(monitoring_visibility)
    window.clock_timer.timeout.connect(window.update_monitor_freshness)

    body = window.stats_page.layout()
    old = body.takeAt(0).layout()
    widgets = []
    while old.count():
        widgets.append(old.takeAt(0).widget())
    window.convergence_option_widgets = widgets
    window.convergence_option_grid = QtWidgets.QGridLayout()
    body.insertLayout(0, window.convergence_option_grid)
    for widget in widgets[1::2]:
        widget.setMinimumWidth(90)
        widget.setMaximumWidth(180)
    toggles = QtWidgets.QHBoxLayout()
    window.show_overlays = QtWidgets.QCheckBox('Individual sweeps (latest 100 displayed)')
    window.show_overlays.setChecked(True)
    window.show_mean = QtWidgets.QCheckBox('Mean')
    window.show_mean.setChecked(True)
    for widget in (window.show_overlays, window.show_mean):
        toggles.addWidget(widget)
        widget.toggled.connect(window.redraw_statistics)
    window.cursor_readout = ElidedPathLabel()
    window.cursor_readout.setText('Cursor: move over the spectrum for coordinates')
    toggles.addWidget(window.cursor_readout, 1)
    window.history_refresh_button = QtWidgets.QPushButton('Refresh history')
    style_button(window.history_refresh_button, 'neutral')
    def refresh_history():
        controller = getattr(window, 'controller', None)
        if controller and not (controller.running or controller.confirming or controller.editing):
            controller.history_key = None
            controller.history_frozen = False
            controller.refresh_history()
    window.history_refresh_button.clicked.connect(refresh_history)
    toggles.addWidget(window.history_refresh_button)
    body.insertLayout(2, toggles)
    # A wrapped QLabel makes QScrollArea use the entire layout's preferred
    # height-for-width, including preferred plot heights. Keep the scientific
    # note scrollable without forcing every graph below the viewport.
    window.stats_summary.setWordWrap(False)
    window.stats_summary.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
    for label in window.stats_page.findChildren(QtWidgets.QLabel):
        if label.text().startswith('Pointwise Student-t intervals'):
            note = QtWidgets.QPlainTextEdit(label.text())
            note.setReadOnly(True)
            note.setFixedHeight(42)
            note.setStyleSheet('background: transparent; color: #64748b; border: none; font-size: 11px;')
            body.replaceWidget(label, note)
            label.deleteLater()
            break
    window.tabs.removeTab(1)
    window.stats_scroll = QtWidgets.QScrollArea()
    window.stats_scroll.setWidgetResizable(True)
    window.stats_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    window.stats_scroll.setWidget(window.stats_page)
    window.tabs.addTab(window.stats_scroll, 'Convergence')
    window.stats_spectrum.addLegend(offset=(12, 12))
    window.cursor_proxy = pg.SignalProxy(window.stats_spectrum.scene().sigMouseMoved, rateLimit=20, slot=window.update_cursor)
    menu = window.menuBar().addMenu('Graphs')
    for label, graph in [('Export acquisition spectrum…', window.spectrum), ('Export power graph…', window.power_plot),
                         ('Export convergence spectrum…', window.stats_spectrum), ('Export relative CI…', window.relative_plot),
                         ('Export coverage…', window.coverage_plot)]:
        menu.addAction(label, lambda checked=False, plot=graph: window.export_graph(plot))

    # Bound the rarely expanded header on smaller displays, preserving graph area.
    top_content = QtWidgets.QWidget()
    top_layout = QtWidgets.QVBoxLayout(top_content)
    top_layout.setContentsMargins(0, 0, 0, 0)
    monitor_widgets = (window.monitor_readout, window.monitor_details, window.monitor_channels)
    while layout.count() and layout.itemAt(0).widget() is not window.tabs:
        item = layout.takeAt(0)
        if item.widget() in monitor_widgets:
            continue
        if item.widget():
            top_layout.addWidget(item.widget())
        elif item.layout():
            top_layout.addLayout(item.layout())
    window.top_content = top_content
    window.top_scroll = QtWidgets.QScrollArea()
    window.top_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    window.top_scroll.setWidgetResizable(True)
    window.top_scroll.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Maximum)
    window.top_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    window.top_scroll.setWidget(top_content)
    layout.insertWidget(0, window.top_scroll)
    taken = window.acquisition_form.takeRow(window.acquisition_form.rowCount() - 1)
    action_layout = taken.fieldItem.layout()
    action_layout.setParent(None)
    window.action_panel = QtWidgets.QWidget()
    window.action_panel.setLayout(action_layout)
    layout.insertWidget(1, window.action_panel)
    for index, widget in enumerate(monitor_widgets, 2):
        layout.insertWidget(index, widget)
    window.tabs.currentChanged.connect(lambda index: window.action_panel.setVisible(index == 0))
    for panel in window.panels.values():
        panel.details_button.toggled.connect(lambda: QtCore.QTimer.singleShot(0, window.resize_top_area))
    window.tabs.currentChanged.connect(lambda: QtCore.QTimer.singleShot(0, window.resize_top_area))
    window.tabs.currentChanged.connect(lambda: window.redraw_statistics())
    window.counts.setWordWrap(True)
    window.timing.setWordWrap(True)
    window.convergence.setWordWrap(True)
    window.connection_summary.setWordWrap(True)
    window.message.setWordWrap(True)
    layout.removeWidget(window.message)
    layout.removeWidget(window.connection_summary)
    window.connection_summary.setMaximumWidth(450)
    window.statusBar().addWidget(window.message, 1)
    window.statusBar().addPermanentWidget(window.connection_summary)
    window.path_preview.setToolTip(window.folder.text())
    window.abort_button.setToolTip('Request cancellation and a controller stop when possible; this is not a verified hardware emergency stop.')
    window.stop_button.setToolTip('Finish the current measurement, finalize its files, then stop. During settling, stop before starting a scan.')
    window.monitor_interval.setToolTip('Software read interval. During Monitor Only this can be changed without writing instrument parameters.')
    for widget in (window.experiment, window.subcategory, window.measurement):
        widget.setMaxLength(120)
    window.experiment.setFocus()
    monitoring_visibility()
    window.resize_top_area()
