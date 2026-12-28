# radoxv

Resource-bounded libraries for **V**, built around explicit limits,
clear ownership, and an acyclic dependency graph. Every library targets
both default GC and `-gc none` on a pinned **V 0.5.3** baseline (`v0.1.x`–`v0.5.x` releases).

![V 0.5.3](https://img.shields.io/badge/V-0.5.3-5D87BF?style=flat-square)
![Memory](https://img.shields.io/badge/memory-GC%20%2B%20--gc%20none-2E7D32?style=flat-square)
![Libraries](https://img.shields.io/badge/libraries-39%20published-1565C0?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-455A64?style=flat-square)
[![Sponsor](https://img.shields.io/badge/sponsor-rad--ox-EA4AAA?style=flat-square&logo=githubsponsors)](https://github.com/sponsors/rad-ox)

---

## Start Here

- **Foundations & structures:** start with [`base`](https://github.com/radoxv/base), [`memory`](https://github.com/radoxv/memory), and [`collections`](https://github.com/radoxv/collections).
- **Data, storage & streaming:** combine [`codec`](https://github.com/radoxv/codec), [`storage`](https://github.com/radoxv/storage), [`flow`](https://github.com/radoxv/flow), and [`query`](https://github.com/radoxv/query).
- **Domains & numerics:** pick any library below; each repository's `v.mod` declares its direct dependencies and `.github/workflows/ci.yml` pins the full tested graph.
- **Verified multi-library installation (BOM):** for multi-module graphs, see the [organization distribution guide](https://github.com/radoxv/.github/blob/main/README.md#ecosystem-bill-of-materials-bom-and-clean-room-smoke-test), the pinned Bill of Materials ([`ecosystem/versions.json`](https://github.com/radoxv/.github/blob/main/ecosystem/versions.json)), and the isolated tarball bootstrapper ([`tools/bootstrap_vmodules.py`](https://github.com/radoxv/.github/blob/main/tools/bootstrap_vmodules.py)).

```sh
v install https://github.com/radoxv/base
```

---

## Ecosystem Map

Groups below are thematic, not strict dependency layers. Every repository
enforces its own downward-only acyclic imports via `v.mod` and
`tools/check_imports.py`.

| Domain Group | Libraries | Focus |
| :--- | :--- | :--- |
| **Foundations** | [`base`](https://github.com/radoxv/base) · [`memory`](https://github.com/radoxv/memory) · [`calendar`](https://github.com/radoxv/calendar) · [`currency`](https://github.com/radoxv/currency) · [`regexp`](https://github.com/radoxv/regexp) | Errors, context, clocks, budgets, buffers, arenas, pools, civil dates/timezones, exact money/FX, bounded RE2-subset regex |
| **Quality & Structures** | [`check`](https://github.com/radoxv/check) · [`collections`](https://github.com/radoxv/collections) | Property testing, fuzzing, bounded containers and indexes |
| **Data, Concurrency & Streaming** | [`codec`](https://github.com/radoxv/codec) · [`schemabridge`](https://github.com/radoxv/schemabridge) · [`tasks`](https://github.com/radoxv/tasks) · [`storage`](https://github.com/radoxv/storage) · [`flow`](https://github.com/radoxv/flow) · [`query`](https://github.com/radoxv/query) | Schemas, JSON/OpenAPI/Protobuf bridges, actors/workers, KV/WAL/MVCC storage, streaming, queries |
| **Kernels & Benchmarks** | [`kernels`](https://github.com/radoxv/kernels) · [`bench`](https://github.com/radoxv/bench) | Numeric/bit/SIMD kernels, statistical benchmarking |
| **Observability, Security & IoT** | [`observe`](https://github.com/radoxv/observe) · [`otlphttp`](https://github.com/radoxv/otlphttp) · [`security`](https://github.com/radoxv/security) · [`wire`](https://github.com/radoxv/wire) · [`iot`](https://github.com/radoxv/iot) · [`edge_demo`](https://github.com/radoxv/edge_demo) | Tracing/logging, OTLP/HTTP export, crypto/capabilities, protocols, device fleets, reference edge relay |
| **AI, Tensors & Search** | [`tensor`](https://github.com/radoxv/tensor) · [`compute`](https://github.com/radoxv/compute) · [`search`](https://github.com/radoxv/search) · [`ai`](https://github.com/radoxv/ai) · [`mcpbridge`](https://github.com/radoxv/mcpbridge) | Strided tensors, execution plans, BM25/HNSW search, AI runtime, MCP/JSON-RPC bridge |
| **Runtime, Embedded & Analysis** | [`state`](https://github.com/radoxv/state) · [`app`](https://github.com/radoxv/app) · [`embedded`](https://github.com/radoxv/embedded) · [`inspect`](https://github.com/radoxv/inspect) | State machines/workflows, app runtime, HAL/RTOS, static analysis |
| **Sensors, Sync & Energy** | [`observations`](https://github.com/radoxv/observations) · [`syncdata`](https://github.com/radoxv/syncdata) · [`energy`](https://github.com/radoxv/energy) | Dimensional telemetry, CRDTs/Raft sync, power and carbon budgets |
| **Math, Physics & Scientific** | [`linalg`](https://github.com/radoxv/linalg) · [`geometry`](https://github.com/radoxv/geometry) · [`simulation`](https://github.com/radoxv/simulation) · [`quantum`](https://github.com/radoxv/quantum) · [`science`](https://github.com/radoxv/science) · [`robotics`](https://github.com/radoxv/robotics) | Linear algebra/autodiff, geometry, DES, quantum circuits, solvers, robotics |

---

## Library Catalog

<details open>
<summary><strong>Foundations</strong> — 5 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/base`](https://github.com/radoxv/base) | Zero-dependency root library: domain value types, structured errors, validation, resource budgets, monotonic context, clocks, typed config, and timing profiles. |
| [`radoxv/memory`](https://github.com/radoxv/memory) | Owned buffers, views, aligned allocations, bounded arenas, object and buffer pools, data-oriented layouts, memory-mapped files, and virtual memory adapters. |
| [`radoxv/calendar`](https://github.com/radoxv/calendar) | Civil dates, wall times, IANA/TZif timezone transitions, horizon-bounded cron scheduling, and RFC 5545 monthly recurrence rules (`calendar.rrule`) with explicit ambiguity policies. |
| [`radoxv/currency`](https://github.com/radoxv/currency) | Exact decimal monetary amounts, ISO-4217 currencies, explicit rounding policies, deterministic FX quotes, and multi-currency ledgers. |
| [`radoxv/regexp`](https://github.com/radoxv/regexp) | Bounded leftmost-first pure-V RE2-subset regular expression engine with strict UTF-8 or raw-byte input, ASCII case folding, named captures, and reusable workspaces. |

</details>

<details>
<summary><strong>Quality &amp; Structures</strong> — 2 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/check`](https://github.com/radoxv/check) | Deterministic property testing, shrinking, bounded fuzzing, fault injection, controlled concurrency testing, and IEEE-754/ULP numeric checks. |
| [`radoxv/collections`](https://github.com/radoxv/collections) | Bounded vectors, deques, flat maps, generational slot stores, bounded/concurrent queues, bitsets, hash tables, trees, caches, UTF-8 text, sketches, persistent tries, spatial indexes, and static search layouts. |

</details>

<details>
<summary><strong>Data, Concurrency &amp; Streaming</strong> — 6 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/codec`](https://github.com/radoxv/codec) | Schemas, bounded binary framing, strict JSON, Protobuf/CBOR schema codecs, pinned Unicode text, bounded streaming compression, and C ABI helpers. |
| [`radoxv/schemabridge`](https://github.com/radoxv/schemabridge) | Lossless schema bridges translating `codec.schema` definitions to/from JSON Schema, OpenAPI, and Protobuf descriptors with fail-closed fidelity checks. |
| [`radoxv/tasks`](https://github.com/radoxv/tasks) | Structured tasks, worker pools, work-stealing, cancelable byte I/O, reactor, supervised actors, timers/schedules, and resilience primitives. |
| [`radoxv/storage`](https://github.com/radoxv/storage) | Transactional KV store, CRC32C append-only journal with snapshots, fixed-size pager, WAL with redo/undo recovery, B+tree/LSM indexes, and MVCC snapshots. |
| [`radoxv/flow`](https://github.com/radoxv/flow) | Bounded backpressure channels, fused batch pipelines, monotonic checkpoints, tumbling/sliding/session windows, and offline-spooled telemetry. |
| [`radoxv/query`](https://github.com/radoxv/query) | Columnar batches, typed expression evaluation, logical query optimizer, bounded spill-to-disk plan execution, and a `flow` streaming bridge. |

</details>

<details>
<summary><strong>Kernels &amp; Benchmarks</strong> — 2 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/kernels`](https://github.com/radoxv/kernels) | Computational kernels and numeric primitives: CPU feature dispatch, bits, bytes, arithmetic, PRNG, units, exact decimal, compensated reductions, statistics, and ISA-dispatched SIMD with scalar fallback. |
| [`radoxv/bench`](https://github.com/radoxv/bench) | Micro/macro benchmarking with DCE barriers, hardware/allocation counters, Student-t/bootstrap/Welch/Mann-Whitney analysis, and CRC32C-verified baselines. |

</details>

<details>
<summary><strong>Observability, Security &amp; IoT</strong> — 6 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/observe`](https://github.com/radoxv/observe) | W3C Trace Context propagation, policy-driven secret redaction, structured logging, bounded-cardinality meters, deterministic tracing, and JSONL/Prometheus sinks. |
| [`radoxv/otlphttp`](https://github.com/radoxv/otlphttp) | Bounded OTLP/HTTP JSON exporter for `observe` spans, metrics, and logs with backpressure, retry backoff, and TLS/redaction enforcement. |
| [`radoxv/security`](https://github.com/radoxv/security) | Cryptographic primitives, provider-backed post-quantum KEM/signature adapters, best-effort zeroized secrets, identities, capabilities, policy evaluation, attestation, sandbox adapters, scanning, and privacy redaction. |
| [`radoxv/wire`](https://github.com/radoxv/wire) | Networking and industrial protocol adapters: framing/TLS policy, HTTP, RPC, messaging, MQTT 5, CoAP, BLE, Thread, Matter, LoRaWAN, Modbus, OPC UA, CAN, DDS, mDNS/DNS-SD discovery, and NTP/PTP time sync. |
| [`radoxv/iot`](https://github.com/radoxv/iot) | Device lifecycle, registry, provisioning, digital twins, A/B firmware updates, fleet rollouts, gateways, offline spools, health diagnostics, LwM2M management, and robotics fleet views. |
| [`radoxv/edge_demo`](https://github.com/radoxv/edge_demo) | End-to-end reference edge telemetry relay combining `wire`, `storage`, `flow`, `syncdata`, `security`, `observe`, and crash-restart persistence under `-gc none`. |

</details>

<details>
<summary><strong>AI, Tensors &amp; Search</strong> — 5 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/tensor`](https://github.com/radoxv/tensor) | N-dimensional strided tensors, broadcasting, views, and quantized tensors (`tensor.quantized`). |
| [`radoxv/compute`](https://github.com/radoxv/compute) | Compute device discovery, cost models, pinned/staged buffers, fences, and execution plans (`compute.plan`) over `radoxv/tensor`. |
| [`radoxv/search`](https://github.com/radoxv/search) | BM25 full-text inverted indexes, HNSW approximate nearest-neighbor graphs, product quantization, and hybrid lexical/vector retrieval. |
| [`radoxv/ai`](https://github.com/radoxv/ai) | 22-module AI runtime and guardrails stack: model registries, tokenizers, paged KV cache, local tensor inference, streaming generation, constrained structured output, retrieval, guardrails, typed tool calling, replayable runs, training adapters, serving, skills, agents, edge/tiny, offline embodied/VLA/world adapters, and evaluation JSONL export (`ai.eval`). |
| [`radoxv/mcpbridge`](https://github.com/radoxv/mcpbridge) | Bounded Model Context Protocol (MCP) JSON-RPC 2.0 stdio/framing bridge exposing `ai` tools and `schemabridge` schemas with explicit authorization and `-gc none` safety. |

</details>

<details>
<summary><strong>Runtime, Embedded &amp; Analysis</strong> — 4 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/state`](https://github.com/radoxv/state) | Finite state machines, guarded transitions, and journal-backed step workflows with crash recovery and idempotent replay. |
| [`radoxv/app`](https://github.com/radoxv/app) | Application runtime: lifecycle/event loop, UI tree, terminal cell renderer, media buffers, generational ECS, structured documents, and capability-gated plugins. |
| [`radoxv/embedded`](https://github.com/radoxv/embedded) | Board capability profiles, capability-gated HAL, calibrated sensor drivers, bounded RTOS queues and event flags, static memory pools, software heartbeat watchdogs, and NOR flash geometry/wear tracking. |
| [`radoxv/inspect`](https://github.com/radoxv/inspect) | Static source/AST analysis, architectural DAG auditing, API surface diffing, effect/lifetime checks, pure-V ecosystem BOM auditing (`inspect.bom`), build/artifact profiles, and bounded specification checking. |

</details>

<details>
<summary><strong>Sensors, Sync &amp; Energy</strong> — 3 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/observations`](https://github.com/radoxv/observations) | Sensor measurements with dimensional units, propagated uncertainty, quality/usability flags, and bounded time-series aggregation. |
| [`radoxv/syncdata`](https://github.com/radoxv/syncdata) | State-based and delta-state CRDTs, causal changesets, hybrid logical clocks (`syncdata.clock`), Merkle sync trees (`syncdata.merkle`), and deterministic Raft replication (`syncdata.replica`). |
| [`radoxv/energy`](https://github.com/radoxv/energy) | Power and energy metering, carbon accounting, energy budgets, workload scheduling, grid dispatch, and embedded power profiles. |

</details>

<details>
<summary><strong>Math, Physics &amp; Scientific</strong> — 6 published</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/linalg`](https://github.com/radoxv/linalg) | Dense linear algebra, decompositions (LU, QR, Cholesky), DSP/FFT filtering, nonlinear optimization, and reverse-mode autodiff over `radoxv/tensor`. |
| [`radoxv/geometry`](https://github.com/radoxv/geometry) | 2D/3D computational geometry, adaptive predicates, bounded spatial indexes (`geometry`, `geometry.geo`), WGS84/geodesic coordinates, and 3D poses/transforms (`geometry.spatial`). |
| [`radoxv/simulation`](https://github.com/radoxv/simulation) | Discrete-event simulation, fault injection, trace digests, fixed-step integrators (`simulation.engine`), and robotics simulation harnesses (`simulation.robotics_sim`). |
| [`radoxv/quantum`](https://github.com/radoxv/quantum) | Quantum circuits, QASM I/O, statevector and stabilizer simulation, noise channels, circuit compilation, resource estimation, QEC decoders, and provider adapters. |
| [`radoxv/science`](https://github.com/radoxv/science) | Sparse linear algebra, ODE/linear/1D-BVP/constrained solvers, outward-rounded IEEE-754 interval arithmetic, graph algorithms, and reproducible parameter-sweep records. |
| [`radoxv/robotics`](https://github.com/radoxv/robotics) | 17-module robotics autonomy stack: TF frame graphs, URDF/kinematics, sensors, fusion, SLAM/localization, mapping, perception, world state, safety supervisor, tasks, deterministic replay, datasets, diagnostics, and ROS/embodied adapters. |

</details>

<details>
<summary><strong>Optional Native Runtime Adapters</strong> — outside core BOM closure (1 published)</summary>

| Repository | Scope |
| :--- | :--- |
| [`radoxv/ortcpu`](https://github.com/radoxv/ortcpu) | Optional ONNX Runtime C API v32 (`v1.32.0`) CPU `f64` inference provider for `radoxv/ai` with SHA-256-verified archive fetching (`tools/fetch_ort.py`), zero-allocation `ModelProto` policy inspection, quiescent teardown, and separated Lease/copy/native-arena/RSS memory accounting. Kept separate from `ai`'s core pure-V dependency closure. |

</details>

---

## Engineering & Verification

- **Acyclic imports:** each repository verifies its allowed dependency boundary (`check_imports.py`) and builds as an external `VMODULES` consumer (`ext-probe`).
- **Checked boundaries & explicit cleanup:** configuration structs reject `.unset` policies and invalid bounds on checked entry points; owning types release resources idempotently via `destroy()` or `close()`.
- **CI & sanitizers:** native tests run on Linux and Windows (including MinGW GCC FFI checks when `#flag windows` is present). Linux CI also runs `-gc none` under ASan/LSan/UBSan (`0 leaks`), plus ThreadSanitizer (`0 races`) on concurrent repositories (all 39 core libraries plus optional `ortcpu` — 100% in CI).

<details>
<summary><strong>Shared workflows &amp; assurance tooling</strong></summary>

| Stage | Tooling | Role |
| :--- | :--- | :--- |
| **CI & Provenance** | [`v-library-ci.yml`](https://github.com/radoxv/.github/blob/main/.github/workflows/v-library-ci.yml) · [`v-library-release.yml`](https://github.com/radoxv/.github/blob/main/.github/workflows/v-library-release.yml) | Shared Linux/Windows test matrix, cached `VMODULES`, reproducible tarballs, `SHA256SUMS`, and SLSA build provenance. |
| **Static Policy** | [`vlint`](https://github.com/rad-ox/vlint) | Schema v2 static checks (`--fail-on-warn`) for `-gc none` safety, FFI portability, and build hygiene. |
| **Behaviour Contracts** | [`DRIFT`](https://github.com/rad-ox/drift) | Shared CI runs contract schema validation (`drift check`); local pre-release verification runs mutation-verified contract proofs (`make drift-gate`). |
| **Review & Release Checks** | [`Countergreen`](https://github.com/rad-ox/countergreen) · [`Assertide`](https://github.com/rad-ox/assertide) | Diff-scoped test-adequacy reviews and evidence-bound release closeout checks (plus offline Riskweir statistical gates for stochastic evals). |

</details>

---

## Community & Support

- [Contributing](https://github.com/radoxv/.github/blob/main/CONTRIBUTING.md) · [Code of Conduct](https://github.com/radoxv/.github/blob/main/CODE_OF_CONDUCT.md)
- [Support](https://github.com/radoxv/.github/blob/main/SUPPORT.md) · [Security Policy](https://github.com/radoxv/.github/blob/main/SECURITY.md)
- Sponsor development on GitHub Sponsors: [rad-ox](https://github.com/sponsors/rad-ox)


