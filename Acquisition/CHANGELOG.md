# v0.3-dev

- Preserved light controls, dark acquisition plots, blue/green traces, centralized button roles and compact instrument settings.
- Fixed wavelength labels, invalid-destination Start gating, connection summary, mode-specific axes and wheel protection. Added folder completion and persistent destination preferences.
- Added read-only Monitor Only using serialized instrument workers, independent of measurement storage.
- Added conservative finalized-history discovery with explicit classification, settings/channel compatibility, file manifests, native completeness checks and content deduplication. Legacy/ambiguous data is excluded without modification.
- Added separate convergence view with overlays, mean, sample SD, pointwise Student-t CI, relative CI, ROI, absolute near-zero tolerance, coverage history and assumption-labeled additional-sweep estimates.
- Added finalized-new/combined counts, whole-cycle ETA, elapsed/series progress, fresh-setting preflight, Cancel-default confirmation and distinct completion outcomes.
- Moved analysis notifications after metadata finalization. Added native forward-coverage checks, stale-content rejection and configuration consistency checks. Digital data that includes return is explicitly labeled as not wavelength-aligned.
- Added actual Thorlabs meter/sensor identity reads, driver/resource discovery, and fixed meter configuration API argument/validation/readback defects. Added isolated simulation launch mode, regression tests and simulated screenshots.
- Added GUI local configuration, first-launch setup dialog, versioned update/shortcut scripts and installation/rollback/hardware-validation documentation.

This is a software-tested development preview. Physical acquisition, device-specific settings writes, recorder freshness behavior and uncertainty/calibration models require laboratory validation. Instrument-setting GUI expansion and standalone packaging remain unfinished.
