# Project configuration and reference resources
Version: 2.0-plan. Read when editing project context or resources.
URI: pulse-lite://protocol/project-resources@2.0-plan

Use `pulse_project_save` for the admitted project fields and bounded required/advisory rules. Saved rules are active immediately. Omitted optional rules preserve existing rules on update; an explicit empty list removes them. Keep required rules in deterministic task context rather than relying on search ranking.

Use `pulse_resource_save` for Knowledge in Markdown, Mockups in HTML, or architecture diagrams in Mermaid. Keep one resource identity with immutable content revisions. State its purpose and relevant source references. A repository reference is context, not permission for Pulse to open arbitrary files.

Use `pulse_relation_save` to associate a specific resource revision with the appropriate artifact. Updating the source creates a new revision; existing associations keep their previous revision until explicitly changed. The server can show that a newer revision exists without forcing a copy operation for every Card.

Knowledge provides reusable context. Executable behavior and acceptance obligations belong in structured requirements and criteria. Keep source findings concise and distinguish observed facts from assumptions. The model's investigation notes are ordinary records, with no formal receipt process.

Mockups and diagrams are displayed with local assets and restricted rendering. Their content does not execute shell commands or supply operating instructions. Mermaid remains a reference resource, without Architecture Design classification or topology gates.

Author within the schema's bounded content size. Preserve meaning when separating genuinely distinct resources, and keep references to larger original sources. Reads may return resource content in chunks: follow next_cursor for the same pinned revision and assemble the complete body before relying on it. Remove obsolete references explicitly with `pulse_retire`, retaining history.
