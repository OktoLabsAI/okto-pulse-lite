"""Maintenance CLI retirement removes exclusive code, preserving historical reads."""

import importlib.util

import pytest

from core.application import kg_operations
from core.application.boundary.public_contract_manifest import (
    is_public_core_contract,
)


def test_dedup_maintenance_module_and_cli_export_wrapper_are_absent():
    assert importlib.util.find_spec("core.kg.dedup_migration") is None
    assert not hasattr(kg_operations, "export_board_jsonld")


def test_retired_dedup_is_not_a_public_adapter_contract():
    assert not is_public_core_contract("core.kg.dedup_migration")


@pytest.mark.parametrize("module", [
    "core.ports.kg_curation_proposals",
    "core.application.spec_materialization",
    "core.domain.spec_materialization",
    "core.ports.spec_materialization",
])
def test_exclusive_retired_maintenance_modules_are_absent(module):
    assert importlib.util.find_spec(module) is None
