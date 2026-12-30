# v0.5 packaging and startup validation

Windows Python3.9 x64 with the existing pinned requirements and independently populated clean venv passed full regressions and GUI startup. `doctor.py --gui-smoke` creates temporary configuration and closes without workers/connections or experimental files. `setup.bat` repairs the local release environment before selecting a shared environment; no machine environment was changed by these tests.

The final one-directory Windows build used the already installed isolated PyInstaller6.11.1 environment and the versioned build_standalone.ps1 recipe. Frozen `--self-test` passed, repeated with PATH limited to Windows directories. Manufacturer driver DLLs remain external. The public source recipe does not constitute clean-OS/USB certification. Bundled third-party notices/privacy/licensing need a full redistribution review before offering a binary.

Extract into a NEW directory. Run setup.bat then launch.bat. Keep old releases/configuration for rollback. update.ps1 retains the exact asset naming and checksum/path validation. Offline updater and temporary shortcut tests passed; online asset verification follows publication. No machine-wide execution-policy change is needed.
