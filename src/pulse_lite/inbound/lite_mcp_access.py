"""Local authorization for the public Lite MCP operations."""

from core.application.use_cases.base import ActorContext
from core.application.use_cases.board_access import load_accessible_board
from core.domain.code_traceability_kg import CODE_TRACEABILITY_KG_READ_PERMISSIONS
from core.domain.permissions import ALL_FLAGS
from core.domain.realm import LOCAL_REALM_ID
from core.ports.authentication import Principal
from core.repositories import PulseUnitOfWork


_WORKFLOW_ENTITIES = ("story.", "ideation.", "refinement.", "spec.", "test_scenario.", "card.")
_GLOBAL_OPERATIONS = ("agent.board_access.read", "board.admin.create", "kg.query.global")
_BOARD_OPERATIONS = (
    "board.read",
    "board.activity_read",
    "board.admin.edit",
    "topic.entity.read",
    "topic.entity.create",
    "design_system.entity.read",
    "design_system.board_link.read",
    "design_system.board_link.create",
    "design_system.board_link.delete",
    "guidelines.read",
    "guidelines.revisions.read",
    "guidelines.assessments.read",
    "guidelines.waiver.read",
    "guidelines.impact.preview",
    "guidelines.adoption.manage",
    "guidelines.unlink",
    "kg.power.natural",
    "kg.power.cypher",
    "kg.query.global",
    "kg.query.related_context",
    "kg.query.learning_from_bugs",
    "amendment.revision.read",
    "kg.session.propose",
    *CODE_TRACEABILITY_KG_READ_PERMISSIONS,
    "code_traceability.spec_link.create",
    "code_traceability.investigation.start",
    "code_traceability.investigation.receipt_submit",
    "code_traceability.evidence.submit",
    "code_traceability.spec_link.set_disposition",
    "code_traceability.target.suggest",
    "code_traceability.target.resolution_submit",
    "code_traceability.target.execution_submit",
    *(flag for flag in ALL_FLAGS if flag.startswith(_WORKFLOW_ENTITIES) and not flag.endswith(".entity.delete")),
)


def local_mcp_actor(principal: Principal | None) -> ActorContext | None:
    """Give active local credentials the same unscoped operations."""
    if principal is None or principal.actor_kind != "agent" or principal.realm_id != LOCAL_REALM_ID:
        return None
    return ActorContext(
        principal.subject, "mcp", actor_name=principal.claims.get("agent_name"),
        actor_kind="agent", realm_id=LOCAL_REALM_ID, permissions=_GLOBAL_OPERATIONS,
    )


async def resolve_granted_board(uow: PulseUnitOfWork, actor: ActorContext, board_id: str) -> ActorContext | None:
    """Apply the fixed board policy after checking the credential's board membership."""
    if (
        actor.source != "mcp" or actor.actor_kind != "agent" or actor.realm_id != LOCAL_REALM_ID
        or actor.board_id not in (None, board_id)
    ):
        return None
    if not await uow.services.agent_authentication.agent_has_board_access(actor.actor_id, board_id):
        return None
    scoped = ActorContext(
        actor.actor_id, actor.source, actor_name=actor.actor_name, actor_kind=actor.actor_kind,
        board_id=board_id, realm_scope=actor.realm_scope,
        permissions=actor.permissions if actor.board_id else _BOARD_OPERATIONS,
    )
    return scoped if await load_accessible_board(uow, board_id, scoped) else None
