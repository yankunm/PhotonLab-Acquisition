# v0.5 performance benchmark

One run on this computer, not a hardware/latency guarantee. Traced memory excludes pre-generated inputs; RSS includes interpreter, Qt and retained allocator pages. Rendering shows up to 100 native extrema envelopes; statistics use full common measured grid.

| Sweeps × 120k | Analysis + history (s) | Traced peak MiB | GUI render + paint (s) | Max GUI gap during analysis (s) | RSS MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.014 | 11.0 | 0.095 | 0.013 | 212.4 |
| 5 | 0.061 | 21.8 | 0.167 | 0.018 | 238.5 |
| 10 | 0.163 | 30.9 | 0.153 | 0.014 | 262.1 |
| 20 | 0.331 | 49.2 | 0.326 | 0.021 | 293.1 |
| 50 | 0.624 | 104.2 | 1.067 | 0.016 | 374.2 |
| 100 | 0.687 | 195.8 | 1.848 | 0.013 | 540.6 |

All native 120,000-point grids and one-sample resonance peaks were retained. No smoothing or statistical downsampling was applied. Display-only envelopes preserve extrema at their actual wavelengths, including partial tail bins; zoom recomputes from native data.

Measured foreground rendering can briefly block input; numerical analysis runs in a background thread. See JSON for render heartbeat gaps and baseline timings. These are measured limits, not a claim of zero latency.
