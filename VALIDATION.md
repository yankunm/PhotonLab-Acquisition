# Software validation — v0.3-dev

The private candidate passed 79 unittest tests under Python 3.9.23, NumPy 1.26.4, SciPy 1.13.1, PyQt5 5.15.11 and PyQtGraph 0.13.7. The sanitized snapshot is separately regression-tested before publication; see TEST_RESULTS.txt for its actual result.

Coverage includes GUI startup/modes, destination validation/date rollover, fresh-setting confirmation/cancel/context changes, Monitor Only read-only behavior, historical compatibility/provenance/deduplication, reference Student-t statistics/ROI/near-zero tolerance, progress/ETA, simulated acquisition/finalization, stop/abort/failure paths, mocked Thorlabs ABI/settings validation and shutdown. The synthetic screenshots were visually inspected; unit scaling and CI-fill bounds have regression checks.

PowerShell updater and shortcut scripts were parsed successfully and manually reviewed. They were not run against a fresh computer. No physical instruments, scans, detector zeroing, settings writes, experimental acquisition or deployment occurred during development. TLPM getter/discovery signatures were verified against the installed manufacturer TLPM.h; the API contracts were tested with mocks. A standalone executable was not built (PyInstaller unavailable).

Release review excludes private repository history, private status documents, original machine/laboratory configuration, legacy validation utilities, raw data, vendor binaries, caches and local environments. Device identifiers in tests are explicitly synthetic. Every distributed source/document and screenshot was reviewed; PUBLIC_FILE_MANIFEST.json lists exact file hashes. No claims of experimental calibration, hardware synchronization or total uncertainty validation are made.
