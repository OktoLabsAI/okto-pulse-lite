"""Pin the pulse_transition contract pair against the serve-time projection.

The MCP host advertises the public projection of the accepted pulse_transition
input schema and validates with the fuller accepted schema, so cached clients
keep working with retired inputs. The committed contracts must therefore stay
in sync: the public input contract is exactly the projection of the accepted
contract, and the accepted contract still accepts the retired inputs.
"""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from pulse_lite.adapters.lite_mcp_host import _public_transition_input

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts" / "migration"


def _contract(name: str) -> dict:
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


def test_public_input_contract_is_the_projection_of_the_accepted_contract():
    accepted = _contract("pulse_transition.accepted.schema.json")
    public = _contract("pulse_transition.input.schema.json")
    assert _public_transition_input(accepted) == public


def test_pulse_transition_contracts_are_valid_draft_schemas():
    Draft202012Validator.check_schema(_contract("pulse_transition.accepted.schema.json"))
    Draft202012Validator.check_schema(_contract("pulse_transition.input.schema.json"))


def test_public_input_contract_hides_the_retired_inputs():
    public = json.dumps(_contract("pulse_transition.input.schema.json"))
    for retired in ("spec_validation", "submit_evaluation", "delete_evaluation"):
        assert f'"{retired}"' not in public


def test_accepted_input_contract_keeps_cached_clients_working():
    accepted = _contract("pulse_transition.accepted.schema.json")
    constants = {
        branch["properties"]["action"].get("const")
        for branch in accepted["oneOf"]
        if "const" in branch["properties"]["action"]
    }
    assert {"submit_evaluation", "delete_evaluation"} <= constants
    spec = next(
        branch for branch in accepted["oneOf"] if "spec_validation" in branch["properties"]
    )
    assert {"approve", "evaluate"} <= set(spec["properties"]["action"]["enum"])