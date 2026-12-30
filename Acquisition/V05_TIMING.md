# Full-cycle timing revision

For the supplied comparable 1510–1630 nm, approximately5 nm/s configuration, native scan time is about24 seconds. The former preflight formula added only settling (normally3 seconds), yielding about27 seconds plus an unspecified overhead message; the user observed roughly25 seconds. The new initial full-cycle reference is42 seconds, based on the operator's successful-cycle evidence, adjusted for configured settling. It is not inferred from the abnormal54-second failed validation run.

Only matching scan range/speed and a wide-scan mode receive that reference. Other configurations use an explicitly provisional estimate:1.5×native duration + settling +5 seconds, covering return/preparation/retrieval/processing/file and metadata work; non-scanning recordings use recording duration +3 seconds. These allowances are estimates requiring hardware refinement, not measured phase timings.

Locally observed successful full cycles override the seed using a rolling median of up to20 durations per mode/configuration/logging/settling/simulation signature, at most64 signatures. Failed and QC-rejected cycles are excluded from persistent learning; large abnormal outliers are excluded after three ordinary samples. Simulation and real runs have different keys. Native timing is displayed separately.

The live estimate uses full elapsed cycles, controller remaining time plus a provisional20% full-cycle finalization tail as a lower bound, and explicit current phase labels. If a cycle exceeds its model, the GUI says the estimate is exceeded and still active instead of displaying a false negative or completed countdown. Successful completion still follows file/metadata finalization.

The42-second reference is user-supplied; no new physical acquisition was performed to verify it. Simulated tests check comparable/unrelated configuration handling, persistence, failed/outlier exclusions, phase timing floors and overruns.
