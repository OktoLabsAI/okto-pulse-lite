# Specification

Keep requirements, acceptance criteria, scenarios and decisions structured.
Preserve IDs on edits. Add new work in its own entry and relate it to the
existing context. Read the effective Board policies and current Spec
revision before modifying an evaluated or active Spec.

For example, use `pulse_requirement_save` to record an observability
requirement and `pulse_criterion_save` to add an observable outcome. Link a
scenario that exercises it. Use `pulse_next` to inspect missing links,
effective gates and pending checks. In `pulse_transition`, use `evaluate` to
enter review and `start` to begin execution after satisfying the Board gates.
