# Reporting upstream V bugs

Use this workflow for V compiler and `vlib` bugs found in `radoxv/*` or while developing `vlint`.

## Search before filing

Always search both open and closed issues **and** PRs in [`vlang/v`](https://github.com/vlang/v).
Search separately by compiler pass or symbol, allocator name, `vlib` function, and symptom.
Read linked fixes and closure reasons; a matching symptom is not proof of a matching cause.

- **Same root cause, open issue:** comment with new evidence, such as a minimal repro
  showing a new transitive caller. Don't open a duplicate.
- **Distinct root cause or fix surface:** open a separate issue and cross-link related issues
  and PRs. If a closed fix appears to have regressed, verify the regression on `master`
  and link the original fix when reporting it.

## Build the evidence

1. Reduce the repro to one copy-pasteable `.v` file (or one tiny header plus `.v` file
   for C interop), with zero external dependencies. Include a paired `-d control` run
   or another baseline that isolates the trigger when applicable.
2. Record the exact commands and exit status. For a Linux manual-memory repro, for example:

   ```sh
   export V_C_ERROR_BUG_REPORT_DISABLED=1
   v doctor
   v -nocache -gc none -cc gcc -cflags "-O0 -g -fsanitize=address,leak,undefined" run repro.v
   v -nocache -gc none -cc gcc -cflags "-O0 -g -fsanitize=address,leak,undefined" -d control run repro.v
   v -nocache -gc none -cc gcc -cflags "-O0 -g -fsanitize=address,leak,undefined" -o repro.c repro.v
   ```

   Use the flags that expose the defect and include relevant sanitizer environment settings.
   For Linux GCC ThreadSanitizer repros under `-gc none`, disable ASLR and pass explicit `TSAN_OPTIONS` (mirroring `allocator_may_return_null=1` when the repro exercises intentional OOM bounds):

   ```sh
   v -nocache -gc none -cc gcc -cflags "-O1 -g -fno-omit-frame-pointer -fsanitize=thread" -o repro_tsan repro.v
   TSAN_OPTIONS=halt_on_error=1:second_deadlock_stack=1 setarch "$(uname -m)" -R ./repro_tsan
   ```
3. Quote the exact diagnostic (LSan, ASan, UBSan, or compiler) and the decisive lines
   of generated C, not a full C dump. If no relevant C is emitted, say so.
   Strip personal paths from diagnostics, snippets, and `v doctor` output.
4. Run on the affected project's pinned V release and capture `v doctor`. Check a separate
   checkout of `vlang/v` `master` without changing the project's pin. Record the exact
   release and `master` commit IDs and the result for each. Say explicitly whether the
   `master` repro was executed or the issue was checked by source or generated-C
   inspection only. Don't report inspection as a runtime reproduction.

## Draft the issue

Name the failing contract or measured byte count in the title. Use a concrete,
restrained tone and one defect per report. Follow the [V bug form](https://github.com/vlang/v/issues/new?template=bug-report.yml).
Use these headings in the draft; if the form has no **Root Cause** field, put that
section in **Additional Information/Context**. Include the voting note below unless
the form adds it automatically.

### Describe the bug

State the failing contract, affected function or compiler pass, and trigger.

### Reproduction Steps

Include the full minimal source, commands, and control.

### Expected Behavior

State the contract and what the control shows, if applicable.

### Current Behavior

Report actual output or byte counts, with the exact sanitized diagnostic.

### Root Cause

Identify the decisive source or generated-C lines. Label unconfirmed explanations
as hypotheses.

### Possible Solution

Describe a bounded fix if supported by the evidence. Label a downstream workaround
as such and explain what it does not fix.

### V version

List the pinned release and `master` commit, the results, and how each was checked.

### Environment details

Include sanitized `v doctor` output and relevant OS, architecture, C compiler, GC,
and sanitizer details.

> [!NOTE]
> You can use the 👍 reaction to increase the issue's priority for developers.
>
> Please note that only the 👍 reaction to the issue itself counts as a vote.
> Other reactions and those to comments will not be taken into account.

## Submit only a verified fix

- Submit a PR from your fork of `vlang/v` only for a small, self-contained fix that preserves
  documented API contracts (for example, idempotent `close()`). Provide a regression
  test or a decisive before/after generated-C excerpt backed by CI.
- Use `Fixes #<N>` only if the PR resolves the entire issue. Use `Part of #<N>` for a
  partial fix; state what remains open.
- Don't submit speculative compiler-pass changes. Agree with upstream on the soundness
  boundaries and negative tests first, including cases the pass must not change.

## Git and GitHub hygiene

- Get maintainer authorization before posting externally, including issues, comments,
  and PRs. Use private reporting for suspected vulnerabilities.
- Check `gh auth status` and your Git author/committer identity before posting or
  pushing; avoid unrelated personal accounts or unintended trailers.
- Set `V_C_ERROR_BUG_REPORT_DISABLED=1` before invoking V so failing C builds do
  not upload repro snippets.

## Close the loop in `vlint`

Once the upstream issue exists, record whether a rule is warranted and why.
If a rule can prove the affected pattern statically, use `compiler_bug` or `vlib_bug`
as appropriate, set an exact `v_version` gate covering the confirmed affected
versions, and set `upstream_issue` to the full upstream issue URL. Verify the gate
against affected and unaffected versions and revisit it when the fix ships.
Use `code_invariant` for a general rule that holds independently of the upstream bug.
If static analysis cannot prove the trigger, don't add a noisy heuristic.
