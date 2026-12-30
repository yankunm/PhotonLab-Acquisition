# v0.4 performance benchmark

One run on this computer, not a hardware/latency guarantee. Traced memory excludes pre-generated inputs; RSS includes interpreter, Qt and retained allocator pages. Rendering shows up to 100 native extrema envelopes; statistics use full common measured grid.

| Sweeps Ã— 120k | Analysis + history (s) | Traced peak MiB | GUI render + paint (s) | Max GUI gap during analysis (s) | RSS MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.017 | 11.0 | 0.063 | 0.010 | 219.9 |
| 5 | 0.061 | 21.8 | 0.129 | 0.018 | 238.3 |
| 10 | 0.079 | 30.9 | 0.143 | 0.012 | 262.2 |
| 20 | 0.202 | 49.2 | 0.236 | 0.014 | 292.0 |
| 50 | 0.341 | 104.2 | 0.766 | 0.015 | 374.1 |
| 100 | 0.959 | 195.8 | 1.316 | 0.025 | 538.6 |

All native 120,000-point grids and one-sample resonance peaks were retained. No smoothing or statistical downsampling was applied. Display-only envelopes preserve extrema at their actual wavelengths, including partial tail bins; zoom recomputes from native data.

Measured foreground rendering can briefly block input; numerical analysis runs in a background thread. See JSON for render heartbeat gaps and baseline timings. These are measured limits, not a claim of zero latency.

## Earlier sequential workflow baseline

100 sweeps: 26.222 seconds versus 0.959 seconds in the final batch workflow. Different loading APIs and run conditions; this is not an identical microbenchmark.
