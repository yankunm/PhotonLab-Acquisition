# Release candidate validation

The final sanitized Python source set has SHA-256 `d26d5675e4c7c9ee533a8e74b6977210d93c5ff27384fb07c876b098ac24d3bf` (sorted `path:SHA256` lines for every Acquisition Python source file, joined with LF, then hashed). Tests and benchmark/soak execute these exact source bytes. Subsequent changes are documentation/evidence only.

- Existing supported Python environment: 144 tests passed in 47.941 s.
- Independent clean Python environment: 144 tests passed in 54.918 s.
- Both environments: dependency check and temporary-configuration GUI startup passed without workers or instrument connections.
- Final standalone Windows build: successful, `--self-test` passed, repeated successfully with PATH limited to Windows directories. Manufacturer driver DLLs remain external; no public executable is supplied.
- Python compilation and PowerShell parser checks passed.
- Independent numerical references and 1/5/10/20/50/100 x120000-point benchmarks passed.
- Final five-minute monitoring: 40100 simulated read/diagnostic calls, no monitor writes/scans/files; twenty combined scans finalized in 11.61 s; threads returned 1 to 1. See SOAK.md/JSON.
- Final installer refinement: isolated offline repair of an invalid existing release-local venv passed; shared environments remained unchanged. This batch-only refinement followed the full suites; application Python source stayed identical.
- Four final screen/DPI captures use synthetic data only; confirmation, completion, settings, monitoring, acquisition and convergence views were inspected during refinement.
- Public tree was allowlisted and scanned for personal paths, private repository references, addresses, credentials, research files and vendor binaries.

The test logs retain a third-party PyQtGraph export deprecation warning with its local installation prefix sanitized; no test failure or traceback occurred. Complete tests are in TEST_RESULTS.txt and CLEAN_ENV_TEST_RESULTS.txt. PUBLIC_FILE_MANIFEST.json records every distributed file except itself; the ZIP checksum covers the manifest too.

Software results do not establish real hardware response, clean target-machine USB installation, calibrated optical accuracy, multi-hour endurance or an external human review. These remaining checks are explicitly documented.
