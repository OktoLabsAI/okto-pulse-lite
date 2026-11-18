# Knowledge retrieval and semantic proposals
Version: 2.0-plan. Load when prior knowledge or relationships matter.
URI: pulse-lite://protocol/knowledge@2.0-plan

Use `pulse_knowledge_search` for relevant project decisions, requirements and Knowledge resources. Results are bounded candidates with source references and layer information. Read the source when the returned excerpt is insufficient. A partial or empty search is not a complete inventory of obligations.

Working holds current work in progress. Completing a Spec creates the Canonical snapshot of that completed revision. Reopening it creates current Working knowledge while the previous Canonical revision remains explicitly labeled. Canonical is a publication state, not a certificate of correctness. Normal edits and lifecycle transitions drive these projections deterministically. Agents do not operate graph-write primitives or consolidation sessions.

Use `pulse_knowledge_propose` for supported impact, contradiction or supersedence proposals. Include the exact source and target and a concise rationale. A proposal is informational until disposition; it does not block Spec or Card progress.

Use `pulse_transition` with apply or dismiss for a proposal when the caller chooses its disposition. Application updates only the declared semantic relationship. It does not rewrite the underlying requirements, silently change delivery scope or erase history. Modify affected entities explicitly through their ordinary tools.

Read project rules and explicit dependencies from the task context even when using retrieval. The initial implementation uses SQLite nodes, edges and local full-text search for the knowledge layers. Grafx or embedding adapters are optional later extensions. Their availability never gates ordinary work. `pulse_next` and progress read the relational domain directly; use local search when an optional adapter is unavailable.
