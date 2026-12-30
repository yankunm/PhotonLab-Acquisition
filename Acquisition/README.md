# PhotonLab Acquisition v0.3-dev

Development preview. Automated tests use simulated instruments only. Physical laboratory validation is required before experimental use. No instrument connects or scans automatically at startup.

## Installation

1. Download the release ZIP anonymously from the public PhotonLab-Acquisition GitHub releases page and extract it into a new folder. Keep your previous version.
2. Install 64-bit Python 3.9 and the manufacturer-provided 64-bit Thorlabs Optical Power Monitor / VISA driver if needed. Driver binaries are not redistributed.
3. Run `Acquisition/setup.bat`. It installs pinned dependencies into a local `.venv`. An existing supported PhotonLab environment remains supported by the launcher; unrelated environments are not modified.
4. Run `Acquisition/launch.bat`. First launch opens local configuration. Select a storage root, enter the TOPTICA address, and select a vendor driver folder if automatic discovery cannot find `TLPM_64.dll`. Leave the meter resource blank for discovery when exactly one meter is available; enter a VISA resource for manual selection.
5. Existing settings in `%USERPROFILE%\.photonlab\acquisition.json` are merged and preserved. Changing storage root or addresses requires stopping and disconnecting first.

Optional desktop shortcut: run `create-shortcut.ps1` from PowerShell. It creates a versioned current-user shortcut and refuses to overwrite one. No administrator installation is required by these scripts.

Offline demonstration: `launch.bat --simulate`. It uses simulated instruments and a temporary configuration/data directory; demo data is discarded on normal exit. It does not use your laboratory configuration. Connect buttons in this mode connect only to simulations.

## Measurements

Choose Experiment, optional Subcategory, Measurement name and an acquisition mode. The resolved path includes the current local date and remains visible. Experiment and Subcategory preferences persist. Folder completion suggests existing destination names without modifying them. Start remains disabled until the required instruments are connected and the destination is valid.

Start reads actual settings, shows a confirmation with Cancel as the default, and rechecks settings before acquisition. The Start action acknowledges physical laboratory supervision for TOPTICA recording modes. No presence checkbox is required. A change in date, destination or settings invalidates the relevant confirmation.

Graceful Stop finishes the current measurement, then stops the series; during pre-scan settling it stops before starting a scan. Abort requests immediate cancellation and a controller stop if a scan was attempted. Communication can take time to return; the GUI does not imply a hardware interlock. Status and instrument connection indicators remain visible. Counts increase only after files and metadata finalize. ETA starts from instrument timing and then uses observed full cycle times, including settling, scan/return, retrieval, processing and saving. It is an estimate and can reach zero while slow finalization is still in progress.

## Monitor Only

Connect either instrument or both and choose Monitor Only. Destination fields are not required. This mode makes read calls through the same serialized workers; it never starts scans, writes instrument parameters, creates a measurement folder or saves experimental files. It displays optical power, detector current, actual/set wavelength and available Signal Display channels. Channels with different units are listed but are not overlaid on a shared numerical axis. Saturation is explicitly unsupported in this preview. The monitoring interval is adjustable before starting; change it by stopping and restarting monitoring.

## Historical sweeps and convergence

The Convergence tab adds sweep overlays, mean, optional sample SD and pointwise Student-t 95% confidence intervals. Default convergence requires at least five compatible sweeps and 95% of evaluated wavelengths with CI half-width no greater than the larger of 0.5% of absolute mean and the configured absolute voltage tolerance. Configure an ROI within the common measured range if desired. Relative CI is undefined at exactly zero mean; use absolute tolerance there. Coverage may decrease.

The common grid is uniform over the intersection of measured wavelength ranges and no finer than the largest native wavelength gap (or a user-specified coarser grid in the analysis API). Strictly monotonic descending traces are reversed; mixed-direction, repeated, nonfinite or incomplete native wavelengths are rejected. Interpolation never extrapolates. Grid samples are wavelength evaluation points, not additional independent observations. Sample SD uses N−1; SEM is SD/√N; intervals use Student-t with N−1 degrees of freedom.

Historical discovery reads only the selected measurement folder. It requires finalized v0.3 metadata, explicit operator-confirmed classification, matching acquisition/channel settings, available meter/sensor identity for combined acquisition, native completeness evidence, and matching SHA-256 hashes for every manifested CSV. Duplicate native content is excluded. Legacy v0.1/v0.2 files, ambiguous classifications, missing metadata, failed/aborted/incomplete runs and incompatible settings are excluded with reasons. There is no automatic migration or classification correction. Misfiled polarization data must be reviewed scientifically outside this automatic importer; copying or renaming a folder does not establish provenance. Raw files are never renamed, edited or deleted by discovery.

Changing detector configuration, optics, polarization, calibration or sample can invalidate scientific compatibility even if measured settings match. Use a new explicit dataset classification and destination when the experimental context changes; the software cannot observe those physical changes. Native analog data remains volts. No experimentally validated voltage-to-power conversion is claimed. Intervals represent repeatability under independent, stationary sweeps; they exclude calibration, drift, wavelength uncertainty and other systematic effects. Additional-sweep estimates assume stationary mean/variance and independence, and are unavailable when the model cannot reach the target within one million total sweeps. Prefix coverage is recalculated on the current common grid.

## Updates and rollback

Run `update.bat` to download the most recently published release (including previews), or `update.bat -Version v0.3-dev` for a named version. Downloads go to `Documents\PhotonLab-Releases\<version>` without replacing an existing version. The updater does not launch instruments or overwrite machine configuration. Close the current app before switching versions. Roll back by launching your retained previous release. New complete v0.3 measurements remain CSV/JSON; older applications need not understand the new metadata.

## Troubleshooting

- **Start unavailable:** check destination fields, selected mode, required instrument connections and pending communication. Monitor Only still requires at least one connection.
- **Power meter discovery fails:** check USB, close vendor software that owns the device, verify the 64-bit driver, or enter its VISA resource manually. Multiple meters require explicit selection. TLPMX is a different API and is not silently substituted for TLPM.
- **TOPTICA connection fails:** verify the configured address and network from a supervised laboratory session. The app does not change network configuration.
- **Historical count zero:** review exclusions on the Convergence tab. Legacy data is intentionally excluded; do not fabricate provenance. Missing optional settings/identity can disable historical reuse without disabling a new acquisition.
- **Native scan rejected:** retain the failed CSV and metadata. Check actual recorder wavelength channel, forward coverage, scan units, step size and settings; unchanged recorder contents are conservatively rejected as freshness-unproven.
- **No GUI / missing modules:** run setup using Python 3.9. The launcher tries release `.venv`, the existing supported user PhotonLab environment, then the conventional named Miniconda environment. Errors remain visible in the console.

## Unfinished capabilities

Instrument panels display actual settings. Editable TOPTICA settings and a polished meter settings editor are not supplied in this preview. Existing meter setting API validation/readback was repaired and tested with mocks; it is not invoked at startup. Saturation flags and firmware-dependent channel selection need further manufacturer verification. A standalone Windows executable was not built. Installer/updater/shortcut scripts were reviewed and PowerShell-parsed; no fresh-machine installation, USB discovery or physical hardware operation has been claimed as tested. See `HARDWARE_VALIDATION.md` before laboratory use.

Run automated tests from `Acquisition`: `python -m unittest discover -s tests -v`. Tests use temporary directories and simulated instruments, not connected hardware.
