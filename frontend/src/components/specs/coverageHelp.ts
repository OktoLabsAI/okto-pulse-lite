/** Shared English Help for the Coverage screen and central application guide. */
export const coverageHelp = `
# Spec coverage

Coverage separates planning from delivery. **Planning coverage** measures links
between requirements, rules, scenarios and tasks. A linked task or scenario does
not prove that work was delivered or a check passed.

**Delivery status** shows the application's recorded task groups: Delivered,
In progress, Pending and Optional / Waived. **Implementation proof** counts
criteria recorded as implemented and **Verification proof** counts scenarios
with current accepted evidence. Both use the same recorded progress as the
board cards. Coverage is
informational; it does not approve the Spec or authorize completion. Open
**Validation** for the Spec validation result.

The requirement matrix uses the Task reports for each requirement's linked
criteria and scenarios. **Implemented · reported** means all required criteria
are recorded as done. **Verified** means the scenarios have current accepted
proof. The matrix shows the next action for outstanding work. Repository evidence
shows the separate assessment of repository records.
An unknown assessment is not zero or success. **Not applicable** means there is
no applicable work in that phase. Optional and waived work does not count as proof.

## Freshness and availability

Planning, delivery status, delivery assessment and graph observations have
independent freshness. **Updating** means a new calculation or read is pending.
**Previous data** remains visible only within the same authorized scope and is
not a current approval. **Unavailable** means the current facts could not be
confirmed. Refresh the Spec to check again.

Open **Technical diagnostics** in Planning coverage to read graph details.
If the read fails, retry there. Missing graph observations do not mean missing
implementation. A changed source needs a new observation and a permission
failure removes the affected data.
Changing the Board, Spec, edition or access scope clears old observations.

Selecting a Board prepares its existing graph for reading. If graph information
is unavailable, you can still use the Board's planning and delivery views.
Use **Refresh board** to try preparation again. The Spec modal's **Refresh**
reads the current facts; it does not initialize or repair graph storage.

## Details and refresh

Select a summary card to open its own view. **Planning coverage** shows link
coverage and graph observations. **Implementation proof** shows the recorded
criteria, the requirement matrix and repository evidence. **Verification proof**
shows scenario results and their accepted evidence. Select **Back to Coverage**
to return to the summary.

The **Refresh** button in the Spec modal refreshes the current view and restarts
pagination. Open Technical diagnostics to read the graph. Refresh also reloads
the graph while diagnostics are open. Pages from different sources or
assessment generations are never combined.

## Human updates and receipts

People describe their work in a task's Delivery screen. The application creates
the submission receipt automatically. People do not enter receipt IDs or arrange
technical proof. A human submission records a declaration; the responsible agent
still supplies implementation evidence and verified results. Authorized humans
can use **Change task requirements** to choose Required, Optional or Waived,
with an optional note. That decision does not create delivery proof.
`;
