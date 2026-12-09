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
    uses: radoxv/.github/.github/workflows/v-library-ci.yml@main
```

The caller supplies `.v-version`, `tools/test.py`, and the Makefile targets
for enabled Linux checks. Documentation and import scripts are optional.
Documentation-only PRs skip native and Linux quality jobs; `ci-gate`
reports the combined result. ThreadSanitizer is opt-in (`run_tsan: true`).
