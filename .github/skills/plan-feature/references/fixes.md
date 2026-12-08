# Fixes (bug, regression, incident)

Apply these on top of the procedure, at either plan size. The Fix details go in the spec (full plan) or in the plan itself (lightweight plan). Add an AC for the corrected behaviour, and an AC for repaired data if any.

## F1. Confirm the root cause (during P2, before any design)

- Reproduce the bug by running the app, tests, or scripts and reading logs. Record the exact steps, inputs, environment, and observed output.
- Trace it to the cause: file(s), function(s), and the faulty logic or assumption, with evidence (command output, log line, code reference).
- Mark the cause **confirmed** or **unconfirmed** in the Fix details.
- If unconfirmed (cannot reproduce, or it needs instrumentation or data you cannot reach): write a **diagnosis-only plan**. Its tasks (Type: diagnosis) add the logging, repro script, or test needed, and end with a `ROOT CAUSE:` entry and its evidence in the Progress log. It has no integration task. Write the fix tasks afterwards, when re-invoked (P8).
- MUST NOT write fix tasks against a guess.

## F2. Find every occurrence (during P2)

- Search the repo for the same fault: other callers of the faulty code, copies of the same logic, the same wrong assumption elsewhere.
- List every occurrence in the Fix details. Each one is fixed by a task or logged as `TD-###` with the reason it is deferred.

## F3. Assess and repair damage already done (during P5)

- State what the bug has already affected: records or files written wrongly, users affected, time window, downstream systems. If nothing persists, write "No persistent damage" and why.
- If data is affected, design the repair: an idempotent script or migration with a dry-run mode, a query that verifies the result, and a rollback. Add an AC for the repaired state.
- Implementer tasks build and dry-run the repair only. Running it against real data is a **human-only step**: list it in the plan's Human-only steps and in the P7 message, with the exact command, the dry-run evidence to check first, and the rollback.

## F4. Prevent recurrence (during P5)

- State why existing tests, lints, and review did not catch the bug.
- The plan MUST include:
  - a regression test that fails before the fix and passes after, at the lowest level that reproduces the bug;
  - a mechanical guard against the whole class of bug where feasible (lint rule with a remediation message, structural test, stricter type or schema);
  - a doc update (`core-beliefs.md` or the relevant doc) if the cause was an unwritten rule.

## Fix details template

```markdown
## Fix details
- Repro steps: 1. ... 2. ...   Environment: <...>
- Expected: <...>   Actual: <...>
- Root cause: confirmed | unconfirmed — `<file>:<function>` — <faulty logic or assumption>
- Evidence: <command output / log line / code reference>
- Other occurrences: `<path>` → fixed by T-0X | TD-###   (or: none found; searched for `<pattern>`)
- Damage already done: <what, how many, time window>   (or: No persistent damage — <reason>)
- Why it escaped: <missing test / missing lint / unwritten rule>
```

## Extra self-review check (P6)

- [ ] Root cause confirmed with evidence (or the plan is diagnosis-only); every occurrence fixed or logged; damage assessed and repair planned; regression test and guard tasks present.
