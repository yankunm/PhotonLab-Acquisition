# v0.5 requirement traceability

| Priority | Implementation | Evidence / disposition |
|---|---|---|
|1 Ordered actual wavelength QC, duplicate means, raw preservation | analysis/wavelength.py; storage/history.py; acquisition/coordinator.py | test_v05_science_timing.py, existing science/storage/acquisition tests; V05_SCIENTIFIC_REVIEW.md. Read-only local failed-data validation completed; detailed private results remain in Research Workspace; no unverified fluctuation tolerance enabled. |
|2 Essential versus optional history settings | storage/history.py; gui/controller.py | Exact-field, optional-known/unsupported, missing identity, incompatible setting, malformed value and empty-history tests. Original unsupported analog-slope diagnostic identified privately; normalized compatibility succeeds. |
|3 Steady Start button | gui/controller.py | One bounded nonblocking idle poll per device; conditional enablement;12 repeated polls cause no disable transition; explicit pending/fault safety tests remain. |
|4 Full-cycle duration | acquisition/timing.py; progress.py; gui/controller.py; main_window.py; v3_features.py | V05_TIMING.md; reference/configuration/persistence/failure/outlier/phase/overrun tests. Physical phase refinement pending. |
|5 Floating advanced controls | gui/overlays.py; main_window.py | Apply/Cancel, no running edit, graph size tests;1024x768,1366x768,1920x1080 and150% screenshot configurations. |
|6 Floating actual/verified settings | gui/instrument_panel.py; settings_dialog.py; controller.py | Singleton/no-write-on-open/refresh tests; grouped actual readbacks and units; verified Apply regressions retained. |
|7 Regression, usability and release | tests/; manifests; validation/release docs | Full suite against sanitized candidate, startup and download/archive verification. No real data in public fixtures. |

Operating boundaries: no physical instrument operation, remote scans, automatic deployment, raw-data modification, private-data transfer, tag overwrite, paid services or weakened safety control.
