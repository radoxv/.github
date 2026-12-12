# radoxv

We build V libraries for predictable, resource-bounded software with minimal
acyclic dependencies, explicit limits and failure modes, and verification in
both default-GC and `-gc none` builds.

## Published Libraries

- [`radoxv/base`](https://github.com/radoxv/base) — zero-dependency root foundation for typed values, structured errors, validation, budgets, monotonic context, clocks, configuration, and timing profiles.
- [`radoxv/memory`](https://github.com/radoxv/memory) — explicit-lifetime memory foundation for buffers, views, aligned allocations, bounded arenas, object and buffer pools, data-oriented layouts, memory-mapped files, and virtual memory adapters.
- [`radoxv/kernels`](https://github.com/radoxv/kernels) — explicit-policy computational kernels and numeric foundation (CPU dispatch, bits, bytes, arithmetic, random, units, decimal, numeric, statistics, SIMD).
- [`radoxv/collections`](https://github.com/radoxv/collections) — explicit-lifetime bounded vectors, deques, flat maps, generational slot stores, bounded/concurrent queues, bitsets, hash tables, trees, caches, UTF-8 text, sketches, persistent tries, spatial indexes, and static search layouts.
- [`radoxv/codec`](https://github.com/radoxv/codec) — authoritative schemas, bounded binary framing, strict JSON, Protobuf/CBOR schema codecs, pinned Unicode text, bounded streaming compression, and C ABI interop.
- [`radoxv/tasks`](https://github.com/radoxv/tasks) — structured tasks, worker pools, work-stealing, byte I/O, reactor, supervised actors, timers/schedules, and resilience primitives.
- [`radoxv/storage`](https://github.com/radoxv/storage) — page storage, write-ahead journal, B-tree indexes, MVCC snapshots, and append-only segmented logs with checksummed crash recovery.
- [`radoxv/check`](https://github.com/radoxv/check) — deterministic property testing, shrinking, bounded fuzzing, fault injection, controlled concurrency testing, and ULP/floating-point numeric checks.
- [`radoxv/flow`](https://github.com/radoxv/flow) — bounded backpressure channels, fused batch pipelines, monotonic checkpoints, tumbling/sliding/session windows, and offline-spooled sensor telemetry.
- [`radoxv/observe`](https://github.com/radoxv/observe) — W3C Trace Context propagation, policy-driven secret redaction, structured logging, bounded-cardinality meters, deterministic tracing, and JSONL/Prometheus sinks.
- [`radoxv/bench`](https://github.com/radoxv/bench) — explicit-policy micro/macro benchmarking with DCE barriers, hardware/allocation counters, Student-t/bootstrap/Welch/Mann-Whitney statistical analysis, and CRC32C-verified baselines.
- [`radoxv/state`](https://github.com/radoxv/state) — explicit-policy deterministic finite state machines, guarded transitions, and durable journal-backed step workflows with crash recovery and idempotent replay.
- [`radoxv/tensor`](https://github.com/radoxv/tensor) — explicit-lifetime N-dimensional strided tensors, broadcasting, views, and explicit-scale quantized tensors (`tensor.quantized`) with dual GC / `-gc none` verification.
- [`radoxv/embedded`](https://github.com/radoxv/embedded) — explicit-policy HAL buses, deterministic drivers, bounded RTOS queues/timers, static memory pools, hardware watchdogs, wear-leveled flash, and board profiles.
- [`radoxv/inspect`](https://github.com/radoxv/inspect) — static source/AST analysis, architectural DAG/layer auditing, API surface diffing, effect/lifetime checks, build/artifact profiles, and bounded specification exploration.
- [`radoxv/compute`](https://github.com/radoxv/compute) — explicit-policy compute device discovery, cost models, pinned/staged buffers, fences, and deterministic execution plans (`compute.plan`) over `radoxv/tensor`.
- [`radoxv/query`](https://github.com/radoxv/query) — explicit-policy columnar batches, typed expression evaluation, logical/physical query planner and optimizer, bounded spill-to-disk execution, and `flow` streaming bridge.
- [`radoxv/security`](https://github.com/radoxv/security) — explicit-policy cryptographic primitives, post-quantum KEM/signatures, zeroized secrets, identities, capabilities, policy evaluation, provenance/attestation, sandboxing, vulnerability scanning, and privacy redaction.
- [`radoxv/observations`](https://github.com/radoxv/observations) — explicit-policy sensor measurements with dimensional units, propagated uncertainty, quality/usability matrices, and bounded time-series aggregation.
- [`radoxv/search`](https://github.com/radoxv/search) — explicit-policy BM25 full-text inverted indexes, HNSW approximate nearest-neighbor graphs, product quantization (`PQ`), and hybrid lexical/vector search.
- [`radoxv/linalg`](https://github.com/radoxv/linalg) — explicit-policy dense linear algebra, decompositions (LU/QR/Cholesky/SVD/eigen), DSP/signal filtering and FFT, nonlinear optimization, and reverse-mode autodiff over `radoxv/tensor`.
- [`radoxv/simulation`](https://github.com/radoxv/simulation) — explicit-policy deterministic discrete-event simulation, fault injection, reproducible trace digests, fixed-step integrators (`simulation.engine`), and bounded robotics simulation harnesses (`simulation.robotics_sim`).
- [`radoxv/wire`](https://github.com/radoxv/wire) — explicit-policy networking and industrial protocols: HTTP, RPC, messaging, MQTT, CoAP, BLE, Thread, Matter, LoRaWAN, Modbus, OPC UA, CAN, DDS, discovery, and time synchronization.
- [`radoxv/app`](https://github.com/radoxv/app) — explicit-policy application runtime: lifecycle/event loop, UI tree, terminal cell renderer, media buffers, generational ECS, structured documents, and capability-gated plugins.
- [`radoxv/geometry`](https://github.com/radoxv/geometry) — explicit-policy 2D/3D computational geometry, adaptive predicates, WGS84/geodesic coordinates (`geometry.geo`), and bounded spatial indexes (`geometry.spatial`).
- [`radoxv/syncdata`](https://github.com/radoxv/syncdata) — explicit-policy state/op CRDTs, causal changesets, hybrid logical clocks (`syncdata.clock`), Merkle sync trees (`syncdata.merkle`), and deterministic Raft replication (`syncdata.replica`).
- [`radoxv/energy`](https://github.com/radoxv/energy) — explicit-policy power/energy metering, carbon accounting, energy budgets, workload scheduling, grid dispatch, and embedded power profiles.
- [`radoxv/ai`](https://github.com/radoxv/ai) — explicit-policy AI runtime and assurance stack across 22 surfaces: models, tokenizers, KV cache, inference/generation, structured outputs, retrieval, guardrails, tool-calling, runs, training, serving, skills, agents, edge/tiny, embodied/VLA/world, and `riskweir`-compatible `ai.eval`.
- [`radoxv/quantum`](https://github.com/radoxv/quantum) — explicit-policy quantum circuits, QASM I/O, statevector and stabilizer simulation, noise channels, circuit compilation, resource estimation, QEC decoders, and provider adapters.

## Verification & Tooling

All libraries share our reusable CI (`v-library-ci.yml`) and are verified under
both default GC and `-gc none` (ASan/LSan/UBSan + TSan), enforced by
[`vlint`](https://github.com/rad-ox/vlint), behavioural contracts via
[`DRIFT`](https://github.com/rad-ox/drift), test-adequacy reviews via
[`Countergreen`](https://github.com/rad-ox/countergreen), and evidence-bound
release/handoff checks via [`Assertide`](https://github.com/rad-ox/assertide).
