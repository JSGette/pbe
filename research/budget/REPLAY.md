# Replay shared-budget qualification

Use the psutil-equipped Python environment from the repository root. ROOT is
`E:/pbe-m0-20261205/g2suite` on Windows or
`/var/tmp/pbe-m0-20261205/g2suite` on the E:-backed WSL ext4 volume. Generated
stores and binaries stay on that SSD. Output directories are create-only.

1. Restore immutable `build-c3/source` from the composition evidence. Do not
   regenerate it from subsequently edited native sources.
2. `python research/budget/prepare.py --root ROOT --version b4`
3. `python research/g2suite/build.py --root ROOT --version b4 --source ROOT/budget-source-b4`
4. `python research/budget/proof.py --root ROOT --version b4 --name budget-HOST-proof-b4 --host HOST`
5. `python research/composition/proof.py --root ROOT --version b4 --name budget-HOST-composition-b4 --host HOST`
6. `python research/budget/cancel_latency.py --root ROOT --host HOST` verifies
   1000 whole-request cancellation upper bounds per host without changing b4.
7. After both hosts pass all qualification, run hosts **serially**:
   `python research/budget/bench.py --root ROOT --version b4 --name budget-HOST-bench-b4 --host HOST`
8. `python research/budget/collect.py --root ROOT --host HOST` for each host.
9. `python research/budget/audit.py` replays the archived receipts and creates
   `summary.json`. The global `research/harness/verify_evidence.py` checks the
   action journal and main report links separately.

For WSL builds set RUSTUP_HOME/CARGO_HOME to the established directories under
`/var/tmp/pbe-m0-20261205` and prepend its `cargo/bin` to PATH. Build receipts
preserve Rust O3, fat LTO, one codegen unit, native CPU and native C optimization
flags. Native Mac/ARM runs remain owner-deferred.

The standalone archive audit needs neither installed Rust nor the large stores.
Per-seed JSONL is streamed directly from ZIP. Native commands retain argv,
exit codes, stdout/stderr, independent OS peak and process timing. Model seeds,
producer counts, typed identities, memory charges and cancellation cleanup are
recomputed by Python. Archives include preliminary b1/b2/b3 sources and available
receipts; only final b4 measurements support the final local decision.

Qualification campaigns can overlap; cancellation results therefore describe
the observed loaded host. Performance campaigns cannot overlap either host's
qualification or another performance run. All warmups and five measured blocks
are retained. The observe-only mode is a diagnostic control, not a deployable
choice and not a comparison against Bazel.
