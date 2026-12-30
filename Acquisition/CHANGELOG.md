# v0.5-dev

- Replace strict actual-wavelength monotonicity with order-first QC: legitimate exact duplicates are grouped and signal-averaged only after rejecting reversals. Raw ordering/files remain untouched. Verified-bound fluctuation handling is available only with independent evidence and a monotonic set-wavelength channel; automatic acquisition remains conservative by default.
- Distinguish raw capture finalization, scientific QC and convergence eligibility. A rejected trace remains saved and stops further repetitions with an explicit quality outcome. Stale recorder, settings changes, timeouts and I/O faults retain failure behavior.
- Essential history parameters receive specific diagnostics; unsupported optional current/responsivity/derived-time diagnostics do not poison compatibility. No missing essential value is silently accepted. Suppress irrelevant history-disabled warnings in empty destinations.
- Separate bounded idle polling from explicit blocking operations; update Start enablement only on availability transitions.
- Add configuration-scoped full-cycle ETA, the operator-provided comparable 42-second reference, successful local timing history, controller remaining-time floor with a finalization allowance and explicit overrun status.
- Replace inline advanced and instrument settings with floating windows, transactional advanced Apply/Cancel, grouped actual values/units, read-only inspection, verified editing and refresh. Keep graphs at their original size.
- Versioned shortcut/build naming advances to v0.5-dev; updater asset naming and earlier releases are preserved.
