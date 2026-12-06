# Namespace prefix validation: complete experiment report

Parent 6144d1e; RFC v0.32. Frozen protocol, O3/fat LTO/native CPU, Windows x86_64 on E: and WSL x86_64 on E:-backed ext4. Native Mac/ARM remains owner-deferred. This report covers namespace microbenchmarks, not complete build or Bazel performance.

## Decision and scope

Decision: **adopt-local-prefix-validation**. Correctness passed; the predeclared median/negative-control gate is evaluated below. This is a local optimization of the n9/n10 research format, not a promotion over the retained n6a common-format baseline. G1/G2/M0 remain open.

[Protocol](PROTOCOL.md), [replay](REPLAY.md), [machine summary](summary.json), [independent audit](audit-result.json), [action journal](../activity/actions.jsonl).

## Mechanism and correctness argument

Prior n10p evidence placed path validation at 12.658/13.547 ms of 18.202/17.081 ms deep lookup on Windows/WSL. Source inspection showed that leaf encoding recomputed every component validation even though it already found the byte common prefix for front coding. This evidence preceded implementation and the frozen timing corpus.

n11a changes only namespace.rs. A private per-leaf vector stores offsets immediately after slash separators of the previous accepted path. Only offsets within the recomputed exact byte common prefix are retained. The suffix starts at the last retained boundary: the changed or partial component is always validated in full. Global nonempty/4096-byte/1024-component limits remain; metadata validation is factored once and ordering, aliases, record refs and canonical re-encoding checks remain. No stored front-code prefix is trusted as proof. Any error aborts the leaf; no state crosses leaves, snapshots or operations.

Proof invariant: every retained component is byte-identical to a previously validated complete component; its boundary contributes exactly one to total depth. All remaining components pass the unchanged allocation-free name validator. Initial state is empty, and a successful call rebuilds all suffix boundaries. The native differential probe checks exact Result/error-text equality; it is finite evidence, not exhaustive enumeration of all legal paths.

n10p/n11p retain existing nested timers; n11p additionally times the new path-validation entry at the same phase ID. n10a/n11a without those timers determine performance. All sources, controls, compile flags and per-call receipts are archived.

## Deep unique ladder: authoritative 30-sample pairs

Each row is 30 measurements per variant, alternating order, depth 1024 / 2046 entries. p95 uses nearest rank. All observations and outliers are retained.

| Host | Operation | n10a median / p95 ms | n11a median / p95 ms | Median speedup | n10a / n11a max RSS MiB |
|---|---|---:|---:|---:|---:|
| windows | edit | 38.474 / 129.531 | 15.275 / 45.982 | 2.52x | 13.977 / 13.984 |
| windows | lookup | 16.867 / 26.405 | 5.539 / 8.560 | 3.04x | 10.930 / 10.996 |
| wsl | edit | 41.702 / 42.467 | 14.241 / 15.064 | 2.93x | 18.750 / 19.000 |
| wsl | lookup | 17.279 / 17.956 | 3.551 / 3.758 | 4.87x | 16.500 / 16.500 |

| Host | Deep edit p95 ms | <=25 ms | Deep medians improve | All matrix ratios <=1.10 |
|---|---:|---|---|---|
| windows | 45.982 | False | True | True |
| wsl | 15.064 | True | True | True |

Passing the deep-edit latency criterion here does not close G1 or M0. The threshold is unchanged; the broader corpus, common-format decision and semantic/capability obligations remain separate.

## Memory and allocations

| Host | Operation | n10a / n11a median Rust peak MiB | n10a / n11a median cumulative allocated MiB |
|---|---|---|
| windows | edit | 4.4409 / 4.4487 | 16.5726 / 16.6038 |
| windows | lookup | 2.3701 / 2.3779 | 6.7196 / 6.7352 |
| wsl | edit | 4.4414 / 4.4492 | 16.5375 / 16.5687 |
| wsl | lookup | 2.3706 / 2.3784 | 6.6865 / 6.7021 |

The new boundary vector allocates; this is not an allocation-free path validator. Its maximum length is 1023 offsets (at most 1024 capacity here). Decoded strings and records still dominate live memory. Rust live peak, cumulative allocated bytes, OS RSS and pending-record bounds are distinct; no owner-complete ByteBudget claim is made.

## Negative controls and matrix comparisons

Five rotating blocks per variant; these medians are regression controls, not precise tail estimates. Ratio is n11a/n10a.

