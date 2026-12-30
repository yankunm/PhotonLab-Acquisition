# Scientific software validation — v0.5-dev

This report validates software calculations on synthetic input. It does not validate optical accuracy, physical synchronization, detector calibration, laser operation or hardware behavior.

## Independent reference calculation

`tests/test_v04_science.py` computes a Student-t quantile by integrating the Student density with composite Simpson quadrature and bisecting its CDF. It does not call SciPy's t implementation for the reference. Reference means and sample standard deviations use Python `statistics`, independently of the analysis implementation.

For samples `[2, 3, 5, 7, 11]`, N=5:

| Quantity | Independent expected value |
|---|---:|
| Mean | 5.6 |
| Sample SD | √12.8 = 3.5777087639996634 |
| SEM | 1.6 |
| Two-sided 95% t critical, df=4 | 2.7764451051977987 |
| Pointwise CI half-width | 4.442312168316478 |

The software agrees within the test's numerical tolerances (CI/quantile to nine decimal places). Independent synthetic cases cover large/small finite signals around 1e280/1e-280, near-zero means with absolute tolerance, outliers, descending inputs, disjoint/sparse grids, changed grids, sample counts, failed transactional additions and decreasing coverage after a new outlier.

## Alignment and missing data policy

- Actual measured wavelength points form the analysis grid: choose the coarsest median-spacing native sweep and restrict its points to the common measured range and optional ROI. Identical native grids stay unchanged, including endpoints and narrow single-sample features.
- Interpolate linearly only inside each measured range; never extrapolate. Do not interpret interpolation samples as additional independent observations.
- Strictly descending sweeps are reversed. Exact duplicates are reduced to signal means only after ordered forward QC; nonfinite data and unqualified reversals remain excluded. See V05_SCIENTIFIC_REVIEW.md for the v0.5 correction and evidence boundary. A large native gap exceeding four median intervals is rejected by the analysis API. The acquisition validator checks a maximum gap of four configured recorder steps. With an independently recorded ordered set-wavelength channel, coverage requires >=99.99% of commanded span and endpoint agreement within five steps; actual-only legacy traces retain two-step endpoint agreement. See the v0.5 scientific review. These conservative thresholds require physical firmware-specific validation.
- Because invalid sweeps are excluded as a whole, `valid_count` is explicitly N at every evaluated wavelength. No pairwise deletion, hidden imputation, extrapolation or smoothing is performed. The coarsest measured grid limits resolvable statistical detail; missing physical resolution cannot be reconstructed.
- Running normalized Welford statistics avoid squaring unscaled extreme values. Sample variance uses N−1, SEM uses √N, and CI uses pointwise Student-t with N−1 degrees of freedom. Cached alignment/running moments are rebuilt when the common grid changes. Prefix coverage is recomputed on the current common grid.

## Convergence interpretation

Default: at least five compatible sweeps, with 95% of evaluated wavelengths satisfying CI half-width ≤ max(0.005×|mean|, configured absolute tolerance). Relative CI is undefined at zero mean. Coverage can decrease. Additional-sweep estimates keep mean/variance stationary, assume independent sweeps and update the t critical value for candidate sample size; estimates beyond one million total sweeps are unavailable. These are planning estimates, not stopping guarantees.

Pointwise intervals represent repeatability, not simultaneous confidence bands, systematic uncertainty or total measurement uncertainty. Convergence does not establish physical accuracy or calibration validity.

## Plotting and realistic workloads

Statistics retain the full appropriate common grid. Display-only extrema envelopes preserve sampled minima/maxima at their actual native wavelengths, including the final partial bin. Zoom recomputes from native data; no mean smoothing is applied. Dense overview displays cannot resolve every subpixel structure; inspect native CSV data and zoom for fine resonances. At most the latest 100 individual sweeps are drawn; all compatible sweeps remain in the statistics. Large overlay sets render in chunks to keep input responsive. See `PERFORMANCE.md` for measured 1/5/10/20/50/100 ×120,000-point workloads and explicit memory/timing limits.

## Timing, calibration and provenance

Host Unix timestamps are seconds; durations/ETA use monotonic seconds. Per-read start/end, midpoint and bracket half-width are host observations, not proven instrument integration-time bounds. Clock discontinuities are flagged. Native retrieval is separately bracketed; scan-state observations and forward-/return-trending wavelength hints are retained without deleting/cropping original digital samples. Digital traces may include return; no hardware synchronization precision is claimed.

`analysis/uncertainty.py` supplies evidence-bearing uncertainty components and an explicit calibration record interface. No default voltage-to-power factor exists. The GUI/acquisition pipeline continues to save raw volts; the calibration interface is not an experimentally validated registry or full propagation engine.

Historical acceptance requires compatible explicit classification/settings/channel information, complete supported-schema records, reverified file hashes and native coverage. The parsing cache never substitutes for checking hashes again. Corrupt/ambiguous/incomplete/failed/aborted/duplicate data is excluded without modification. New simulation provenance is explicit and cannot be silently combined with real data. Older records lacking newly required provenance may need independent review; no automatic migration or relabeling is performed.
