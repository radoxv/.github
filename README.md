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
    uses: radoxv/.github/.github/workflows/v-library-ci.yml@5309d4f66dfa646bd35dd25fee7a138ee4770799 # v1.0.7
```

Pin callers to an immutable full commit SHA (never `@main`). The caller supplies
`.v-version`, `tools/test.py`, and the Makefile targets
for enabled Linux checks. Documentation and import scripts are optional; the
canonical [`tools/check_docs.py`](tools/check_docs.py) lives in this repository.
Documentation-only and `tools/check_docs.py`-only pull requests skip native
and Linux quality jobs; pushes to `main` and `workflow_dispatch` always run the
full suite so commits on `main` carry complete native and sanitizer evidence.
`ci-gate` reports the combined result. ThreadSanitizer (`run_tsan: true`),
multi-process restart checks (`run_restart_check: true`, invoking
`make restart-check` on Linux), and fail-closed line coverage checks
(`run_coverage_check: true`, invoking `make coverage` on Linux) are opt-in.

The static policy check reads the top-level `version` in the caller's
`vlint.toml` and runs before sanitizer jobs so lint failures fail fast. By
default (`vlint_version: ''`), CI uses `tools/vlint/cli-version` if present or
the deterministic schema-pinned `rad-ox/vlint` release and SHA-256 digest
(schema 1: `0.2.1`, schema 2: `0.5.4`), caching the archive and re-verifying
its SHA-256 on both cache hits and misses. Pass `vlint_version: 'latest'` only
for explicit canary resolution, or an explicit `X.Y.Z` (with optional
`vlint_sha256`).

Both [`v-library-ci.yml`](.github/workflows/v-library-ci.yml) and
[`v-library-release.yml`](.github/workflows/v-library-release.yml) (plus
[`clean-room-smoke.yml`](.github/workflows/clean-room-smoke.yml) and the
reusable composite action [`actions/setup-v`](actions/setup-v/action.yml) for
custom jobs) install the official prebuilt `vlang/v` release archive matching
`.v-version`, caching the archive and verifying its SHA-256 fail-closed on both
cache hits and misses against the GitHub Release digest (and optional
`v_sha256` pin) before safe extraction. DRIFT CLI archives in CI and release
follow the same verified archive-cache pattern. This avoids unpinned `vlang/vc`
source-bootstrap drift on cold caches across Linux and Windows.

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

For opt-in line coverage, generate a report with `v cover --json report.json`
and pass the instrumented inputs to `v cover`. Then run
[`tools/check_v_coverage.py`](tools/check_v_coverage.py), for example:

```sh
v cover --json report.json .build/cover
python3 tools/check_v_coverage.py report.json --fail-under 80 \
  --expect "$(realpath src/first.v)" --expect "$(realpath src/second.v)"
```

Use exactly the paths emitted in the report; V 0.5.3 emits absolute paths. The threshold applies to each
expected file, using unrounded counts. Missing files count as 0%; a reported
file with zero points, or a selection with no measured points, fails even at a
zero threshold.

## Reusable V library release

Call [`v-library-release.yml`](.github/workflows/v-library-release.yml) on
semver tags (`v*.*.*`) to package, verify, attest, and publish a library
release:

```yaml
name: Release
'on':
  push:
    tags:
      - 'v*.*.*'
permissions:
  contents: write
  id-token: write
  attestations: write
jobs:
  release:
    uses: radoxv/.github/.github/workflows/v-library-release.yml@5309d4f66dfa646bd35dd25fee7a138ee4770799 # v1.0.7
