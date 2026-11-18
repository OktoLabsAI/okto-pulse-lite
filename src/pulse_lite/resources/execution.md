# Card execution
Version: 2.0-plan. Read with the bootstrap.
URI: pulse-lite://protocol/execution@2.0-plan

Use `pulse_next` for the Card and read its objective, assigned criteria, scenarios, dependencies and project constraints. A corrective Bug also includes original criteria named by its corrects links. Resolve missing specification before guessing intent. Use `pulse_message_post` for a concrete ambiguity; the same agent may answer its own question after investigation.

With the Spec in_progress, implement through the coding harness. Card start through `pulse_transition` reflects workflow but is not a prerequisite for reporting item results; start and item reports require the Spec in_progress. The same agent may implement and validate. If a dependency or environment issue stops work, record the blocker; do not mark unperformed work done.

Report a coherent result with `pulse_report_progress`. List only criteria whose implementation state changed and scenarios whose validation result changed. An active corrective Bug may report its own criteria and the original criteria explicitly linked through corrects, without transferring ownership. Omitted items retain their state. The server attributes and timestamps the report and recalculates guidance. Read the progress guide for exact meanings.

Run the planned checks through the available harness. Record failed and blocked outcomes as such; executing a check is not the same as passing it. A summary, changed-file list or Card lifecycle change does not imply every criterion is implemented or every scenario passed.

After relevant implementation changes, reset affected validation results according to the progress contract. When the affected scope is uncertain, reset the Card's applicable validation conservatively and rerun the needed checks. This is ordinary state tracking, without a receipt-management step.

Use the guide returned by the report; an immediate duplicate `pulse_next` call is unnecessary. A done Card with missing work may direct you to an active corrective Bug instead of reopening the historical Card. Validation-only work for a new Scenario may use the done Card while its Spec is in_progress; material work without a corrective Bug requires reopen. Archived or cancelled work remains inactive until explicitly restored or reopened.
