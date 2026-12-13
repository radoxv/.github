# radoxv organization defaults

This repository provides shared [contribution guidance](CONTRIBUTING.md),
[conduct](CODE_OF_CONDUCT.md), [security](SECURITY.md), and [support](SUPPORT.md)
policies, plus [pull request](pull_request_template.md) and
[issue templates](.github/ISSUE_TEMPLATE/) and [funding settings](.github/FUNDING.yml).
Keep the root `FUNDING.yml` and `ISSUE_TEMPLATE/` copies in sync with their
GitHub-discovered counterparts under `.github/`.

## Reusable V library CI

Call [`v-library-ci.yml`](.github/workflows/v-library-ci.yml) from a workflow in
your V library repository:

```yaml
name: CI
'on':
  push:
    branches: [main]
  pull_request:
    types: [opened, synchronize, reopened, labeled, unlabeled]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  ci:
    uses: radoxv/.github/.github/workflows/v-library-ci.yml@e03c7753329ebe9abacca39dba4211521187fcdc # v1.0.3
```

Pin callers to an immutable full commit SHA (never `@main`). The caller supplies
`.v-version`, `tools/test.py`, and the Makefile targets
for enabled Linux checks. Documentation and import scripts are optional; the
canonical [`tools/check_docs.py`](tools/check_docs.py) lives in this repository.
Documentation-only and `tools/check_docs.py`-only PRs and pushes skip native
and Linux quality jobs; `ci-gate` reports the combined result. ThreadSanitizer
is opt-in (`run_tsan: true`).

The static policy check reads the top-level `version` in the caller's
`vlint.toml`. By default (`vlint_version: 'latest'`, or an empty value), CI
uses the newest compatible stable `rad-ox/vlint` release that publishes both
the Linux x64 archive and `SHA256SUMS`: schema 1 uses the 0.2.x or earlier
0.x line, and schema 2 uses 0.3.0 or later. CI verifies the archive against the
release's `SHA256SUMS`. To pin a release, set `vlint_version` without the `v`
prefix. If you also set `vlint_sha256`, the archive must match that digest
as well. An explicit digest is required for pinned releases that do not
publish `SHA256SUMS`.

If the library imports other V modules, pass `v_deps` under the caller job's
`with:`:

```yaml
    with:
      v_deps: 'radoxv/base@v0.2.0:base'
```

Use a ref that exists in the dependency repository. List multiple dependencies
separated by commas without spaces. Each entry uses `owner/repo@ref:modname`,
where `ref` can be a tag, branch, or full commit SHA and `modname` is the
directory V imports. CI installs them into
`~/.vmodules` on Ubuntu and Windows without changing `VMODULES`. If your
Makefile overrides the module search path, make sure it still searches
`~/.vmodules`. Omit `v_deps` to skip installation.
