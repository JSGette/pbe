# PBE versus Bazel — matched finite filegroup delivery

Registered before comparison implementation/timing, at the owner's explicit
request. Official Bazel 9.3.3 is pinned by the existing conformance lock; PBE is
the normal host-tuned O3 projected-record binary validated in the projection
campaign. No allocator-probe executable in performance measurements.

Workload: the deterministic 1,000-source graph, 256,000 source bytes, ordered
DefaultInfo fields and 2,000 private output files. This is native filegroup
analysis/restoration/delivery, not C++/Java compilation. Both pipelines produce
the same logical provider manifest and byte-identical application files, with
per-file flush/sync and normalized Unix permissions. Existing Bazel export
aspect writes the provider JSON; a small Rust helper then copies/hashes/syncs
source files with the same materialization policy as PBE. Charge the aspect,
export and helper to Bazel, and all durable store creation/hydration/output to
PBE as applicable. Report these different implementations explicitly.

Two scenarios, each with 10 alternating engine pairs per OS:
1. Cold request: PBE fresh SQLite store, fresh producer, fresh projected consumer;
   Bazel batch build with a fresh output_base, then Rust materialization. The
   Bazel installed-tool cache is pre-initialized/shared, just as PBE binaries are
   already installed. No claim of cold OS page cache or cold tool installation.
2. Warm unchanged request: PBE fresh consumer of an existing sealed store;
   Bazel request to a prewarmed dedicated resident server, then materialization.
   Source inputs are immutable for the experiment. PBE's original source path
   is quarantined after producer shutdown; Bazel retains its source workspace.
   Exact snapshot restoration and filesystem revalidation are distinct work.

End-to-end wall covers subprocess startup/exit, provider export and all output
delivery. Also retain per-stage wall. Input fixture creation, installation,
prewarming, output verification and final server shutdown are outside timed
requests and logged explicitly. No compilation or other benchmark overlaps;
Windows then WSL serially on the shared physical machine. Medians, paired
ratios and nearest-rank p95 are descriptive (10 samples: p95 equals max).

Memory metric common to both: sum of RSS/Windows working set for owned live
processes, sampled every 10ms, with maximum sample per request. Include Bazel
client, dedicated JVM/server and transient descendants, plus materializer.
For PBE include its producer/consumer as they run. Record resident server memory
before and after each warm request and final shutdown. Persistent disk caches and
OS page cache are outside this metric; summed RSS can count shared pages more
than once and sampling can miss brief peaks. Do not call it exact physical RAM
or JVM heap. Avoid unreliable aggregate CPU claims for detached grandchildren.

Before timing: prove provider/content parity, exercise the materializer error
path, validate process discovery against the dedicated server PID, and verify
the sample trace includes a live JVM/server. Use isolated output roots and only
shut down the server started by this experiment. Keep raw stdout/stderr,
process traces, exact commands, source/binary/protocol hashes and all failures.

Publish findings as finite scenario comparisons, with materialization/export,
startup, persistence and memory-scope caveats beside the numbers. No universal
Bazel speedup, whole-engine compatibility, full-M0 or cross-machine conclusion.