```

Before attesting provenance or publishing assets, the release workflow runs a
read-only `verify-and-package` job (`permissions: contents: read`) before
handing off SHA-256-verified artifacts to the `publish` job, enforcing three
integrity gates by default:

1. **Tagged commit CI gate (`require_ci_gate: true`):** resolves the tag's
   commit SHA and checks via GitHub API that one coherent full GitHub Actions
   CI suite (`check_suite.id`) completed with `success` on that exact commit —
   verifying `ci-gate`, `docs-check`, `native (ubuntu-latest)`,
   `linux-quality`, and `native (windows-latest)` (unless the caller disables
   Windows with `run_windows: false`) with no in-progress, skipped, or
   overlapping failing runs. Docs-only fast-path runs cannot authorize a
   release. Wait for full CI to turn green on the commit before pushing the tag
   (or trigger `workflow_dispatch` on `ci.yml` and re-run the release
   workflow); set `require_ci_gate: false` only for an explicit opt-out.
   `verify-and-package` stays scoped to `permissions: contents: read` so
   existing three-permission public callers need zero changes (public
   check-runs and statuses are read via the unauthenticated fallback); private
   repositories (or callers wishing to avoid anonymous API quota) should pass
   the optional `secrets.ci_gate_token` with `checks:read` and `statuses:read`.
2. **Isolated tarball consumer smoke test (`run_consumer_smoke: true`):**
   verifies external `.build/dist/SHA256SUMS`, safely extracts the packaged
   tarball into a clean temporary directory outside the repository working tree
   (inside the read-only job), verifies internal `SHA256SUMS` and packaged C
   headers (`*.h`), installs `v_deps` declared in `.github/workflows/ci.yml`
   into an isolated `VMODULES` directory, compiles and executes
   `examples/basic` from the extracted module under both default GC and
   `-gc none -cc gcc`, and verifies that `.build/dist/*` digests did not change
   before attestation.
3. **Optional read-only DRIFT gate evidence (`attach_drift_evidence: false`):**
   opt-in without drift for existing callers. When enabled and both
   `.drift/config.toml` and `tools/drift/cli-version` are present, verifies
   that `.drift/` is excluded from the library tarball, verifies the pinned
   DRIFT CLI archive against freshly fetched `SHA256SUMS` on every run (cache
   hit or miss), executes the read-only contract gate (never `drift approve`,
   recording `gate_mode` honestly for Enterprise vs public OSS CLI and
   preserving repository-specific `v` test flags), confirms the tracked
   checkout remained unchanged, and attaches a deterministic
   `drift-gate-evidence.json` as a separate SLSA-attested release asset while
   keeping `SHA256SUMS` compatible with existing consumers and
   `tools/verify_bom.py`.
4. **Immutable idempotent upload & post-publish verification:** never uses
   `--clobber`. If an unpublished draft release exists for the tag, the
   workflow fails closed with recovery instructions rather than silently
   uploading to an unpublished draft. If a published GitHub Release already
   exists for the tag, each already published expected asset is downloaded and
   compared by SHA-256 against `.build/dist/` — a digest mismatch fails closed,
   matching assets are skipped, and only missing assets are uploaded. After
   publishing, the workflow re-resolves the tag's commit SHA via the GitHub API
   and re-downloads every expected asset in the verified release bundle
   (`<tarball>`, `SHA256SUMS`, and `drift-gate-evidence.json` when attached) to
   verify byte-for-byte SHA-256 parity and payload validity.

## Ecosystem Bill of Materials (BOM) and clean-room smoke test

[`ecosystem/versions.json`](ecosystem/versions.json) publishes a
machine-readable Bill of Materials for released `radoxv` V libraries:
`repo`, `module`, `tag`, `commit_sha`, `v_version`, `v_commit`, `tarball`,
`tarball_sha256`, direct `dependencies`, `slsa_attested`, and `provenance`.

### Provenance transparency

All 39 library releases currently pinned in `ecosystem/versions.json` are
published through the shared `v-library-release.yml` workflow with GitHub
Actions SLSA v1 build provenance attestations (`slsa-github-actions`), so
`ecosystem/coverage-policy.json` carries zero historical unattested exceptions
and all 39 transitive dependency chains are attestation-positive.

Every release tarball SHA-256 digest is pinned in `ecosystem/versions.json` and
verifiable against reproducible builds from `tools/package.sh`.

### Verification and isolated bootstrap

Both tools use only the Python 3 standard library and read all policy data from
explicit CLI arguments (`--online` requires `GH_TOKEN` or `GITHUB_TOKEN` to
stay within GitHub API rate limits):

```sh
# Offline schema, provenance policy, and acyclic DAG check:
python3 tools/verify_bom.py verify --bom ecosystem/versions.json

# Live verification of tags, releases, tarball byte SHA-256, v.mod, and SLSA v1 provenance metadata:
GH_TOKEN="$(gh auth token)" python3 tools/verify_bom.py verify \
  --bom ecosystem/versions.json \
  --online \
  --verify-tarballs \
  --check-attestations \
  --check-latest

# Install verified release tarballs (and transitive dependencies) into a dedicated VMODULES directory:
python3 tools/bootstrap_vmodules.py \
  --bom ecosystem/versions.json \
  --dest ./.vmodules-radoxv \
  --modules storage query \
  --source tarball \
  --verify-v

# Compile against the bootstrapped directory without touching ~/.vmodules:
VMODULES="$PWD/.vmodules-radoxv" v run your_app.v
```

`tools/verify_bom.py --check-attestations` validates the SLSA v1 provenance
DSSE payload metadata returned by the GitHub Attestations API (predicate type,
subject name and SHA-256, repository, tag ref, commit SHA, and builder workflow
prefix). For full offline/Sigstore cryptographic signature verification of an
attested tarball, run `gh attestation verify <tarball> --repo <owner/repo> --signer-workflow radoxv/.github/.github/workflows/v-library-release.yml`.

Use `--all` instead of `--modules ...` to install every library in the BOM, or
`--source git` to check out exact verified commit SHAs instead of release
tarballs. Pass `--clean` **only** on a disposable directory or ephemeral CI
runner: it removes all existing files in `--dest` before installing.

When a new library release is published, refresh the BOM from live GitHub
releases with:

```sh
GH_TOKEN="$(gh auth token)" python3 tools/verify_bom.py generate \
  --policy ecosystem/versions.json \
  --discover-org \
  --exclude .github \
  --out ecosystem/versions.json
```

### BOM graph and clean-room coverage reporting

[`tools/coverage_report.py`](tools/coverage_report.py) is a pure standard-library
analyzer that separates mechanism from policy: it takes the BOM JSON (`--bom`),
smoke workflow YAML (`--workflow`), and optional coverage policy JSON
(`--policy`, such as [`ecosystem/coverage-policy.json`](ecosystem/coverage-policy.json))
as explicit CLI arguments and fails closed on missing inputs, dependency cycles
(reporting a shortest directed cycle path), or unresolved dependencies.

```sh
# Default informative mode on pinned historical attestation exceptions:
python3 tools/coverage_report.py \
  --bom ecosystem/versions.json \
  --workflow .github/workflows/clean-room-smoke.yml \
  --policy ecosystem/coverage-policy.json

# Machine-readable JSON output:
python3 tools/coverage_report.py \
  --bom ecosystem/versions.json \
  --workflow .github/workflows/clean-room-smoke.yml \
  --policy ecosystem/coverage-policy.json \
  --json

# Strict attestation gate (fails closed on any slsa_attested: false entry):
python3 tools/coverage_report.py \
  --bom ecosystem/versions.json \
  --workflow .github/workflows/clean-room-smoke.yml \
  --policy ecosystem/coverage-policy.json \
  --strict-attestations
```

The report tracks nodes, direct dependency edges, transitive dependency pairs,
declarative BOM attestation flags, all-positive attestation chains, and both
installed and directly imported consumer smoke coverage. It always records
`"signature_check": "not_run"` separately from BOM `slsa_attested` metadata
flags; use `tools/verify_bom.py --online --check-attestations` for GitHub API
SLSA metadata verification and `gh attestation verify` for cryptographic
signature verification.

[`.github/workflows/clean-room-smoke.yml`](.github/workflows/clean-room-smoke.yml)
runs weekly and on `workflow_dispatch` with `contents: read` to verify the BOM
online (including tarball byte hashes, SLSA v1 provenance metadata, required
`drift-gate-evidence.json` assets via `--require-drift-evidence`, and latest
release checks), validate BOM graph and coverage invariants with
`tools/coverage_report.py` and its unit tests, and bootstrap, compile, and
execute **9** clean-room consumer verticals installing all **39/39** BOM
libraries (with **39/39** directly imported by consumer entry points, including
`base`, `storage`+`query`, `tensor`+`linalg`+`science`, `ai`,
`robotics`+`iot`, `energy`, `quantum`, `calendar`+`currency`+`regexp`+`otlphttp`+`schemabridge`+`mcpbridge`,
and `edge_demo`) under both default GC and `-gc none -cc gcc`, recording both
installed and directly imported modules per scenario.
