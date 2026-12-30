"""Offline dependency verification and isolated GUI startup; never connect hardware."""
import argparse
import importlib.metadata
import json
import platform
import struct
import sys
import tempfile
from pathlib import Path


def check_dependencies():
    errors, packages = [], {}
    for line in (Path(__file__).parent / 'requirements.txt').read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        name, wanted = line.split('==')
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = 'missing'
        packages[name] = actual
        if actual != wanted:
            errors.append(f'{name}: expected {wanted}, found {actual}')
    if sys.version_info[:2] != (3, 9):
        errors.append('Use Python 3.9 for this pinned release')
    if struct.calcsize('P') != 8:
        errors.append('A 64-bit Python process is required by TLPM_64.dll')
    return dict(ok=not errors, python=platform.python_version(), bits=struct.calcsize('P') * 8,
                packages=packages, errors=errors)


def gui_smoke():
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PyQt5 import QtWidgets, QtGui
    from photonlab import local_config
    from photonlab.gui.main_window import MainWindow
    from photonlab.gui.controller import ApplicationController
    with tempfile.TemporaryDirectory(prefix='photonlab-startup-check-') as temporary:
        previous = local_config.CONFIG_DIR, local_config.CONFIG_PATH
        local_config.CONFIG_DIR = Path(temporary)
        local_config.CONFIG_PATH = Path(temporary) / 'acquisition.json'
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        window = MainWindow()
        controller = ApplicationController(window)
        window.controller = controller
        window.show()
        app.processEvents()
        assert not controller.workers and not controller.connected and not controller.running
        assert not local_config.CONFIG_PATH.exists(), 'Startup unexpectedly wrote machine configuration'
        assert not list(Path(temporary).glob('**/*_metadata.json'))
        window.close()
        controller.timer.stop()
        controller.history_timer.stop()
        window.path_timer.stop()
        window.clock_timer.stop()
        window.preferences.stop()
        window.deleteLater()
        app.processEvents()
        local_config.CONFIG_DIR, local_config.CONFIG_PATH = previous
    return 'GUI startup passed in temporary configuration; no workers, connections or experimental files'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--gui-smoke', action='store_true')
    arguments = parser.parse_args()
    result = check_dependencies()
    if result['ok'] and arguments.gui_smoke:
        result['startup'] = gui_smoke()
    if not arguments.quiet or not result['ok']:
        print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