| Host | Shape / entries | Operation / k | n10a ms | n11a ms | Ratio |
|---|---|---|---:|---:|---:|
| windows | flat-unique / 10000 | edit / 1 | 6.119 | 6.109 | 0.998 |
| windows | ladder-shared / 1024 | edit / 1 | 33.864 | 10.762 | 0.318 |
| windows | ladder-unique / 1024 | edit / 1 | 37.612 | 14.977 | 0.398 |
| windows | scale / 1000000 | edit / 1 | 4.558 | 4.509 | 0.989 |
| windows | scale / 1000000 | edit / 100 | 52.324 | 51.620 | 0.987 |
| windows | scale / 1000000 | edit / 10000 | 475.365 | 462.820 | 0.974 |
| windows | flat-unique / 10000 | lookup / 0 | 2.053 | 2.085 | 1.016 |
| windows | ladder-shared / 1024 | lookup / 0 | 16.167 | 4.908 | 0.304 |
| windows | ladder-unique / 1024 | lookup / 0 | 16.854 | 5.455 | 0.324 |
| windows | scale / 1000000 | lookup / 0 | 1.629 | 1.695 | 1.041 |
| wsl | flat-unique / 10000 | edit / 1 | 7.331 | 7.118 | 0.971 |
| wsl | ladder-shared / 1024 | edit / 1 | 39.194 | 11.848 | 0.302 |
| wsl | ladder-unique / 1024 | edit / 1 | 41.614 | 14.001 | 0.336 |
| wsl | scale / 1000000 | edit / 1 | 6.214 | 6.569 | 1.057 |
| wsl | scale / 1000000 | edit / 100 | 48.798 | 46.644 | 0.956 |
| wsl | scale / 1000000 | edit / 10000 | 446.526 | 437.692 | 0.980 |
| wsl | flat-unique / 10000 | lookup / 0 | 1.239 | 1.258 | 1.015 |
| wsl | ladder-shared / 1024 | lookup / 0 | 16.830 | 3.213 | 0.191 |
| wsl | ladder-unique / 1024 | lookup / 0 | 16.932 | 3.604 | 0.213 |
| wsl | scale / 1000000 | lookup / 0 | 0.855 | 0.829 | 0.970 |

## Post-hoc latency investigation

Windows tail blocks 22–29 show a correlated late latency increase in both controls and candidates. The original 30-observation acceptance set is unchanged; no outliers are discarded or replaced. Existing phase traces locate substantial delay in durable publication/close, but do not establish the underlying device, scheduling or competing-process cause. Windows process CPU is quantized and can be zero for short operations.

The table shows the largest edit observation of each unprofiled variant, selected after measurement for diagnosis only. Nested phases overlap and must not be summed.

| Host | Variant / block | Native ms | Namespace work ms | Index commit ms | Pack sync ms | Store close ms |
|---|---|---:|---:|---:|---:|---:|
| windows | n10a / 22 | 364.312 | 57.480 | 2.044 | 126.332 | 1.617 |
| windows | n11a / 28 | 100.512 | 8.176 | 52.978 | 4.962 | 28.072 |
| wsl | n10a / 6 | 42.480 | 34.060 | 3.433 | 1.312 | 1.483 |
| wsl | n11a / 24 | 15.652 | 6.605 | 3.955 | 1.357 | 1.565 |

All 120 tail observations per host are exported in [Windows phases](windows-tail-diagnostics.json) and [WSL phases](wsl-tail-diagnostics.json), independently bound to raw receipts. This diagnostic does not waive the 25 ms gate.


## Nested phase diagnostics and timer overhead

Path validation includes standalone requested-key checks as well as canonical leaf validation. Leaf encoding also occurs outside decode during edits. Intervals overlap; do not sum them or treat phase ratios as exclusive partitions.

| Host | Operation | Variant | Native ms | Path ms | Canonical ms | Entry decode ms | Ref decode ms |
|---|---|---|---:|---:|---:|---:|---:|
| windows | edit | n10p | 40.755 | 25.434 | 15.422 | 0.874 | 0.201 |
| windows | edit | n11p | 15.480 | 0.198 | 2.841 | 0.884 | 0.198 |
| windows | lookup | n10p | 18.040 | 12.486 | 15.130 | 0.885 | 0.200 |
| windows | lookup | n11p | 5.633 | 0.090 | 2.838 | 0.877 | 0.197 |
| wsl | edit | n10p | 41.631 | 27.058 | 15.899 | 0.389 | 0.109 |
| wsl | edit | n11p | 14.363 | 0.195 | 2.393 | 0.430 | 0.109 |
| wsl | lookup | n10p | 17.274 | 13.574 | 15.959 | 0.414 | 0.109 |
| wsl | lookup | n11p | 3.798 | 0.093 | 2.446 | 0.412 | 0.112 |

