# Specification and work decomposition
Version: 2.0-plan. Read with the bootstrap.
URI: pulse-lite://protocol/specification@2.0-plan

Create or update the Spec's purpose, scope and exclusions with `pulse_spec_save`. Use `pulse_next` while drafting to identify missing requirements, criteria, scenarios or allocations. Structural completeness and recorded delivery progress are separate facts.

Write each requirement with `pulse_requirement_save`, each acceptance criterion with `pulse_criterion_save`, and each scenario with `pulse_scenario_save`. A scenario states the conditions, action, observable outcome and verification method, and identifies its covered criterion_ids. Stable IDs allow the server to identify exactly what remains.

Use `pulse_decision_save` for a choice, rationale and alternatives. Express implementable or verifiable behavior as requirements and criteria. A decision is explanatory project knowledge; it does not have a separate verification or approval workflow.

Create bounded Tasks or Bugs with `pulse_card_save`. Assign each criterion to at most one implementing Card with `pulse_relation_save`. Every active criterion needs an owner and scenario coverage. Scenarios belong to the Spec and may cover criteria from several Cards; Card validation scope is derived from those links. Keep dependencies explicit and acyclic. There is no Test Card or separate validation-assignment relationship. A planned relation does not record execution.

Add Tasks, Bugs or Scenarios to an in_progress Spec without changing its lifecycle or resetting unrelated work. New criteria/scenarios enter the appropriate denominator; existing results change only when their meaning or coverage is affected. A Bug has its own correction criterion through implements. When an original criterion is known, an optional corrects relation links Bug→original Criterion in the same Spec, preserving its original owner. A scenario may cover both criteria.

Reference applicable KBs, Mockups and Mermaid diagrams by immutable resource revision. Put mandatory behavior in requirements rather than only in a visual or free-form note. Read the project-resources guide when creating or updating those artifacts.

Use `pulse_transition` evaluate for Spec draft→evaluate. Material content, including its structured tree, is frozen in evaluate; revise returns to draft for material edits, while presentation metadata and messages remain editable. Start moves evaluate→in_progress; complete moves in_progress→done when both metrics are 100% and no blocking work remains, including active Cards not done. Cancelled remains available. The same agent may assess, start, implement and validate. Card states remain not_started, in_progress, blocked, done and cancelled, without evaluate. Archive is a separate flag. Use reopen before a direct material change to a done Spec/Card; follow the guide's active corrective Bug when one covers the missing work.
