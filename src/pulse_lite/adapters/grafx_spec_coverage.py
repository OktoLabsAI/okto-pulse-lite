"""Read a closed Spec scope in one native transaction; no projection writes."""
from core.kg import cypher_templates as tpl
from core.ports.spec_coverage_query import (
    MAX_SPEC_COVERAGE_ITEMS, MAX_SPEC_COVERAGE_FACTS, SpecCoverageGraphFacts,
)
from pulse_lite.adapters.grafx_relationship_layout import PULSE_RELATIONSHIP_LAYOUT, resolve_relationship_table

NODE_TYPES = frozenset({'Entity', 'Bug', 'Requirement', 'Constraint', 'Criterion',
    'Decision', 'APIContract', 'TestScenario'})
RELATIONS = frozenset({'belongs_to', 'derives_from', 'tests', 'implements', 'supports'})
_SCAN_THRESHOLD = 16
_LOOKUP_BATCH_SIZE = 256


def _lookup_batches(property_ref, parameter, values):
    """Use indexed equality for small sets and bounded membership reads for larger sets."""
    if len(values) < _SCAN_THRESHOLD:
        for value in values:
            yield f'{property_ref} = ${parameter}', {parameter: value}, (value,)
        return
    for offset in range(0, len(values), _LOOKUP_BATCH_SIZE):
        batch = values[offset:offset + _LOOKUP_BATCH_SIZE]
        yield f'{property_ref} IN ${parameter}s', {parameter + 's': batch}, batch


def read_spec_coverage_graph(reader, scope):
    from pulse_lite.adapters.grafx_graph_store import _rows
    if len(scope.nodes) > 2 * MAX_SPEC_COVERAGE_ITEMS + 1 or len(scope.relations) > MAX_SPEC_COVERAGE_FACTS:
        raise ValueError('spec_coverage_graph_scope_bound')
    expected = set(scope.nodes)
    if len(expected) != len(scope.nodes) or any(kind not in NODE_TYPES for kind, _ in expected):
        raise ValueError('spec_coverage_graph_scope_invalid')
    by_id = {}
    observed = set()
    for kind in sorted({kind for kind, _ in expected}):
        refs = sorted(ref for typ, ref in expected if typ == kind)
        for predicate, parameters, batch in _lookup_batches('n.source_artifact_ref', 'ref', refs):
            # One more row than the number of permitted refs is enough to detect
            # ambiguity, including in a bounded batch.
            rows = _rows(reader.execute(f'MATCH (n:{kind}) WHERE {predicate} '
                "AND (n.superseded_by IS NULL OR n.superseded_by = '') "
                f'AND {tpl.active_read_filter_clause("n")} '
                'RETURN n.id, n.source_artifact_ref LIMIT $bound',
                {**parameters, 'bound': len(batch) + 1}))
            permitted_refs = set(batch)
            for identity, observed_ref in rows:
                key = (kind, observed_ref)
                if observed_ref not in permitted_refs or key in observed:
                    raise ValueError('spec_coverage_ambiguous_projection')
                observed.add(key)
                by_id[kind, identity] = key
    # Every native label comes from a closed vocabulary/layout resolver.
    # Include closed layouts even when the last source link has disappeared;
    # deriving branches only from expected edges would conceal stale relations.
    layouts = {(entry.from_type, entry.logical_type, entry.to_type)
        for entry in PULSE_RELATIONSHIP_LAYOUT.entries
        if entry.from_type in NODE_TYPES and entry.to_type in NODE_TYPES and entry.logical_type in RELATIONS}
    edges = set()
    remaining = MAX_SPEC_COVERAGE_FACTS
    truncated = False
    for source_type, relation, target_type in sorted(layouts):
        if source_type not in NODE_TYPES or target_type not in NODE_TYPES or relation not in RELATIONS:
            raise ValueError('spec_coverage_graph_layout_invalid')
        source_ids = sorted(identity for kind, identity in by_id if kind == source_type)
        target_ids = [identity for kind, identity in by_id if kind == target_type]
        if not source_ids or not target_ids:
            continue
        if not remaining:
            truncated = True
            break
        physical = resolve_relationship_table(relation, source_type, target_type)
        # Batches are ordered by source ID. Sorting only an overflowing batch
        # preserves the layout's global prefix without sorting small results.
        for predicate, parameters, _ in _lookup_batches('s.id', 'source', source_ids):
            lookup = (
                f'MATCH (s:{source_type})-[r:{physical}]->(t:{target_type}) '
                f'WHERE {predicate} AND t.id IN $targets '
                f'AND {tpl.active_read_filter_clause("s")} AND {tpl.active_read_filter_clause("t")} '
                'RETURN s.id, t.id, r.rule_id, r.layer, r.created_by '
            )
            params = {**parameters, 'targets': target_ids, 'bound': remaining + 1}
            rows = _rows(reader.execute(lookup + 'LIMIT $bound', params))
            if len(rows) > remaining:
                rows = _rows(reader.execute(
                    lookup + 'ORDER BY s.id, t.id, r.rule_id LIMIT $bound',
                    {**params, 'bound': remaining},
                )) if remaining else ()
                truncated = True
            remaining -= len(rows)
            for observed_source, target_id, rule, layer, author in rows:
                edges.add((*by_id[source_type, observed_source], relation, *by_id[target_type, target_id],
                    str(rule or 'unclassified'), str(layer or 'unknown'), str(author or 'unknown')))
            if truncated:
                break
            # At exactly zero, later anchors still get LIMIT 1: only an actual
            # extra row proves this layout was truncated, not an empty anchor.
    return SpecCoverageGraphFacts(tuple(sorted(observed)), tuple(sorted(edges)), truncated=truncated)
