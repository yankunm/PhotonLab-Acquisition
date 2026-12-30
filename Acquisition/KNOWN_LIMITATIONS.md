# v0.5-dev limitations

The saved real measurement was evaluated read-only after local synchronization. Wavelength-processing and compatibility fixes passed that offline evaluation; detailed results remain private in the Research Workspace. The original failed record lacks completed final-state/freshness attestations and is not silently certified or imported. Physical absolute wavelength accuracy and detector calibration remain unestablished.

The acquisition path accepts ordered exact duplicates. It does not invent a tolerance for actual-wavelength reversals; positive bounded-fluctuation handling requires independently qualified evidence and a monotonic set-wavelength channel in the preparation API. No automatic cropping or sorting away a return segment occurs. Legacy failed files are not automatically promoted to complete.

All new hardware-dependent behavior requires supervised validation. Stop/Abort are software requests, not an optical interlock. Native driver calls cannot safely be force-killed; timeout quarantine and unresolved-session closure remain in force. Unknown writable signal enums are not guessed. Optical saturation interpretation, voltage-to-power calibration, hardware synchronization and total systematic uncertainty remain unvalidated. Analog data remains raw volts.

ETA allowances are provisional except the explicitly identified operator reference and locally observed successful cycles. No measured per-phase real-hardware latency is claimed. Optional capability/identity behavior depends on the actual controller, driver and sensor.

Public distribution supplies source. Frozen-build recipe remains available, but no standalone binary redistribution is claimed. Existing v0.4 capability/limitations and retained previous versions are not automatically certified by a software-only regression.
