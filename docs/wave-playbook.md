# `radoxv` Wave Playbook & Seamless Sync

Operational playbook for building and evolving the `radoxv/*` V ecosystem in
Herdr with [`plumbline`](https://github.com/rad-ox) skills and zero-friction
propagation of upgrades across repositories.

## 1. Herdr Workspace Topology

Keep two workspaces cleanly separated:

- **`radoxv` (`wQ`)** — active library production:
  - **`CONTROL` (permanent tab, `cwd = ~/work/repos/radoxv`)** — single wave
    director with `--add-dir` on `industrial_plan`, `plumbline`, `vlint`, and
    `.github`. Owns DAG selection, scaffolding, wave launches, cross-repo
    audits/sync, and wave retrospectives.
  - **`<REPO_A>` & `<REPO_B>` (ephemeral tabs, 2 per wave)** — live from
    Phase 1 through `v0.1.0` release. Close once the release and wave
    retrospective are complete; git history and session store preserve everything.
- **`PLUMBLINE` (`wP`)** — upstream tooling workshop (`vlint`, `drift`,
  `countergreen`, `assertide`, `keelpin`, `riskweir`). All upstream tool
  improvements discovered during retrospectives land here.

## 2. Plumbline Skill Matrix (One Job per Phase)

| Stage | Skill / Tool | Responsibility |
| --- | --- | --- |
| Phase 1–3 · Design & Contracts | `drift` + `drift-review` | Author `.drift/contracts/*.toml`, check coverage via `drift sweep`, and hold the single human stop for owner `drift approve`. |
| Phase 4 · Green Pre-Push | `vlint` + `drift` gate + **`countergreen`** | Once `make check` is green locally (LSan/TSan/`vlint`/DRIFT), run `countergreen` before the first push to catch weak assertions and aim for green-on-first-push CI. |
| Phase 5 · Release / Handoff | **`assertide`** | Verify that completion and release claims match fresh HEAD evidence (CI, DRIFT, Countergreen, `SHA256SUMS`) with no silent scope or authority escalation. |
| Cross-Wave Maintenance | `keelpin` · `riskweir` | `keelpin` for versioned dependency bumps / workaround retirement; `riskweir` for Phase 06 (`radoxv/ai`) evaluation/promotion gates. |

After Phase 3 review, commit the structure, docs, interfaces and contracts
locally before starting Phase 4. Keep that SHA as the Countergreen base:
`worktree_snapshot.py` needs a committed base to diff against the Phase 4
implementation. Start Phase 4 with a clean working tree; no push is needed.

## 3. Seamless Cross-Repo Sync (`industrial_plan/radoxv-ops.py`)

Never let GitHub settings, `vlint.toml`, `v_deps`, or org docs silently drift
across repositories. Run from `CONTROL`:

```sh
# 1. Inspect repo settings, rulesets, vlint rules, v_deps, org docs, and local error-code drift
python3 industrial_plan/radoxv-ops.py audit

# 2. Sync v-repo-template/vlint.toml directly from the installed vlint binary
python3 industrial_plan/radoxv-ops.py sync-vlint-template

# 3. Re-align GitHub repo settings (topics, discussions, allow_update_branch, allow_auto_merge, secret scanning, skip-changelog)
python3 industrial_plan/radoxv-ops.py harden-all --apply

# 4. Refresh v_deps and missing vlint rules in an existing repo (ready for a single chore PR)
python3 industrial_plan/radoxv-ops.py sync-repo <repo> --apply

# 5. Arm GitHub auto-merge on chore PRs, watch PR events (zero polling), and fast-forward clean local mains
gh pr merge <N> -R radoxv/<repo> --auto --squash --delete-branch
python3 industrial_plan/radoxv-ops.py watch-prs --timeout 30m
python3 industrial_plan/radoxv-ops.py sync-main

# 6. Inspect milestone events emitted by the Copilot CLI agentStop hook (awaiting_drift_approve, released)
python3 industrial_plan/radoxv-ops.py events

# 7. Scaffold a new repo and render its kickoff from live tags and the error-range registry
python3 industrial_plan/radoxv-ops.py scaffold <repo>
python3 industrial_plan/radoxv-ops.py render-kickoff <repo>
```

### Shared CI and Tagged Releases

Pin both reusable workflows to the **same immutable 40-character commit SHA**
pointed to by the `.github` release tag. Resolve the commit for `v1.0.0` with
`git ls-remote https://github.com/radoxv/.github.git 'refs/tags/v1.0.0^{}'`.
Upgrade both pins and version comments together; never use `@main` or mix
the current pin with a stale SHA.

In the caller's `.github/workflows/ci.yml`, use
`radoxv/.github/.github/workflows/v-library-ci.yml@<SHA> # v1.0.0` at the
job level. With `v_deps` set, CI caches `~/.vmodules` by runner OS, the
dependency list, and `.v-version` on Linux and Windows; an exact hit skips
dependency clones. Linux quality runs `drift check .drift` with the cached,
checksum-verified CLI pinned in `tools/drift/cli-version` when both that
file and `.drift/config.toml` exist. Set `run_drift_check: false` to opt out.
This validates contract syntax and schema; it does not replace the DRIFT gate
or owner approval.

In the caller's `.github/workflows/release.yml`, trigger the shared release
workflow on tag pushes and grant only the permissions it needs:

```yaml
name: Release
on:
  push:
    tags: ['v*.*.*']
jobs:
  release:
    permissions:
      contents: write
      id-token: write
      attestations: write
    uses: radoxv/.github/.github/workflows/v-library-release.yml@<SHA> # v1.0.0
```

Replace `<SHA>` with the same commit used by CI. The reusable workflow
accepts only `vX.Y.Z`, verifies version metadata and the matching changelog
section, packages from the tagged commit, checks `SHA256SUMS`, and generates
SLSA build provenance before publishing the GitHub Release. Reruns replace
assets on the existing release. Both `create_release` and `attest_provenance`
default to `true` and can be disabled independently.

### Event-Driven Hooks (3 Layers, Owner Gates Preserved)

- **GitHub Auto-Merge (server-side):** `harden-all` and `harden-github-repo.sh`
  enable `allow_auto_merge: true`. Auto-merge is opt-in per PR (`--auto`) and
  still strictly enforces `ci / ci-gate`; never arm it on unapproved contract
  or release PRs.
- **Event-Driven PR Watcher & Safe Local Sync (`watch-prs`, `sync-main`):**
  uses `gh event listen` (push-only, bounded timeout) to run `sync-main` and
  emit a Herdr toast on merge or CI failure. `sync-main` fails closed on dirty
  working trees and unmerged local branches.
- **Copilot CLI `agentStop` Milestone Hook (`~/.copilot/hooks/radoxv-wave.json`):**
  runs `industrial_plan/radoxv-hook.py` against `industrial_plan/radoxv-hooks.json`
  (mechanism/policy split), ignoring subagents, `CONTROL`, and non-`radoxv`
  directories. Logs state transitions to `.radoxv-events.jsonl` and triggers
  debounced Herdr toasts only on actionable owner milestones
  (`awaiting_drift_approve` and `released`).

## 4. End-of-Wave Retrospective (Run in `CONTROL` Before the Next Wave)

After both repos in a wave ship `v0.1.0`, complete this 4-step loop in order:

1. **Upstream V (`vlang/v`):** review compiler/`vlib`/Windows hazards surfaced
   in the wave and follow [`docs/upstream-v.md`](upstream-v.md) (duplicate
   search, minimal LSan/C repro, issue or surgical PR as `rad-ox`).
2. **Upstream `vlint` & `plumbline`:** file or implement high-signal static
   rules in `rad-ox/vlint` and workflow fixes in `drift`/`countergreen`/`assertide`
   from workspace `PLUMBLINE`.
3. **Template, Kickoff & Org Sync:** run `sync-vlint-template`, update
   `docs/kickoff-template.md` in place with any new pitfall, update
   `radoxv/.github/profile/README.md`, and run `radoxv-ops.py audit` (plus
   `harden-all --apply` / `sync-repo` PRs where needed).
4. **Natural Downstream Evolutions:** check whether the new wave exposed a
   genuine gap or duplicated helper in a lower layer (`base`, `memory`,
   `kernels`, `collections`, `codec`, `tasks`, `storage`). If yes, land a
   focused `v0.X.1` improvement before downstream repos copy the workaround;
   otherwise launch the next wave.
