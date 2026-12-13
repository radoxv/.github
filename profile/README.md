# radoxv

**Predictable, resource-bounded V libraries** engineered as a strictly acyclic
industrial ecosystem — explicit policies and limits, fail-closed semantics, and
dual verification in default-GC and `-gc none` builds.

![V 0.5.3](https://img.shields.io/badge/V-0.5.3-5D87BF?style=flat-square)
![Memory](https://img.shields.io/badge/memory-GC%20%2B%20--gc%20none-2E7D32?style=flat-square)
![Libraries](https://img.shields.io/badge/libraries-31%20%2F%2032%20published-1565C0?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-455A64?style=flat-square)

---

## Ecosystem Map

| Phase | Layer | Published Libraries |
| :--- | :--- | :--- |
| **01** | **Foundations** | [`base`](https://github.com/radoxv/base) · [`memory`](https://github.com/radoxv/memory) |
| **02** | **Quality & Structures** | [`check`](https://github.com/radoxv/check) · [`collections`](https://github.com/radoxv/collections) |
| **03** | **Data, Concurrency & Streaming** | [`codec`](https://github.com/radoxv/codec) · [`tasks`](https://github.com/radoxv/tasks) · [`storage`](https://github.com/radoxv/storage) · [`flow`](https://github.com/radoxv/flow) · [`query`](https://github.com/radoxv/query) |
| **04** | **Compute Kernels & Benchmarks** | [`kernels`](https://github.com/radoxv/kernels) · [`bench`](https://github.com/radoxv/bench) |
| **05** | **Observability, Security & IoT** | [`observe`](https://github.com/radoxv/observe) · [`security`](https://github.com/radoxv/security) · [`wire`](https://github.com/radoxv/wire) · [`iot`](https://github.com/radoxv/iot) |
| **06** | **AI, Tensors & Search** | [`tensor`](https://github.com/radoxv/tensor) · [`compute`](https://github.com/radoxv/compute) · [`search`](https://github.com/radoxv/search) · [`ai`](https://github.com/radoxv/ai) |
| **07** | **Domains, Runtime & Scientific** | [`state`](https://github.com/radoxv/state) · [`embedded`](https://github.com/radoxv/embedded) · [`inspect`](https://github.com/radoxv/inspect) · [`observations`](https://github.com/radoxv/observations) · [`linalg`](https://github.com/radoxv/linalg) · [`simulation`](https://github.com/radoxv/simulation) · [`app`](https://github.com/radoxv/app) · [`geometry`](https://github.com/radoxv/geometry) · [`syncdata`](https://github.com/radoxv/syncdata) · [`energy`](https://github.com/radoxv/energy) · [`quantum`](https://github.com/radoxv/quantum) · [`science`](https://github.com/radoxv/science) · *`robotics` (in progress)* |

---

## Library Catalog

<details>
<summary><strong>Phase 01 · Foundations</strong> — 2 / 2 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/base`](https://github.com/radoxv/base) | Zero-dependency root foundation: typed values, structured errors, validation, budgets, monotonic context, clocks, configuration, and timing profiles. |
| [`radoxv/memory`](https://github.com/radoxv/memory) | Explicit-lifetime buffers, views, aligned allocations, bounded arenas, object and buffer pools, data-oriented layouts, memory-mapped files, and virtual memory adapters. |

</details>

<details>
<summary><strong>Phase 02 · Quality &amp; Structures</strong> — 2 / 2 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/check`](https://github.com/radoxv/check) | Deterministic property testing, shrinking, bounded fuzzing, fault injection, controlled concurrency testing, and ULP/floating-point numeric checks. |
| [`radoxv/collections`](https://github.com/radoxv/collections) | Bounded vectors, deques, flat maps, generational slot stores, bounded/concurrent queues, bitsets, hash tables, trees, caches, UTF-8 text, sketches, persistent tries, spatial indexes, and static search layouts. |

</details>

<details>
<summary><strong>Phase 03 · Data, Concurrency &amp; Streaming</strong> — 5 / 5 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/codec`](https://github.com/radoxv/codec) | Authoritative schemas, bounded binary framing, strict JSON, Protobuf/CBOR schema codecs, pinned Unicode text, bounded streaming compression, and C ABI interop. |
| [`radoxv/tasks`](https://github.com/radoxv/tasks) | Structured tasks, worker pools, work-stealing, byte I/O, reactor, supervised actors, timers/schedules, and resilience primitives. |
| [`radoxv/storage`](https://github.com/radoxv/storage) | Page storage, write-ahead journal, B-tree indexes, MVCC snapshots, and append-only segmented logs with checksummed crash recovery. |
| [`radoxv/flow`](https://github.com/radoxv/flow) | Bounded backpressure channels, fused batch pipelines, monotonic checkpoints, tumbling/sliding/session windows, and offline-spooled sensor telemetry. |
| [`radoxv/query`](https://github.com/radoxv/query) | Columnar batches, typed expression evaluation, logical/physical query planner and optimizer, bounded spill-to-disk execution, and `flow` streaming bridge. |

</details>

<details>
<summary><strong>Phase 04 · Compute Kernels &amp; Benchmarks</strong> — 2 / 2 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/kernels`](https://github.com/radoxv/kernels) | Explicit-policy computational kernels and numeric foundation: CPU dispatch, bits, bytes, arithmetic, random, units, decimal, numeric, statistics, and SIMD. |
| [`radoxv/bench`](https://github.com/radoxv/bench) | Micro/macro benchmarking with DCE barriers, hardware/allocation counters, Student-t/bootstrap/Welch/Mann-Whitney statistical analysis, and CRC32C-verified baselines. |

</details>

<details>
<summary><strong>Phase 05 · Observability, Security &amp; IoT</strong> — 4 / 4 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/observe`](https://github.com/radoxv/observe) | W3C Trace Context propagation, policy-driven secret redaction, structured logging, bounded-cardinality meters, deterministic tracing, and JSONL/Prometheus sinks. |
| [`radoxv/security`](https://github.com/radoxv/security) | Cryptographic primitives, post-quantum KEM/signatures, zeroized secrets, identities, capabilities, policy evaluation, provenance/attestation, sandboxing, vulnerability scanning, and privacy redaction. |
| [`radoxv/wire`](https://github.com/radoxv/wire) | Networking and industrial protocols: HTTP, RPC, messaging, MQTT, CoAP, BLE, Thread, Matter, LoRaWAN, Modbus, OPC UA, CAN, DDS, discovery, and time synchronization. |
| [`radoxv/iot`](https://github.com/radoxv/iot) | Device lifecycle, registry, provisioning, digital twins, signed firmware updates, fleet rollouts, gateways, offline spools, health diagnostics, management, and robotics fleet coordination. |

</details>

<details>
<summary><strong>Phase 06 · AI, Tensors &amp; Search</strong> — 4 / 4 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/tensor`](https://github.com/radoxv/tensor) | Explicit-lifetime N-dimensional strided tensors, broadcasting, views, and explicit-scale quantized tensors (`tensor.quantized`). |
| [`radoxv/compute`](https://github.com/radoxv/compute) | Compute device discovery, cost models, pinned/staged buffers, fences, and deterministic execution plans (`compute.plan`) over `radoxv/tensor`. |
| [`radoxv/search`](https://github.com/radoxv/search) | BM25 full-text inverted indexes, HNSW approximate nearest-neighbor graphs, product quantization (`PQ`), and hybrid lexical/vector search. |
| [`radoxv/ai`](https://github.com/radoxv/ai) | AI runtime and assurance stack across 22 surfaces: models, tokenizers, KV cache, inference/generation, structured outputs, retrieval, guardrails, tool-calling, runs, training, serving, skills, agents, edge/tiny, embodied/VLA/world, and `riskweir`-compatible `ai.eval`. |

</details>

<details>
<summary><strong>Phase 07 · Domains, Runtime &amp; Scientific</strong> — 12 / 13 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/state`](https://github.com/radoxv/state) | Deterministic finite state machines, guarded transitions, and durable journal-backed step workflows with crash recovery and idempotent replay. |
| [`radoxv/embedded`](https://github.com/radoxv/embedded) | HAL buses, deterministic drivers, bounded RTOS queues/timers, static memory pools, hardware watchdogs, wear-leveled flash, and board profiles. |
| [`radoxv/inspect`](https://github.com/radoxv/inspect) | Static source/AST analysis, architectural DAG/layer auditing, API surface diffing, effect/lifetime checks, build/artifact profiles, and bounded specification exploration. |
| [`radoxv/observations`](https://github.com/radoxv/observations) | Sensor measurements with dimensional units, propagated uncertainty, quality/usability matrices, and bounded time-series aggregation. |
| [`radoxv/linalg`](https://github.com/radoxv/linalg) | Dense linear algebra, decompositions (LU/QR/Cholesky/SVD/eigen), DSP/signal filtering and FFT, nonlinear optimization, and reverse-mode autodiff over `radoxv/tensor`. |
| [`radoxv/simulation`](https://github.com/radoxv/simulation) | Deterministic discrete-event simulation, fault injection, reproducible trace digests, fixed-step integrators (`simulation.engine`), and robotics simulation harnesses (`simulation.robotics_sim`). |
| [`radoxv/app`](https://github.com/radoxv/app) | Application runtime: lifecycle/event loop, UI tree, terminal cell renderer, media buffers, generational ECS, structured documents, and capability-gated plugins. |
| [`radoxv/geometry`](https://github.com/radoxv/geometry) | 2D/3D computational geometry, adaptive predicates, WGS84/geodesic coordinates (`geometry.geo`), and bounded spatial indexes (`geometry.spatial`). |
| [`radoxv/syncdata`](https://github.com/radoxv/syncdata) | State/op CRDTs, causal changesets, hybrid logical clocks (`syncdata.clock`), Merkle sync trees (`syncdata.merkle`), and deterministic Raft replication (`syncdata.replica`). |
| [`radoxv/energy`](https://github.com/radoxv/energy) | Power/energy metering, carbon accounting, energy budgets, workload scheduling, grid dispatch, and embedded power profiles. |
| [`radoxv/quantum`](https://github.com/radoxv/quantum) | Quantum circuits, QASM I/O, statevector and stabilizer simulation, noise channels, circuit compilation, resource estimation, QEC decoders, and provider adapters. |
| [`radoxv/science`](https://github.com/radoxv/science) | Sparse linear algebra, ODE/PDE/root solvers, IEEE-754 interval arithmetic, graph algorithms, and reproducible experiment records. |

</details>

---

## Engineering Standards & Verification

- **Strict acyclic DAG:** every repository enforces its downward-only runtime import boundary via `check_imports.py` and external `VMODULES` import probes (`ext-probe`).
- **Explicit policy, fail-closed:** `.unset` enum guards, bounded capacities, error atomicity, and structured `base.errors` categories across every public surface.
- **Dual memory verification:** tested on Linux and Windows (including MinGW GCC checks for native Windows FFI) under both default GC and `-gc none` (`ASan` / `LSan` / `UBSan` 0 leaks, `TSan` 0 races).

| Stage | Tooling | Role |
| :--- | :--- | :--- |
| **CI & Provenance** | [`v-library-ci.yml`](https://github.com/radoxv/.github/blob/main/.github/workflows/v-library-ci.yml) · [`v-library-release.yml`](https://github.com/radoxv/.github/blob/main/.github/workflows/v-library-release.yml) | Shared Linux/Windows matrix, cached `VMODULES`, deterministic tarballs, `SHA256SUMS`, and signed SLSA build provenance. |
| **Static Policy** | [`vlint`](https://github.com/rad-ox/vlint) | Fail-closed schema v2 rules (`--fail-on-warn`) for `-gc none` safety, FFI portability, and build hygiene. |
| **Behaviour Contracts** | [`DRIFT`](https://github.com/rad-ox/drift) | Owner-approved behavioural contracts with mutation-verified proof obligations. |
| **Test Adequacy & Release Claims** | [`Countergreen`](https://github.com/rad-ox/countergreen) · [`Assertide`](https://github.com/rad-ox/assertide) · [`Riskweir`](https://github.com/rad-ox/riskweir) | Diff-scoped test-adequacy reviews, evidence-bound release closeouts, and anytime-valid statistical gates for stochastic evals. |

