# Physical hardware validation checklist

All automated test results in this release are simulations or mocked DLL contracts. An operator must perform these checks in a supervised laboratory session before scientific use. Preserve the previous working release and raw data.

- [ ] Install alongside the previous version on a clean target computer. Confirm existing local configuration remains unchanged until explicitly edited. Verify launcher, shortcut, update and rollback.
- [ ] Confirm actual TOPTICA firmware/model and PM100D meter/sensor identities. Verify manufacturer driver discovery, one-device discovery and manual selection with multiple meters. Check unsupported readouts are labeled appropriately.
- [ ] Confirm startup and Monitor Only do not alter any hardware settings. With safe external observation, monitor either device alone and both devices; compare power/current/wavelength to instrument displays. Confirm no experimental output directories or files are created.
- [ ] Confirm Signal Display channel names, units, refresh behavior and read-only access on the actual firmware. Validate timing and handling of different channel units. Verify unsupported saturation reporting remains explicit.
- [ ] Review safe optical setup and supervision. Confirm Start shows actual range/speed and Cancel is default. Change settings externally during confirmation; verify the run refuses stale settings. Verify pending communication and midnight rollover handling.
- [ ] Acquire one supervised small forward scan. Compare native measured wavelength endpoints, direction, spacing and sample count with controller/vendor tools. Validate the step-size tolerance and reject incomplete/gapped/return-containing traces. Do not weaken checks merely to pass a device quirk without documenting evidence.
- [ ] Verify recorder freshness across repeated scans, including identical sample-count scans. Confirm activation is observed, stale preexisting memory is rejected and new data is retrieved from the intended scan. Current freshness checks are conservative evidence, not a verified device timestamp guarantee; identical content can be rejected even if independently acquired.
- [ ] Verify digital host timestamps and read durations. Digital files currently include scan/return and are not wavelength-aligned or hardware synchronized. Do not use them as a calibrated forward-only spectrum without a separately validated alignment method.
- [ ] Confirm calibration provenance before any voltage-to-power conversion. This release saves raw volts; assess detector linearity, range, autorange effects, saturation, wavelength correction, responsivity, offsets, drift and wavelength accuracy separately.
- [ ] Compare saved CSV rows/channels with vendor exports, metadata manifests, before/after settings and successful-finalization timing. Confirm failed/aborted/incomplete records are excluded from history and raw evidence remains intact.
- [ ] Reuse a carefully curated supported-schema dataset. Confirm existing sweeps load before new acquisition; review overlay, sample SD, Student-t pointwise CI, near-zero tolerance, ROI, coverage and estimate assumptions against independent calculations. Verify classification and actual meter/sensor identity changes exclude history. Never infer polarization from misplaced legacy folders.
- [ ] Test graceful Stop during settling and during a scan. Test Abort with safe supervision, timeout, USB/network loss, full/unwritable disk and shutdown after pending communication resolves. Verify no completion success before all metadata/files finalize.
- [ ] Compare observed whole-cycle ETA/countdown with settling, scan, return, retrieval and save durations. Confirm successful, nonconverged, gracefully stopped, aborted and failed outcomes are distinct.
- [ ] Validate any meter setting API separately before exposing a settings editor. Confirm requested values are supported and every write reads back correctly. The v0.4 editor exposes only documented supported fields; validate device bounds, units, coupling, partial writes and readback before laboratory use. Verify timeout quarantine prevents further ordinary commands.

Record computer, software commit/tag, firmware/driver versions, operator, date, test conditions and evidence in a private laboratory validation record. Do not place device serials, addresses or experimental data in public issue reports.

- [ ] Verify pause/resume, live interval changes, optional scope/current readouts, optical overload interpretation, editable wavelength/range/averaging/scan values, and failed readback on the actual firmware. Never use software Abort as an interlock.

## v0.5 supervised follow-up

- [ ] Inspect the original failed December30 native CSV and metadata read-only after authorized synchronization. Record hashes before/after; quantify actual/set wavelength availability, duplicates, local reversals, drawdown and ordered return evidence. Identify exact unsupported fields from the original snapshot. Do not publish that file or fabricate a fluctuation bound.
- [ ] Compare derived exact-duplicate means to the established scientific processing independently; keep the original raw file unchanged. If small reversals occur, qualify a wavelength uncertainty bound and independent command-order evidence before enabling any tolerance.
- [ ] Confirm raw-capture success, QC rejection and convergence eligibility are clearly distinguished and a rejected trace prevents another automatic repetition.
- [ ] Compare native scan duration,42-second comparable full-cycle reference and measured phase timings; verify local successful-cycle learning, configuration separation and overrun display.
- [ ] Confirm Start remains solid during idle polling, fault/pending safety still blocks acquisition, and overlay Apply/Cancel/Refresh behavior matches the actual firmware.
