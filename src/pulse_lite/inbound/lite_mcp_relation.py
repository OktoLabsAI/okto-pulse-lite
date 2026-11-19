"""Translate a Lite graph edge into its native operational relation."""

from hashlib import sha256

from core.application.use_cases.base import ActorContext
from core.application.use_cases.spec_dependencies import (
    AddSpecDependencyCommand,
    AddSpecDependencyUseCase,
    RemoveSpecDependencyCommand,
    RemoveSpecDependencyUseCase,
)
from core.repositories import PulseUnitOfWork
from pulse_lite.inbound.lite_mcp_corrections import save_correction


class UnsupportedRelation(ValueError):
    """This combination of relation and endpoints has no Lite mutation binding."""


async def save_relation(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    source = arguments["source"]
    target = arguments["target"]
    operation = arguments["operation"]
    if arguments["relation_type"] == "corrects":
        return await save_correction(arguments, actor, uow)
    if arguments["relation_type"] != "precedes" or source["type"] != "spec" or target["type"] != "spec":
        raise UnsupportedRelation("relation_binding_unavailable")

    # The public edge points from prerequisite to dependent. The native
    # command is addressed to the dependent Spec, whose version it advances.
    request_id = sha256(arguments["request_id"].encode("utf-8")).hexdigest()
    scope = {
        "board_id": arguments["board_id"],
        "spec_id": target["id"],
        "target_spec_id": source["id"],
        "expected_spec_version": int(arguments["expected_revision"]),
        "expected_spec_edition": int(arguments["expected_edition"]),
        "idempotency_key": f"lite-relation:{request_id}",
    }
    await uow.begin_write()
    if operation == "add":
        result = await AddSpecDependencyUseCase().execute(
            AddSpecDependencyCommand(**scope), actor=actor, uow=uow, commit_changes=False,
        )
    else:
        command = RemoveSpecDependencyCommand(**scope, dependency_id=None, reason=arguments["reason"])
        result = await RemoveSpecDependencyUseCase().execute(command, actor=actor, uow=uow, commit_changes=False)
    return {
        "relation": {
            "id": result.receipt.dependency.id,
            "source": source,
            "target": target,
            "type": "precedes",
            "operation": operation,
        },
        "revision": result.receipt.source_spec.version,
        "graph_impacts": [source, target],
    }
