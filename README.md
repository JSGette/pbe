# PBE — Phase-free Build Engine

Architecture and research proposals are developed on dedicated branches before implementation.

## M0 research branch — 2026-12-05

- [Adapted RFC v0.6, including pinned SkyWalker audit](docs/architecture/RFC-001.md)
- [Full research report (Russian)](research/REPORT.md)
- [P00–P16 diagnostic results and raw evidence](research/results/)
- [Protocols](research/PROTOCOL.md), [supplemental faults/scale](research/SUPPLEMENT-PROTOCOL.md), [replay](research/REPLAY.md)
- [Per-action journal](research/activity/README.md)
- [Partial Bazel conformance lock](conformance/bazel-9.3.3.lock.json)

This branch contains experimental probes and reference models. A diagnostic pass
does not qualify M0 or establish Bazel compatibility. Full gates, scale gaps and
the owner's deferred Mac/ARM validation are explicitly tracked in the report.
