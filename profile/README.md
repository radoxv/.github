# radoxv

We build V libraries for predictable, resource-bounded software with minimal
acyclic dependencies, explicit limits and failure modes, and verification in
both default-GC and `-gc none` builds.

- [`radoxv/base`](https://github.com/radoxv/base) — zero-dependency root foundation for typed values, structured errors, validation, budgets, monotonic context, clocks, configuration, and timing profiles.
- [`radoxv/memory`](https://github.com/radoxv/memory) — explicit-lifetime memory foundation for buffers, views, aligned allocations, bounded arenas, object and buffer pools, data-oriented layouts, memory-mapped files, and virtual memory adapters.
