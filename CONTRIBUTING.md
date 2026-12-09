# Contributing to radoxv V libraries

- Start with the repository's README and use its pinned V version. The
  organization baseline is V 0.5.3.
- Preserve behavior in both the default GC mode and `-gc none`. Changes must
  pass the manual-memory checks with zero leaks.
- Run `make check` before opening a PR and list the results, including any
  checks you could not run.
- Add a `CHANGELOG.md` entry with your change. If an entry does not apply,
  explain why in the PR and ask a maintainer to apply `skip-changelog`.
- Contributions to these libraries are submitted under the MIT license; see
  the target repository's `LICENSE`.

The three review layers serve different purposes: CI runs automated checks (run
`make check` locally), DRIFT verifies declared behavioural contracts where
configured, and optional [Countergreen](https://github.com/rad-ox/countergreen)
review helps spot missing assertions or weak tests on green PRs before merge.

For private vulnerability reporting, follow [SECURITY.md](SECURITY.md).

For V compiler and `vlib` bugs, follow the [upstream V guide](docs/upstream-v.md).
