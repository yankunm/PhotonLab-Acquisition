# Known limitations — v0.4-dev

All physical instrument behavior remains unvalidated in this development session. Automated integration uses simulations and mocks. A blocked native driver cannot safely be killed by a Python thread; the connection is quarantined, shutdown waits/reports failure, and no overlapping replacement connection is allowed. Abort is not a physical interlock.

Recorder/scope channel editing is deferred because verified allowed signal-ID choices are unavailable. Optical saturation is not inferred from a driver overflow flag. Scope timescale is labeled native units pending device documentation. Optional current/calibration/quality getters depend on the driver and sensor.

Raw analog data remains volts. No experimental voltage-to-power calibration, hardware synchronization, definitive forward-only digital cropping or complete systematic uncertainty budget is claimed. Pointwise Student-t intervals assume independent stationary sweeps and are not simultaneous bands or total uncertainty. Additional-sweep estimates share those assumptions.

History conservatively excludes ambiguous legacy records, missing evidence, mismatched provenance and duplicate native content. Two genuinely independent identical traces may be excluded. Parsed caching is bounded; each real discovery still hashes files for integrity. Latest 100 overlays are displayed; all accepted sweeps contribute numerically.

The five-minute software stress test is finite evidence, not a multi-hour or physical endurance claim. The standalone executable starts locally, but public binary redistribution is deferred until a complete bundled dependency/license and privacy review. Source installation requires Python and separately installed vendor drivers. Future instruments, firmware-specific enum editing and experimental calibration need separate evidence.
