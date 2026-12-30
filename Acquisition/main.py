import sys

from PyQt5 import QtCore, QtWidgets
import pyqtgraph as pg

from photonlab.gui.main_window import MainWindow
from photonlab.gui.controller import ApplicationController


class PhotonLabWindow(MainWindow):

    def closeEvent(self, event):

        if self.controller.running:
            QtWidgets.QMessageBox.warning(
                self,
                "Acquisition running",
                "Stop acquisition before closing."
            )

            event.ignore()
            return

        if self.controller.pending:
            QtWidgets.QMessageBox.warning(
                self,
                "Instrument communication",
                "An instrument operation is still pending."
            )

            event.ignore()
            return

        self.controller.timer.stop()

        failed = []

        for name, worker in self.controller.workers.items():
            if not worker.close(timeout=5):
                failed.append(name)

        if failed:
            QtWidgets.QMessageBox.warning(
                self,
                "Shutdown warning",
                "Workers did not close cleanly: "
                + ", ".join(failed)
            )

            event.ignore()
            return

        event.accept()


def main():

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


    window = PhotonLabWindow()
    controller = ApplicationController(window)

    window.controller = controller

    window.show()

    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
