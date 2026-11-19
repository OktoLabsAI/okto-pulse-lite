# Specification

Keep requirements, acceptance criteria, scenarios and decisions structured.
Preserve IDs on edits. Add new work in its own entry and relate it to the
existing context. Use `pulse_spec_save` to create a Draft Spec or edit it
using its current revision. Supply the native snapshot when replacing a
scenario or mockup collection.

For example, use `pulse_requirement_save` to record an observability
requirement and `pulse_criterion_save` to add an observable outcome. Link a
scenario that exercises it. Use `pulse_next` to inspect missing links,
effective gates and pending checks. In `pulse_transition`, use `evaluate` to
enter review and `start` to begin execution after satisfying the Board gates.