| Host | Operation | n10p/n10a median ratio | n11p/n11a median ratio |
|---|---|---:|---:|
| windows | edit | 1.084 | 1.034 |
| windows | lookup | 1.070 | 1.033 |
| wsl | edit | 1.000 | 1.026 |
| wsl | lookup | 1.020 | 1.054 |

## Complete matrix

All 80 matrix aggregates are below. Raw metric arrays, CPU, process wall time, allocations, record/pack growth, structural counters and every phase are in the host summaries and archives.

| Host | Variant | Shape / count | Operation / k | Native median / p95 ms | Max RSS MiB |
|---|---|---|---|---:|---:|
| windows | n10a | flat-unique / 10000 | edit / 1 | 6.119 / 6.333 | 9.027 |
| windows | n10a | ladder-shared / 1024 | edit / 1 | 33.864 / 34.193 | 13.691 |
| windows | n10a | ladder-unique / 1024 | edit / 1 | 37.612 / 37.961 | 13.965 |
| windows | n10a | scale / 1000000 | edit / 1 | 4.558 / 4.709 | 8.418 |
| windows | n10a | scale / 1000000 | edit / 100 | 52.324 / 53.815 | 12.941 |
| windows | n10a | scale / 1000000 | edit / 10000 | 475.365 / 477.760 | 29.660 |
| windows | n10p | flat-unique / 10000 | edit / 1 | 6.257 / 6.901 | 9.102 |
| windows | n10p | ladder-shared / 1024 | edit / 1 | 36.450 / 36.602 | 13.750 |
| windows | n10p | ladder-unique / 1024 | edit / 1 | 40.755 / 41.555 | 13.953 |
| windows | n10p | scale / 1000000 | edit / 1 | 4.593 / 5.440 | 8.383 |
| windows | n10p | scale / 1000000 | edit / 100 | 62.252 / 62.740 | 12.820 |
| windows | n10p | scale / 1000000 | edit / 10000 | 582.230 / 588.787 | 29.676 |
| windows | n11a | flat-unique / 10000 | edit / 1 | 6.109 / 6.850 | 9.113 |
| windows | n11a | ladder-shared / 1024 | edit / 1 | 10.762 / 10.847 | 13.809 |
| windows | n11a | ladder-unique / 1024 | edit / 1 | 14.977 / 15.207 | 13.988 |
| windows | n11a | scale / 1000000 | edit / 1 | 4.509 / 4.626 | 8.414 |
| windows | n11a | scale / 1000000 | edit / 100 | 51.620 / 52.611 | 12.918 |
| windows | n11a | scale / 1000000 | edit / 10000 | 462.820 / 470.880 | 29.738 |
| windows | n11p | flat-unique / 10000 | edit / 1 | 6.108 / 6.309 | 9.102 |
| windows | n11p | ladder-shared / 1024 | edit / 1 | 11.348 / 11.404 | 13.820 |
| windows | n11p | ladder-unique / 1024 | edit / 1 | 15.480 / 15.662 | 13.984 |
| windows | n11p | scale / 1000000 | edit / 1 | 4.923 / 5.358 | 8.387 |
| windows | n11p | scale / 1000000 | edit / 100 | 61.620 / 62.309 | 12.871 |
| windows | n11p | scale / 1000000 | edit / 10000 | 575.360 / 578.714 | 29.605 |
| windows | n10a | flat-unique / 10000 | lookup / 0 | 2.053 / 2.217 | 8.129 |
| windows | n10a | ladder-shared / 1024 | lookup / 0 | 16.167 / 16.233 | 10.695 |
| windows | n10a | ladder-unique / 1024 | lookup / 0 | 16.854 / 17.347 | 10.922 |
| windows | n10a | scale / 1000000 | lookup / 0 | 1.629 / 1.660 | 7.914 |
| windows | n10p | flat-unique / 10000 | lookup / 0 | 2.088 / 2.158 | 8.090 |
| windows | n10p | ladder-shared / 1024 | lookup / 0 | 17.716 / 17.820 | 10.672 |
| windows | n10p | ladder-unique / 1024 | lookup / 0 | 18.040 / 18.180 | 10.895 |
| windows | n10p | scale / 1000000 | lookup / 0 | 1.670 / 1.770 | 7.914 |
| windows | n11a | flat-unique / 10000 | lookup / 0 | 2.085 / 2.100 | 8.133 |
| windows | n11a | ladder-shared / 1024 | lookup / 0 | 4.908 / 4.981 | 10.746 |
| windows | n11a | ladder-unique / 1024 | lookup / 0 | 5.455 / 5.471 | 10.984 |
| windows | n11a | scale / 1000000 | lookup / 0 | 1.695 / 1.819 | 7.922 |
| windows | n11p | flat-unique / 10000 | lookup / 0 | 2.139 / 2.216 | 8.121 |
| windows | n11p | ladder-shared / 1024 | lookup / 0 | 5.171 / 5.395 | 10.680 |
| windows | n11p | ladder-unique / 1024 | lookup / 0 | 5.633 / 5.930 | 10.965 |
| windows | n11p | scale / 1000000 | lookup / 0 | 1.661 / 1.729 | 7.906 |
| wsl | n10a | flat-unique / 10000 | edit / 1 | 7.331 / 8.303 | 15.000 |
| wsl | n10a | ladder-shared / 1024 | edit / 1 | 39.194 / 42.768 | 18.750 |
| wsl | n10a | ladder-unique / 1024 | edit / 1 | 41.614 / 43.421 | 18.500 |
| wsl | n10a | scale / 1000000 | edit / 1 | 6.214 / 6.520 | 14.250 |
| wsl | n10a | scale / 1000000 | edit / 100 | 48.798 / 49.167 | 18.250 |
| wsl | n10a | scale / 1000000 | edit / 10000 | 446.526 / 454.071 | 35.715 |
| wsl | n10p | flat-unique / 10000 | edit / 1 | 7.771 / 8.412 | 14.750 |
| wsl | n10p | ladder-shared / 1024 | edit / 1 | 39.072 / 41.815 | 18.750 |
| wsl | n10p | ladder-unique / 1024 | edit / 1 | 41.631 / 44.765 | 18.750 |
| wsl | n10p | scale / 1000000 | edit / 1 | 6.243 / 7.193 | 14.500 |
| wsl | n10p | scale / 1000000 | edit / 100 | 57.471 / 61.333 | 18.250 |
| wsl | n10p | scale / 1000000 | edit / 10000 | 535.539 / 587.389 | 35.715 |
| wsl | n11a | flat-unique / 10000 | edit / 1 | 7.118 / 7.753 | 15.000 |
| wsl | n11a | ladder-shared / 1024 | edit / 1 | 11.848 / 12.571 | 18.500 |
| wsl | n11a | ladder-unique / 1024 | edit / 1 | 14.001 / 14.384 | 19.000 |
| wsl | n11a | scale / 1000000 | edit / 1 | 6.569 / 6.618 | 14.250 |
| wsl | n11a | scale / 1000000 | edit / 100 | 46.644 / 49.664 | 18.250 |
| wsl | n11a | scale / 1000000 | edit / 10000 | 437.692 / 454.181 | 35.965 |
| wsl | n11p | flat-unique / 10000 | edit / 1 | 7.424 / 8.641 | 14.750 |
| wsl | n11p | ladder-shared / 1024 | edit / 1 | 11.763 / 13.439 | 18.750 |
| wsl | n11p | ladder-unique / 1024 | edit / 1 | 14.363 / 20.812 | 18.750 |
| wsl | n11p | scale / 1000000 | edit / 1 | 6.258 / 6.924 | 14.250 |
| wsl | n11p | scale / 1000000 | edit / 100 | 57.917 / 58.793 | 18.000 |
| wsl | n11p | scale / 1000000 | edit / 10000 | 524.214 / 533.126 | 35.715 |
| wsl | n10a | flat-unique / 10000 | lookup / 0 | 1.239 / 1.421 | 14.250 |
| wsl | n10a | ladder-shared / 1024 | lookup / 0 | 16.830 / 18.064 | 16.250 |
| wsl | n10a | ladder-unique / 1024 | lookup / 0 | 16.932 / 18.029 | 16.500 |
| wsl | n10a | scale / 1000000 | lookup / 0 | 0.855 / 1.039 | 14.250 |
| wsl | n10p | flat-unique / 10000 | lookup / 0 | 1.265 / 1.448 | 14.250 |
| wsl | n10p | ladder-shared / 1024 | lookup / 0 | 16.787 / 18.386 | 16.250 |
| wsl | n10p | ladder-unique / 1024 | lookup / 0 | 17.274 / 18.621 | 16.500 |
| wsl | n10p | scale / 1000000 | lookup / 0 | 0.857 / 1.098 | 14.250 |
| wsl | n11a | flat-unique / 10000 | lookup / 0 | 1.258 / 1.702 | 14.250 |
| wsl | n11a | ladder-shared / 1024 | lookup / 0 | 3.213 / 3.961 | 16.250 |
| wsl | n11a | ladder-unique / 1024 | lookup / 0 | 3.604 / 3.942 | 16.250 |
| wsl | n11a | scale / 1000000 | lookup / 0 | 0.829 / 1.017 | 14.250 |
| wsl | n11p | flat-unique / 10000 | lookup / 0 | 1.181 / 1.224 | 14.250 |
| wsl | n11p | ladder-shared / 1024 | lookup / 0 | 3.236 / 3.571 | 16.250 |
| wsl | n11p | ladder-unique / 1024 | lookup / 0 | 3.798 / 4.180 | 16.500 |
| wsl | n11p | scale / 1000000 | lookup / 0 | 0.869 / 1.047 | 14.250 |

