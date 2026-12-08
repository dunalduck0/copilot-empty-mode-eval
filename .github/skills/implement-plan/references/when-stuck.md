# When stuck: fix the harness, not the effort

Trigger: the same check has failed 2 times in a row after two different fixes. An attempt is a distinct hypothesis, not a retry. Do this before a third attempt.

1. Classify the cause:
   - *Missing information*: a schema, API shape, or convention is not documented.
   - *Cannot observe*: no logs, no repro script, no view of the UI state.
   - *No fast feedback*: no test isolates the problem, or the loop is too slow.
   - *Unclear rule*: a convention is unwritten or unenforced.
2. Add the missing capability if it fits within the files you may touch (a focused test, a fixture, a repro script, a log statement). Retry using it.
3. If it needs files you may not touch (docs, shared scripts, lint config): log `BLOCKER: harness gap — <type>: <what is missing, proposed addition>`.
4. After 2 more failed attempts, stop the task: log `BLOCKER:` with what you tried, the evidence (commands and output excerpts), and your best hypothesis. Move to the next unblocked task.
