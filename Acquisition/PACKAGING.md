# Packaging and installation validation

Windows Python 3.9 x64 was tested in the existing supported environment and an independent fresh venv with pinned requirements-windows-lock.txt. Startup checks create temporary configuration, construct the GUI, then close without connecting instruments. `python doctor.py --gui-smoke` verifies dependencies and GUI startup. Existing machine environments and laboratory configuration were not modified.

A separate build venv with PyInstaller 6.11.1 produced a one-directory Windows executable. `build_standalone.ps1 -BuildPython <build-venv-python> -OutputDirectory <new-directory>` refuses overwrite, includes the Conda libffi runtime when required, and runs the frozen `--self-test`. The first prototype exposed a missing libffi dependency; the recipe fixes it. Manufacturer driver DLLs remain external. This local startup test does not establish operation on every clean Windows machine.

Public release assets contain source, not this locally generated binary: bundled third-party licensing/notices and contents require a separate full redistribution review. Build on Windows; see [PyInstaller 6.11.1 manual](https://pyinstaller.org/en/v6.11.1/).

Run setup.bat then launch.bat from the extracted Acquisition folder. Optional `launch.bat --simulate` uses temporary isolated configuration and data. update.bat installs into a new version directory after checksum and ZIP path validation; it never launches the app. Keep old directories for rollback. Do not change machine-wide execution policy.