## Validation and provenance

- 640 new timings: 400 matrix and 240 unprofiled tail observations, serial hosts with no builds/heavy I/O overlap.
- 340 new full-suite cases (85 per new variant per host), plus 340 reused immutable n10 control cases; 306 native calls per qualification campaign.
- 160 additional decoder cases: 20 per variant per host, 14 malformed and 6 valid boundary cases per set; valid content hashes ensure the codec is actually exercised.
- Per host: 227073 differential transitions (145103 accepted), plus 2046 ladder entries; exact old/new Result and error text agree.
- Deep ladder component checks: 1048575 -> 3069 (about 342x fewer), measured by separate native counters, not inferred from wall time.
- 40 full performance-tree audits: four immutable seeds and sixteen final trees per host, independently checked against the unchanged Python oracle and native semantic scans.
- All variants/hosts have identical result roots, semantic digests and structural counters; lookup leaves inventory unchanged; edit preserves old snapshots and publishes generation 2 atomically.
- Held-reader/GC/relocation, valid-hash corruption, quota and process-fault tests remain in the full qualification. Physical power loss is not covered.
- The first archive-verifier attempt exposed an overly specific harness expectation: a 4097-byte stored path is rejected earlier by the unchanged decoder front-code bound, not by path_valid. Archived errors agreed across all variants. The verifier expectation was corrected to that exact earlier-layer error; native code, campaigns and archives were unchanged. The failed verifier receipt is retained. The action journal also retains a no-match AGENTS search and a rejected report-patch context.
- Independent archive verifier completed 52882 checks, binding build source/flags/binary hashes, campaign receipts, rows, every sample and recomputed aggregate. Native compilations, differential probes, qualifications and performance campaigns passed on their first attempts.

