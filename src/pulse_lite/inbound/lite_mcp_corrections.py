"""Govern explicit corrective work without rewriting the native Bug origin."""

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.mutation_permissions import card_requirement, entity_state
from core.domain.delivery_inventory import delivery_digest
from pulse_lite.adapters.sqlalchemy_lite_progress import CORRECTION_RECEIPT, LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET


async def _load_card(ref: dict, board_id: str, uow: CommunityUnitOfWork):
    card = await uow.services.cards.get_card(ref["id"])
    if card is None or card.board_id != board_id:
        raise EntityNotFoundError("card", ref["id"])
    if ref["type"] != "card" and CARD_TYPE_BY_TARGET[ref["type"]] != card.card_type.value:
        raise EntityNotFoundError("card", ref["id"])
    return card


def _validate_adoption(scope, progress, links, *, bug_id, origin_id, criterion_ids, scenario_ids):
    if not {bug_id, origin_id} <= scope.card_ids:
        raise LiteToolError("POLICY_BLOCKED", "corrective_scope_inactive", "Use active Cards to assign corrective work.")
    if not any(item.card_ids == {bug_id} for item in scope.criteria.values()):
        raise LiteToolError("POLICY_BLOCKED", "bug_criterion_required", "Author an implementation criterion for the Bug.")
    taken = {
        identity for link in links for identity in link.criterion_ids
        if (item := scope.criteria.get(identity)) and item.card_ids == {link.origin_id}
    }
    statuses = {(item.kind, item.id): item.status for item in progress.items}
    for identity in criterion_ids:
        item = scope.criteria.get(identity)
        if item is None or item.card_ids != {origin_id}:
            raise EntityNotFoundError("criterion", identity)
        if identity in taken:
            raise LiteMutationConflict("criterion_already_adopted")
        if statuses.get(("criterion", identity)) == "done":
            raise LiteToolError("POLICY_BLOCKED", "corrective_item_completed", "Assign only pending work to a corrective Bug.")
    for identity in scenario_ids:
        item = scope.scenarios.get(identity)
        if item is None or origin_id not in item.card_ids:
            raise EntityNotFoundError("scenario", identity)
        if statuses.get(("scenario", identity)) == "passed":
            raise LiteToolError("POLICY_BLOCKED", "corrective_item_completed", "Assign only pending work to a corrective Bug.")


async def save_correction(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    board_id, source, target = arguments["board_id"], arguments["source"], arguments["target"]
    operation = arguments["operation"]
    await uow.begin_write()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    bug = await _load_card(source, board_id, uow)
    bug_state = entity_state(bug)
    await require_all(
        actor, card_requirement("card.entity.manage_dependencies", state=bug_state),
        card_requirement("card.entity.read", state=bug_state), uow=uow, board_id=board_id,
    )
    origin = await _load_card(target, board_id, uow)
    await require_all(actor, card_requirement("card.entity.read", state=entity_state(origin)), uow=uow, board_id=board_id)
    if bug.id == origin.id or bug.origin_task_id != origin.id or bug.spec_id is None or bug.spec_id != origin.spec_id:
        raise LiteToolError("VALIDATION_ERROR", "corrective_origin_mismatch", "Use the Bug's original Card in its Spec.")
    spec = await uow.services.specs.get_spec(bug.spec_id)
    if spec is None or spec.board_id != board_id:
        raise EntityNotFoundError("spec", bug.spec_id)
    await require_all(actor, PermissionRequirement("spec.entity.read", entity="spec", state=entity_state(spec)),
                      uow=uow, board_id=board_id)

    expected = int(arguments["expected_revision"])
    store = uow.lite_progress
    criterion_ids = arguments.get("criterion_ids", [])
    scenario_ids = arguments.get("scenario_ids", [])
    if operation == "remove" or criterion_ids or scenario_ids:
        await require_all(actor, card_requirement("card.entity.manage_dependencies", state=entity_state(origin)),
                          uow=uow, board_id=board_id)
    key = {
        "actor": actor, "board_id": board_id, "operation": CORRECTION_RECEIPT,
        "request_id": arguments["request_id"],
        "request_digest": delivery_digest({**arguments, "expected_revision": expected}),
    }
    replay = await store.recall(**key)
    if replay is not None:
        return replay
    for card in (bug, origin):
        if card.archived:
            raise EntityNotFoundError("card", card.id)
    if spec.archived:
        raise EntityNotFoundError("spec", spec.id)
    if await store.card_revision(board_id=board_id, card_id=bug.id) != expected:
        raise LiteMutationConflict("card_revision_changed")
    links = await store.corrective_links(board_id=board_id, spec_id=spec.id)
    link = next((row for row in links if row.bug_id == bug.id and row.origin_id == origin.id), None)
    if operation == "add":
        if link is not None:
            raise LiteMutationConflict("corrective_link_exists")
        if bug_state == "cancelled" or entity_state(origin) == "cancelled":
            raise LiteToolError("POLICY_BLOCKED", "corrective_scope_inactive", "Use active Cards for corrective work.")
        if criterion_ids or scenario_ids:
            if bug_state == "done" or entity_state(spec) != "in_progress":
                raise LiteToolError("POLICY_BLOCKED", "corrective_scope_inactive", "Assign pending work to an active Bug in a Spec in progress.")
            scope = await store.authored_scope(board_id=board_id, spec_id=spec.id, include_corrections=False)
            if scope is None:
                raise EntityNotFoundError("spec", spec.id)
            progress = await store.project(scope, board_id=board_id, spec_id=spec.id)
            _validate_adoption(scope, progress, links, bug_id=bug.id, origin_id=origin.id,
                               criterion_ids=criterion_ids, scenario_ids=scenario_ids)
        link = store.add_corrective_link(
            actor=actor, board_id=board_id, spec_id=spec.id, bug_id=bug.id, origin_id=origin.id,
            criterion_ids=criterion_ids, scenario_ids=scenario_ids,
        )
    else:
        if link is None:
            raise EntityNotFoundError("corrective_link", bug.id)
        if link.criterion_ids:
            scope = await store.authored_scope(board_id=board_id, spec_id=spec.id)
            if scope is None:
                raise EntityNotFoundError("spec", spec.id)
            progress = await store.project(scope, board_id=board_id, spec_id=spec.id)
            pending = {item.source_id for item in progress.pending if item.source_type == "criterion"}
            if any(scope.criteria.get(identity) and scope.criteria[identity].card_ids == {bug.id}
                   and identity not in pending for identity in link.criterion_ids):
                raise LiteToolError("POLICY_BLOCKED", "corrective_item_completed", "Keep the corrective link for completed implementation work.")
        store.remove_corrective_link(link, actor=actor, reason=arguments["reason"].strip())
    revision = await store.advance_card_revision(
        board_id=board_id, spec_id=spec.id, card_id=bug.id, expected_revision=expected,
    )
    await store.advance_related_card_revisions(board_id=board_id, spec_id=spec.id, card_ids=frozenset({origin.id}))
    await store.invalidate_summary(board_id=board_id, spec_id=spec.id)
    response = {
        "relation": {
            "id": link.id, "source": source, "target": target, "type": "corrects", "operation": operation,
            "criterion_ids": link.criterion_ids, "scenario_ids": link.scenario_ids,
        },
        "revision": revision, "graph_impacts": [source, target],
    }
    store.remember(**key, response=response)
    return response
