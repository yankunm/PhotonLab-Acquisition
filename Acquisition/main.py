import sys

from PyQt5 import QtCore, QtWidgets
import pyqtgraph as pg

from photonlab.gui.main_window import MainWindow
from photonlab.gui.controller import ApplicationController


class PhotonLabWindow(MainWindow):

    def closeEvent(self, event):

        if getattr(self, '_shutdown_waiting', False):
            if any(worker.thread.is_alive() for worker in self.controller.workers.values()):
                event.ignore()
                return
            self.shutdown_timer.stop()
            failures = [name for name, worker in self.controller.workers.items() if worker.close_error]
            if failures and not getattr(self, '_allow_uncertain_close', False):
                self.message.setText('Device disconnect could not be verified: ' + ', '.join(failures))
                if not getattr(self, '_close_failure_dialog', None):
                    from photonlab.gui.button_styles import style_button
                    dialog = QtWidgets.QDialog(self)
                    dialog.setWindowTitle('Disconnect verification failed')
                    body = QtWidgets.QVBoxLayout(dialog)
                    label = QtWidgets.QLabel('All software communication threads have ended, but the driver reported a disconnect error. '
                                            'Closing this application does not establish a physically safe instrument state. Inspect the instruments locally.')
                    label.setWordWrap(True)
                    body.addWidget(label)
                    keep = QtWidgets.QPushButton('Keep open')
                    close = QtWidgets.QPushButton('Close application')
                    style_button(keep, 'neutral')
                    style_button(close, 'stop')
                    keep.setDefault(True)
                    close.setAutoDefault(False)
                    def close_confirmed():
                        self._allow_uncertain_close = True
                        dialog.accept()
                        self.close()
                    close.clicked.connect(close_confirmed)
                    keep.clicked.connect(dialog.reject)
                    body.addWidget(keep)
                    body.addWidget(close)
                    dialog.setMinimumWidth(500)
                    self._close_failure_dialog = dialog
                self._close_failure_dialog.show()
                event.ignore()
                return
            self._closing = True
            event.accept()
            return

        if self.controller.running:
            QtWidgets.QMessageBox.warning(
                self,
                "Acquisition running",
                "Stop acquisition before closing."
            )

            event.ignore()
            return

        if self.controller.pending or self.controller.confirming or self.controller.editing:
            QtWidgets.QMessageBox.warning(
                self,
                "Instrument communication",
                "An instrument operation is still pending."
            )

            event.ignore()
            return

        self.controller.timer.stop()
        self.controller.history_timer.stop()
        self.path_timer.stop()
        self.clock_timer.stop()
        if self.preferences.isActive():
            self.preferences.stop()
            self.persist_destination()
        self.controller.shutting_down = True
        self.centralWidget().setEnabled(False)
        self.controller.update_ready()

        for worker in self.controller.workers.values():
            worker.close(timeout=0)
        if self.controller.workers:
            self._shutdown_waiting = True
            self.message.setText('Waiting for instrument workers to close; the interface remains responsive…')
            self.shutdown_timer = QtCore.QTimer(self)
            self.shutdown_timer.timeout.connect(self.close)
            self.shutdown_timer.start(50)
            event.ignore()
            return
        self._closing = True
        event.accept()



def main():
    simulation_config = None
    if '--simulate' in sys.argv:
        import tempfile
        import json
        from pathlib import Path
        from photonlab import local_config
        simulation_config = tempfile.TemporaryDirectory(prefix='photonlab-simulation-')
        local_config.CONFIG_DIR = Path(simulation_config.name)
        local_config.CONFIG_PATH = local_config.CONFIG_DIR / 'acquisition.json'
        local_config.CONFIG_PATH.write_text(json.dumps({'data_root': str(local_config.CONFIG_DIR / 'data')}), encoding='utf-8')

    QtWidgets.QApplication.setAttribute(
        QtCore.Qt.AA_EnableHighDpiScaling, True
    )
    QtWidgets.QApplication.setAttribute(
        QtCore.Qt.AA_UseHighDpiPixmaps, True
    )

    pg.setConfigOptions(
        useOpenGL=False,
        antialias=True
    )

    app = QtWidgets.QApplication(sys.argv)

    app.setStyle("Fusion")

    app.setStyleSheet("""
        QWidget {
            background-color: #f5f7fa;
            color: #243247;
            font-family: "Segoe UI";
            font-size: 13px;
        }

        QGroupBox {
            background: #ffffff;
            border: 1px solid #dce2e9;
            border-radius: 9px;
            margin-top: 14px;
            padding: 8px;
            font-weight: 600;
        }

        QGroupBox::title {
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 6px;
        }

        QLabel {
            background: transparent;
        }

        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
            background: #ffffff;
            border: 1px solid #cdd6e1;
            border-radius: 6px;
            padding: 5px 8px;
            min-height: 20px;
            selection-background-color: #2868c7;
        }

        QLineEdit:focus, QComboBox:focus,
        QSpinBox:focus, QDoubleSpinBox:focus {
            border: 1px solid #2868c7;
        }

        QComboBox::drop-down {
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 24px;
            border-left: 1px solid #dce2e9;
            border-top-right-radius: 6px;
            border-bottom-right-radius: 6px;
            background: #edf2f8;
        }
        QComboBox QAbstractItemView {
            background: white;
            selection-background-color: #e0eaf7;
            selection-color: #243247;
            padding: 4px;
        }
        QSpinBox::up-button, QDoubleSpinBox::up-button,
        QSpinBox::down-button, QDoubleSpinBox::down-button {
            width: 20px;
            border: none;
            border-left: 1px solid #dce2e9;
            background: #edf2f8;
        }

        QPushButton, QToolButton {
            background: #edf2f8;
            color: #34465c;
            border: 1px solid #d6dee8;
            border-radius: 6px;
            padding: 6px 12px;
        }

        QPushButton:hover, QToolButton:hover {
            background: #e0eaf7;
            border-color: #a9bdd6;
        }

        QPushButton:pressed {
            background: #d2e1f3;
        }

        QPushButton:disabled, QToolButton:disabled {
            background: #f1f3f6;
            color: #a0a9b5;
            border-color: #e3e7ec;
        }

        QTableWidget {
            background: #ffffff;
            alternate-background-color: #f5f8fc;
            gridline-color: #e4e9ef;
            border: 1px solid #dce2e9;
        }

        QHeaderView::section {
            background: #eaf0f7;
            color: #34465c;
            padding: 6px;
            border: none;
        }

        QProgressBar {
            background: #e1e7ef;
            border: none;
            border-radius: 5px;
            text-align: center;
        }

        QProgressBar::chunk {
            background: #2868c7;
            border-radius: 5px;
        }
    """)


    try:
        window = PhotonLabWindow()
    except (OSError, ValueError) as exc:
        QtWidgets.QMessageBox.critical(None, "Local configuration could not be read", str(exc) + "\nThe original configuration has not been overwritten. Repair it before restarting.")
        return 2
    controller = ApplicationController(window)
    if '--simulate' in sys.argv:
        from photonlab.instruments.simulated import simulated_registry
        controller.registry = simulated_registry()
        window.setWindowTitle(window.windowTitle() + ' [SIMULATION — no hardware]')

    window.controller = controller

    window.show()
    from photonlab.local_config import CONFIG_PATH
    if not CONFIG_PATH.exists():
        QtCore.QTimer.singleShot(0, window.configure_local)

    result = app.exec_()
    if simulation_config is not None:
        simulation_config.cleanup()
    return result


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        from doctor import gui_smoke
        print(gui_smoke())
        sys.exit(0)
    sys.exit(main())
