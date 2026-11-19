# Progress

Report implementation and validation independently. A completed criterion
counts toward implementation. A current passed scenario counts toward
validation. Failed, blocked, stale and unrun scenarios stay pending. A
shared scenario counts once in the Spec, even when several Cards link to it.
A scope change can change either denominator while preserving prior results.

Use `pulse_report_progress` with the expected revision, request ID and
explicit criterion or scenario results. Reuse the request ID for retries of
the same payload. Read the returned snapshot to check blocking items
before changing lifecycle state.
