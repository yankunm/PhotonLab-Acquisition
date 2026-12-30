# v0.5 scientific validation correction

## Root cause and evidence boundary

v0.4 `storage/history.py:spectrum` rejected any zero or negative adjacent actual-wavelength difference using a strict monotonicity condition. The rejection occurred after raw CSV saving, and the coordinator promoted it to acquisition failure. Thus repeated quantized actual values alone could produce the reported failure even after successful capture. This is a confirmed code-level cause matching the reported message.

The saved failed measurement subsequently became available through the authorized local synchronization workflow and was inspected read-only. Offline validation confirmed repeated forward-ordered readouts, and exposed a second issue: the actual and set-wavelength axes differ, so programmed-range validation must use the recorded command trajectory rather than pretending actual readback equals command. Private measurement values, counts, hashes, plots and derived data remain in the Research Workspace, not this distribution. Exact physical accuracy/tracking causes still require an independent reference.

## Corrected policy

1. Inspect finite actual wavelength and signal arrays in their original order. Require at least three unique actual values and nonzero net span. Acquisition also checks direction against the requested forward direction, independent command ordering where recorded, endpoint coverage, gaps, scan activation, changed recorder contents and settings stability.
2. Default acquisition permits zero adjacent differences but rejects negative directed steps, including a small excursion. No sort is used to decide whether a sweep is forward. A significant return or a complete out-and-back trajectory is rejected before grouping.
3. After these order checks, group exactly equal actual wavelengths and average the corresponding raw-voltage samples. Each acquisition still contributes one sweep to statistical N, not one independent observation per duplicate. Use a normalized accumulation to avoid overflow; preserve exact unique-input values.
4. The lower-level preparation API can accept a positive fluctuation bound only with explicit independent uncertainty evidence, a monotonic set-wavelength channel, and maximum cumulative drawdown within that bound. Recorder step size is not treated as a wavelength-accuracy certificate. This opt-in API is not automatically enabled for unqualified real data.
5. Interpolate the derived unique trace onto the existing common measured grid without extrapolation. The original stored samples and ordering remain unchanged. Exact-duplicate averaging is a within-wavelength reduction, not smoothing across neighboring resonances. Experimental drift, correlated errors and ambiguity at the wavelength-resolution limit still require operator review.
6. A raw acquisition can finalize successfully while scientific QC fails. Such a trace is excluded from convergence, the series stops before another scan, and the completion warning explains why. Acquisition/transport/storage failures remain failures. Failed v0.4 records are not silently rewritten or reclassified.

Tests cover ascending/descending duplicates, known means, extreme finite values, unchanged input arrays, small unqualified fluctuations, qualified bounded fluctuations, cumulative drawdown, true return segments, invalid commanded order, distinct raw/QC outcomes and history import. Fixtures are generated synthetic arrays; they do not reproduce a laboratory trace.

## Compatibility

Required configuration includes finite scan bounds/speed/step, known recorder channel IDs, power range/autorange/averaging count/wavelength correction and actual meter/sensor identities for combined spectra. Invalid essentials identify their exact field. Responsivity, derived averaging-time and optional current diagnostics do not define raw-voltage spectral compatibility; unsupported diagnostics remain in raw snapshots but are omitted from the compatibility fingerprint. Valid other response-affecting settings still compare, and unsupported mutable settings are not guessed. Classification, raw-file hashes, provenance, post-run settings, QC and recorder freshness checks remain required.

The original numerical Student-t/statistics reference tests remain applicable; see SCIENTIFIC_VALIDATION.md.

## Set axis versus actual axis

When an independently recorded `CTL Set Wavelength (nm)` channel exists, it must itself be finite, correctly sized and nondecreasing/decreasing in the requested scan direction. A command return is rejected even if actual wavelength happens to remain monotonic. Use this verified ordered axis to establish forward-window coverage. Actual measured wavelength remains the scientific x-coordinate; actual/set tracking disagreement is reported separately and does not establish calibrated wavelength error.

A discretely sampled recorder need not land exactly on each programmed endpoint. The explicit forward coverage criterion allows at most five configured recorder increments at either endpoint **and** requires at least99.99% of the programmed span, with no native command gap over four increments. Both bounds must pass; missing large sections cannot be concealed by an actual-axis offset. The criterion is a declared data-coverage policy, not a manufacturer wavelength-accuracy specification. It does not synthesize the missing endpoints or extrapolate beyond measured data. Without the command channel, retain the conservative actual-only two-increment endpoint criterion.

Synthetic counterexamples test command return hidden behind monotonic actual values, incomplete command coverage and genuine actual-axis returns. The originally failed metadata remains excluded from automatic history because its failure/final-state evidence was never completed; offline derived analysis does not rewrite that provenance.
