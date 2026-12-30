# PhotonLab Acquisition v0.4-dev development report

The private development branch was recovered at d7d5c66e64b839ce608411bc8fc3b64d3035e134 together with subsequent uncommitted work. Original stable checkouts, previous public releases, machine configuration and raw research data were preserved. No physical instruments were operated and no deployment to another computer occurred.

Software implementation and the second review pass are described in CHANGELOG.md and REVIEW.md. The complete private requirements matrix records individual dispositions; the public package contains a sanitized capability summary in the API matrix and known limitations. Unsupported or physical requirements are explicitly deferred rather than described as validated.

Validation includes 144 automated cases, an independent clean Python environment, GUI startup, frozen Windows startup, 20 finalized combined simulated acquisitions, five minutes of accelerated monitoring, numerical reference comparisons, a 100-by-120000-sample workload, and synthetic screenshots at four screen/DPI configurations. Exact final test logs accompany this candidate. The performance and soak reports distinguish software stress from actual acquisition timing.

Measured 100-sweep analysis/history processing was 0.959 seconds versus 26.222 seconds for the earlier sequential workflow (about 27.3 times faster on this host; workflow comparison, not a universal microbenchmark). Rendering took 1.316 seconds with bounded overlays and chunked GUI updates. Scientific and physical limitations remain in separate reports and the supervised hardware checklist.
