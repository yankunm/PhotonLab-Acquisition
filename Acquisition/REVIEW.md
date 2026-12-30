# Independent review pass â€” v0.4-dev

A separate review pass inspected worker lifecycle, exception causes, adapter optional reads, settings validation/write ordering, Stop/shutdown, storage provenance/finalization, numerical assumptions, GUI geometry and installer extraction. This was a second pass by the same engineering agent, not an external human review.

Defects found and fixed: actual SDK timeouts could escape without quarantine; optional reads could hide a timeout and send another query; VISA timeout handling could query an already uncertain driver; partial settings failure could perform follow-up reads; malformed history could bypass mode/provenance checks; Stop during recorder preflight could still start a scan; narrow GUI rows and height-for-width layout hid controls; stale status text and completion warning presentation were misleading. Regression cases cover these paths.

The VISA timeout constant -1073807339 follows [NI documentation](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z0000019L3mSAE&l=en-US). TOPTICA operations were checked against installed generated SDK definitions; details and unresolved enum limitations are in INSTRUMENT_API_MATRIX.md.

Scientific reference tests use Python statistics plus an independently integrated/bisected Student-t CDF, rather than the production SciPy t implementation. Tests cover native-grid preservation, descending input, malformed/gapped traces, unequal coverage, near-zero criteria, stable moments and transactional updates. No scientific calibration is inferred from a passing numerical test.

Release validation is against the sanitized source snapshot. TEST_RESULTS.txt and CLEAN_ENV_TEST_RESULTS.txt record full regressions; PUBLIC_FILE_MANIFEST.json binds distributed bytes, and SHA256SUMS.txt binds the downloaded archive. Hardware checklist items remain explicitly pending.

Final installer review also corrected release-local environment repair priority; an isolated offline setup test passed without changing machine environments.
