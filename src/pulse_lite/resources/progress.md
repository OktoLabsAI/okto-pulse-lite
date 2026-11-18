# Implementation and validation progress
Version: 2.0-plan. Read when reporting or interpreting work.
URI: pulse-lite://protocol/progress@2.0-plan

Use `pulse_report_progress` to update named criteria and scenarios for one Card while its Spec is in_progress. Card start is not required before reporting, and reporting does not start it. Summary-only history is allowed in any active stage. This is a partial update: omitted items and empty arrays preserve current values. Read current IDs and Card revision before writing. Report only what was performed or observed.

Implementation states are not_started, in_progress and done. Validation states are not_run, passed, failed and blocked; stale is derived when a prior result no longer matches the current scope. Only done criteria and current passed scenarios count as complete. Neither input accepts a percentage.

Implementation is floor(100 × done criteria / applicable criteria). Validation is floor(100 × current passed scenarios / applicable scenarios). Each metric returns counts and status. Each criterion has at most one implementing Card. A Card's validation scope is the union of scenarios covering its criteria. Shared scenarios appear on each relevant Card but once in the Spec total. Spec totals include the entire active scope, including unassigned items; do not average Card percentages.

An active Bug with corrects may also report the explicitly linked original criteria and their scenarios. Its percentages still count only its own criteria/scenarios; unresolved original obligations are additional pending items and prevent Bug completion. The original owner's metrics and pending items remain visible. Reports bump the Bug, affected original Cards and Spec revisions. Creating a Bug or corrects link does not itself declare failure or reset previous results.

An active empty denominator is unknown, not 100%. Inactive work may be not applicable without being complete. Unowned criteria and missing criterion-to-scenario coverage remain structural pending items even if every existing scenario passed. Completion requires both metrics at 100% and no blocking pending item; Spec completion also requires its active Cards to be done. A progress report never changes lifecycle by itself. Cancelling a Card does not remove its active obligations from the Spec denominator.

A new result for an item replaces its current recorded state and retains simple history. A failed rerun replaces an earlier pass. Repeating the same report with the same optional request ID must not duplicate the event. Results remain attributed reports; automatic harness capture may enrich them but is not required.

Relevant content or scope edits invalidate affected current results and bump affected Card revisions. New work in an in_progress Spec keeps that state and preserves unrelated results. A real implementation-state change invalidates older linked validation; a repeated state or summary-only change does not. A report applies implementation changes before its validation results. A scenario may pass before implementation is complete, including test-first work: the two metrics are independent.

Code changes outside Pulse are not detected without a harness integration. Report rework or reset affected scenarios to not_run when such changes are known. Do not infer current validation from the absence of an observed edit.

Use `pulse_next` to see the remaining items and next action. It separates structural gaps, implementation work, failed/unrun validation and inactivity. There is no separate approval percentage or mandatory reviewer step.
