# Recovery and resumption
Version: 2.0-plan. Load after a conflict, uncertain response or interruption.
URI: pulse-lite://protocol/recovery@2.0-plan

On resumption, use `pulse_next` for the current Spec or Card. Read the latest context and recent progress when needed. Work from the current recorded items, not from an old percentage or remembered workflow status.

An update conflict means the entity revision changed. Read the current record, reconcile the intended change and submit it with the new expected_revision. A revision value in an error is diagnostic; do not blindly overwrite newer content. Keep the coherent report or edit atomic.

For an uncertain write response, reuse the original request_id and identical payload when one was supplied. Otherwise inspect current state/history before deciding to repeat the operation. Repeating an identical keyed request returns its original result; using its key for a different payload is an error. This is basic duplicate protection, not an evidence receipt workflow.

Failed or blocked validation remains visible and contributes zero completed scenarios. Correct the cause and report the new result for that scenario. Do not change scope merely to make the percentage increase. Retiring an obligation changes the denominator and must be an explicit recorded edit.

Cancelled or archived work is inactive, with recorded progress retained. Restore or reopen explicitly before continuing. In evaluate, use revise for material edits; this is an ordinary lifecycle action, not reviewer authorization. A done Card may route missing work to a linked active Bug; follow the guide before reopening it. If required scope cannot be read, preserve unknown rather than asserting completion.

Read the actual returned error and supported next action. Do not retry indefinitely, rebuild optional graph storage or provision infrastructure to resolve ordinary work. Report the concrete failure if the available tools cannot resolve it.
