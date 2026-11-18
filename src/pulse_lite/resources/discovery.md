# Discovery
Version: 2.0-plan. Read with the bootstrap.
URI: pulse-lite://protocol/discovery@2.0-plan

Use `pulse_discovery_save` to record an Ideation: the problem, proposed approach and bounded scope. Use the same tool for Refinement when extra investigation is useful. Refinement is optional; link it to its existing Ideation. A direct Spec may also be created when intent is already clear.

Use `pulse_message_post` for a real unanswered question or a concise finding. An answer names an existing question in the same subject and project. The same agent may ask and answer its own question; no different author, role or human is required. Do not add ceremonial questions when the task already contains the answer.

Investigate existing code through the harness. Put a concise source-backed finding in a Knowledge resource with file/symbol references when it will help later work. A text report records what was inspected; it is not authenticated execution evidence. No separate delivery Card is needed just to describe an investigation.

Use `pulse_knowledge_search` when prior decisions or project knowledge can resolve the question. Explicit user requirements and active project rules must still be present in context even when search finds no match.

Record the chosen scope and create the Spec with `pulse_spec_save`, keeping its source relationship. Use `pulse_transition` evaluate for draft→evaluate when the version is ready for assessment. In evaluate, material content is frozen; revise returns it to draft before material edits. Presentation metadata and messages may continue. The same agent may assess and complete evaluate→done. Cancelled and a separate archive flag remain available. These states do not introduce reviewer roles or human approval.
