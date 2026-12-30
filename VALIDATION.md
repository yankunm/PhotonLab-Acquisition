# v0.5 release-candidate validation

Python source-set SHA256: `31f769ed4e029fe53c9b36c7eebfc55eac6e56a0678dce372b8b5cd9e1322696`. It hashes sorted `path:SHA256` lines joined by LF, for every distributed Acquisition Python file. Final source files match the private candidate byte-for-byte.

- 182 tests passed in each of two environments; see full logs.
- GUI startup, final frozen Windows startup and minimal-PATH startup passed.
- Final benchmark and 60-second monitor plus 20 combined simulated acquisitions passed.
- Independent numerical references, ordered-duplicate/return/truncation/command-axis tests and read-only private real-data cross-check passed.
- Source compilation and PowerShell parsing passed.
- GUI captures cover four screen/DPI settings and new overlays; graph-size, singleton, read-only-open, transactional cancellation and 12 repeated stable-poll tests passed.

The file manifest and archive checksum bind the local distribution. Archive CRC and every manifest entry are checked locally. This is the build-time validation record. Final public-release and anonymous-download checks are recorded separately after publication.

Hardware follow-up and original-record provenance limits are documented. The code review was a separate pass by the same agent, not an external human audit. The third-party export deprecation warning is retained with its local installation prefix sanitized.
