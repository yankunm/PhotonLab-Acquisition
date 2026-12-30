# v0.5 development and validation report

This local source candidate implements all seven feedback priorities. See REQUIREMENTS_V05.md, V05_SCIENTIFIC_REVIEW.md, V05_TIMING.md and REVIEW.md for implementation, assumptions and remaining physical checks.

The final sanitized source passed 182 automated tests in the supported environment (95.807s) and 182 in an independently populated clean environment (95.361s). Both GUI startup checks passed. The final Windows frozen build also passed temporary-configuration startup, including a minimal Windows-only PATH; no public binary redistribution is supplied. No instruments were connected or operated by the engineering process.

A final 60-second monitor stress test recorded 8284 simulated read/diagnostic calls without scan/setting writes/experimental files. Twenty combined simulated scans finalized in 11.266s; Python threads returned 1 to 1. This finite simulation is not a hardware or multi-hour endurance certificate.

For 100 by 120000 native points, analysis/history took 0.687s and rendering 1.848s on this host. The full native grids and single-sample peaks were retained. Timings are workload/host measurements, not universal speed promises. Four screen/DPI configurations include 1024x768,1366x768,1920x1080 and 1280x800 at 150%. Floating overlays preserve main graph sizes and transaction cancellation.

The previously failed real measurement was evaluated read-only after local synchronization. Native/digital counts, manifest hashes, ordered command/actual channels, grouped means and corrected compatibility were checked. An independent Python grouping/fsum calculation cross-checked the derived means. Detailed private results and derived plots remain only in the designated Research Workspace. No laboratory arrays, identities, hashes, private paths or research results enter public fixtures. The original failed record is not relabeled: missing final settings/freshness evidence is not fabricated.

Source installation and offline side-by-side updater/shortcut/rollback regressions passed. This report records build-time validation. Publication and public-download verification are recorded separately in the release notes and final release verification report. Previous releases and original checkouts were not modified.
