# Declared filegroup closure ledger

This ledger defines the finite interface actually implemented and tested. It is
not a full Bazel configured-target closure claim. Native source and oracle links
are in [the report](REPORT.md). The authoritative workload census is also stored
per host in [summary.json](results/summary.json).

Every immutable record uses a domain-tagged SHA256 over kind, byte length/data
and ordered reference IDs. JSON serialization is deterministic for this pinned
implementation (struct field order / ordered maps), not a portable standardized
canonical JSON protocol. A record's refs are also encoded in its record and
indexed in edges for lifetime traversal. Schema/runtime version participates in
the typed payload; native rule source hash prevents incompatible restoration.

| Kind | Retained payload / references | 1k fixture count | Windows data bytes | Encoded refs bytes |
|---|---|---:|---:|---:|
| module | Original BUILD bytes; no refs | 1 | 22452 | 2 |
| configuration | Oracle version, OS, source policy, runfiles flags | 1 | 202 | 2 |
| definition | Rule attrs, module ID, prelude, runtime hash; module ref | 11 | 26906 | 748 |
| blob | Original content bytes | 1000 | 256000 | 2000 |
| artifact | Logical path, source owner, content digest, Unix executable bit; blob ref | 1000 | 249000 | 68000 |
| depset | Default order, Artifact element type, ordered flattened unique IDs | 33 | 269815 | 268033 |
| provider | Declared DefaultInfo identity, 3 depset IDs, optional executable ref | 11 | 3509 | 2222 |
| dependencies | Ordered IDs of source or configured dependencies | 11 | 67681 | 67681 |
| configured-filegroup | label, provider, definition, dependencies, config refs | 11 | 3744 | 2959 |
| context | sealed-source/v1, module/config, admitted source map and refs | 1 | 88200 | 67135 |
| target | filegroup-root/v1, label, node, context; 2 refs | 1 | 201 | 135 |

WSL has the same object counts; configuration data is 200 bytes instead of 202
because its OS name differs. Logical reference strings and flattened depsets are
intentionally counted even when duplicated between data and refs. These are
encoded byte lengths, excluding table/index/allocator overhead. SQLite database
sizes and native process high-water memory are separate measurements.

**Decoded sizes are not measured per family.** There is no total decoded-byte
budget or ByteBudget integration in this slice. High-water process RSS cannot be
substituted for this missing ledger dimension. Load/materialize currently keeps
the admitted artifacts/blobs in Rust collections; large-closure eviction and
bounded admission remain M0 work.

Bindings and leases are mutable root sets, not content-addressed records. Binding
publication commits together with all records/edges. A lease is acquired before
the returned root may be used. Unbind drops a binding, revoke prevents exact
admission but still retains the binding's records until unbind. Live leases keep
the complete reachable graph. Writer serialization + OS lock ownership controls
dead-owner recovery; all incoming FK indexes participate in GC.

Exact restore checks the root checksum/type and binding identity only. Late
restore loads/checks node, context, definition/module, configuration, provider,
three depsets and used artifacts/blobs. Dependencies retain their own complete
subgraphs, but the consumer does not eagerly hydrate every dependency node: the
public provider already contains its ordered results. No source filesystem read
or Starlark re-evaluation is used to fill missing state. Missing/corrupt required
records fail, rather than silently rebuilding from source.

Admitted definitions are serialized source plus captured rule values and pinned
native semantics. Arbitrary Starlark functions, frozen module globals, native
callbacks or closures are not serialized/restored. This distinction is essential
when comparing the slice with SkyWalker's broader codecs.

Unsupported: custom rule/provider types, action graphs, generated artifacts,
full Runfiles objects and manifests, coverage providers, internal output groups,
non-default depset order, loaded modules, external labels, symlinks, unsafe paths,
mutable/hostile input snapshots and network filesystems. Unix execute permission
is retained as a bit; Windows mode is false. Mode/path portability beyond the
tested fixtures has not been qualified.

Proof: [Windows correctness](results/windows-check-v3/correctness.json),
[Linux correctness](results/wsl-check-v1/correctness.json),
[Windows oracle](results/windows-check-v3/oracle.json),
[Linux oracle](results/wsl-check-v1/oracle.json). These show identical visible
provider order/contents for eight targets, source-free fresh consumption, immutable
edit isolation, four publication-death points, live/dead owner separation,
orphan cleanup and fail-closed corrupted lifetime state. They are finite evidence,
not an exhaustive semantic/lifecycle proof.
