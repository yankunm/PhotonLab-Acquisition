# Simulated endurance test

Monitoring: 60 seconds at a requested 20 ms software interval, with both simulated instruments.
Recorded 8284 simulated read/diagnostic calls. No scan, setting write, zeroing or experimental directory/file was created by Monitor Only.
Twenty combined simulated scans finalized successfully in 11.27 s.
Python threads: 1 before → 1 after all workers closed.

| Elapsed s | RSS MiB | Process handles | Scope curves | Pending live events |
|---:|---:|---:|---:|---:|
| 0.0 | 119.4 | 631 | 0 | 3 |
| 5.0 | 119.4 | 647 | 1 | 0 |
| 10.0 | 119.4 | 647 | 1 | 3 |
| 15.0 | 119.9 | 647 | 1 | 3 |
| 20.0 | 119.8 | 647 | 1 | 0 |
| 25.0 | 120.3 | 647 | 1 | 0 |
| 30.0 | 120.9 | 649 | 1 | 3 |
| 35.0 | 121.3 | 649 | 1 | 0 |
| 40.0 | 121.0 | 649 | 1 | 0 |
| 45.0 | 121.2 | 649 | 1 | 3 |
| 50.0 | 121.2 | 649 | 1 | 0 |
| 55.0 | 121.5 | 649 | 1 | 0 |

Finite synthetic soak, not a proof against all long-term leaks or real-device faults. RSS includes Qt caches and simulation command logging. All data used temporary directories.
