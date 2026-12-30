> Historical v0.4 scope retained below; current feedback traceability is REQUIREMENTS_V05.md.

# Sanitized requirement and evidence summary

The complete private audit retains 606 entries from the original missions. This summary covers public engineering scope without reproducing private project instructions. Physical validation is pending for every instrument-dependent claim.

| Area | Implementation | Evidence / disposition |
|---|---|---|
| Serialized communication, timeout quarantine, shutdown | photonlab/acquisition/worker.py; coordinator.py; main.py | test_acquisition.py; test_v04_safety_settings.py. Native calls cannot safely be force-killed; no emergency interlock claim. |
| Actual/proposed settings | photonlab/instruments/settings.py; adapters; gui/settings_dialog.py | test_v04_safety_settings.py; test_v04_adapters_uncertainty.py; API matrix. Unknown channel enum editing deferred. |
| Monitor Only, pause, live interval, stale state | acquisition/monitor.py; gui/v4_features.py | test_v04_monitor_history.py; five-minute SOAK.md. No scan, setting writes, zeroing or experimental saves. |
| History integrity, compatibility, deduplication | storage/history.py | test_storage.py; test_v04_monitor_history.py, including 200 distinct records. Ambiguous legacy excluded. |
| Native-grid convergence and stable moments | analysis/convergence.py | test_science.py; test_v04_science.py; independent SCIENTIFIC_VALIDATION.md. Statistical assumptions explicit. |
| Bounded plotting, export, ROI, units, interaction | gui/plotting.py; gui/v3_features.py | test_gui.py; test_v04_gui.py; PERFORMANCE.md; synthetic screenshots. Latest 100 overlays shown; all accepted sweeps analyzed. |
| Progress, counts, ETA, confirmation/completion | acquisition/progress.py; gui/controller.py; gui/v3_features.py | test_acquisition.py; test_v04_gui.py; dialog screenshots. Counts follow file finalization. |
| Timing and uncertainty evidence | acquisition/coordinator.py; analysis/uncertainty.py | test_v04_adapters_uncertainty.py. Host brackets/clock evidence implemented; physical alignment/calibration unresolved. |
| Durable data and immutable provenance | storage/dataset.py; storage/history.py | test_storage.py; test_v04_science.py. Raw data preserved, failed/interrupted metadata excluded. |
| Small screens, DPI and accessible actions | gui/main_window.py; gui/v4_features.py | screenshots at 1024x768, 1366x768, 1500x1060 and 1280x800 at 150%; GUI regression tests. |
| Local configuration and dependencies | local_config.py; doctor.py; setup.bat | test_v04_installation.py; clean environment full regression and startup. Actual target-machine drivers pending. |
| Update, shortcut, rollback | update.ps1; create-shortcut.ps1 | Real temporary shortcut, offline update, bad checksum/path escape/overwrite rejection tests. Existing releases preserved. |
| Standalone Windows startup | build_standalone.ps1; main.py --self-test | Final local frozen GUI startup, also with minimal Windows PATH. Public binary withheld pending full bundle review. |
| Adapter extensibility and future science | instruments adapters; analysis/uncertainty.py; storage metadata | Interfaces implemented; additional devices, calibration registry, reflectance/transmission and automated report integrations deferred. |
| Independent review and refinement | REVIEW.md | Separate review pass by the same agent; listed defects fixed with regression cases. No external human review claimed. |
| Release and privacy | PUBLIC_FILE_MANIFEST.json; SHA256SUMS.txt | Exact sanitized source tested; manifest and archive integrity verified. No research data, private config or vendor binaries. |