| Host | Archive bytes | Archive SHA-256 |
|---|---:|---|
| windows | 8294697 | 9bf548743b65976eb28f899089469a805d872b374b0d9816edd5409d66195070 |
| wsl | 8403361 | 717d9f8e2b5c2bf9089a9b75d30e20738746cc4f65ab926864031b9795bb8767 |

[Windows manifest](evidence/windows-manifest.json), [Windows evidence](evidence/windows.zip), [WSL manifest](evidence/wsl-manifest.json), [WSL evidence](evidence/wsl.zip). Physical CAS/database files and native binaries remain on SSD; immutable source and binary hashes are retained for replay.

## Limits and next step

These are warm-host namespace operations: copy/fsync and verification are outside native timing, Store close is inside, and OS process wall time includes launch. Results do not establish device-cold behavior or end-to-end build/Bazel speedups. Five-sample controls do not establish tight confidence bounds; 30-sample p95 is an empirical order statistic. Shared prefixes receive the largest benefit; flat paths still need full validation.

The next bounded experiment is the broad common-format comparison of retained n6a and the complete n11a candidate, including the earlier depth/cardinality and 10M-entry corpus. Do not select the general format from the narrower four-shape matrix here. Full namespace parent/traversal/BUILD/overlay semantics, source provenance/cooperating ingress, capability matrix, native Mac/ARM and the separate G2-G4 obligations remain open.
