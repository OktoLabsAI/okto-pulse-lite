"""Lazy public facade for repository contracts and architecture gates."""

from __future__ import annotations

import importlib

_LAZY_EXPORTS: dict[str, str] = {
    # Pure contracts.
    "BoardRepository": "core.repositories.interfaces",
    "IdeationRepository": "core.repositories.interfaces",
    "SpecRepository": "core.repositories.interfaces",
    "RepositoryCatalog": "core.repositories.interfaces",
    "ConsistentReadContractError": "core.repositories.interfaces",
    "PulseUnitOfWork": "core.repositories.interfaces",
    "UnitOfWorkFactory": "core.repositories.interfaces",
    # Resource-gate contracts.
    "ENTITY_TYPES": "core.services.resource_gate_contracts",
    "RESOURCE_TYPES": "core.services.resource_gate_contracts",
    "SOURCE_CHANNELS": "core.services.resource_gate_contracts",
    "EntityType": "core.services.resource_gate_contracts",
    "ResourceGateError": "core.services.resource_gate_contracts",
    "ResourceGateJustificationRequired": "core.services.resource_gate_contracts",
    "ResourceGateNotFound": "core.services.resource_gate_contracts",
    "ResourceGateViolation": "core.services.resource_gate_contracts",
    "ResourceState": "core.services.resource_gate_contracts",
    "ResourceType": "core.services.resource_gate_contracts",
    "SourceChannel": "core.services.resource_gate_contracts",
    # Debt and gates.
    "ORM_BASE_CLASS_BASELINE": "core.repositories.debt",
    "ORM_RETURN_DEBT": "core.repositories.debt",
    "OrmReturnDebt": "core.repositories.debt",
    "TransitionalDebt": "core.repositories.debt",
    "is_orm_return_excepted": "core.repositories.debt",
    "run_relational_boundary_gate": "core.repositories.relational_boundary_gate",
    "relational_baseline_report": "core.repositories.relational_boundary_gate",
    "relational_coverage_counts": "core.repositories.relational_boundary_gate",
    "relational_coverage_drift": "core.repositories.relational_boundary_gate",
    "observe_relational_boundary_violations": "core.repositories.relational_boundary_gate",
    "RelationalBoundaryReport": "core.repositories.relational_boundary_gate",
    "RelationalViolation": "core.repositories.relational_boundary_gate",
    "RELATIONAL_BASELINE": "core.repositories.relational_boundary_gate",
    "RELATIONAL_BASELINE_R01B": "core.repositories.relational_boundary_gate",
    "RELATIONAL_COVERAGE_BASELINE": "core.repositories.relational_boundary_gate",
    "RELATIONAL_COVERAGE_SNAPSHOT_R01B": "core.repositories.relational_boundary_gate",
    "RELATIONAL_COVERAGE_SNAPSHOT_TERMINAL": "core.repositories.relational_boundary_gate",
    "METRIC_RELATIONAL_BOUNDARY_VIOLATIONS": "core.repositories.relational_boundary_gate",
}

__all__ = list(_LAZY_EXPORTS)


def __getattr__(name: str):
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module_name), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *_LAZY_EXPORTS})
