"""RESTAdapterContract (spec #09, tr_5ba8fbac).

Maps a REST request to an ``ActorContext`` and use case errors to
``HTTPException``, with NO business rule. ``http_error`` reproduces the exact
status codes / detail payloads the legacy first-cut handlers produced
(CommandValidationError→400, EntityNotFoundError→404, AmbiguityGateError→400,
ResourceGateError→409 with the {error,message,details} envelope, ValueError→409).
Policy Compliance transition rejections use a stable 409 projection shared with
MCP, including decision/currentness evidence and bounded rule counts.
Each route catches only the error types it currently handles and routes them
through ``http_error`` so its observable behavior is preserved; anything else
propagates unchanged.
"""

from __future__ import annotations

from urllib.parse import quote, urlencode

from fastapi import HTTPException, status
from core.domain.pending_qa import PendingQuestionsError

from core.application.use_cases import (
    ActorContext,
    CommandValidationError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from core.application.use_cases.base import actor_context_from_principal
from core.domain.realm import LOCAL_REALM_ID
from core.ports.authentication import Principal
from core.application.errors import AmbiguityGateError
from core.domain.guideline_semantic_transition import (
    PolicyTransitionRejected,
)
from core.inbound.policy_transition_error import (
    project_policy_transition_rejection,
)
from core.services.resource_gate import ResourceGateError
from core.application.delivery_errors import DeliveryGateBlocked
from core.models.delivery_report import DeliveryReportRejected
from core.domain.human_validation_cycle import (
    LifecycleTransitionConflictError,
    SubjectEditRequiresDraftError,
)
from core.inbound.human_validation_cycle_error import (
    project_subject_edit_requires_draft_error,
)


def evidence_read_action(
    action: str, route: str, *, board_id: str | None, spec_id: str | None,
    query: dict[str, str] | None = None,
) -> dict[str, str]:
    board = quote(board_id, safe="") if board_id is not None else "{board_id}"
    spec = quote(spec_id, safe="") if spec_id is not None else "{spec_id}"
    path = f"/api/v1/boards/{board}/specs/{spec}/{route}"
    if query:
        path += "?" + urlencode(query)
    return {"action": action, "method": "GET", "path": path}


def _delivery_http_error(
    exc: DeliveryGateBlocked | DeliveryReportRejected, *, card_id: str | None,
) -> HTTPException:
    detail = exc.to_error_dict()
    alternative, = detail["remediation"]
    action = alternative["action"]
    readiness = detail["details"].get("readiness_query")
    if readiness is not None:
        query = {"view": readiness["view"]}
        if readiness["card_id"] is not None:
            query["card_id"] = readiness["card_id"]
        remediation = {
            **evidence_read_action(action, "delivery-evidence", board_id=readiness["board_id"],
                                   spec_id=readiness["spec_id"], query=query),
            "arguments": alternative["arguments"],
        }
    else:
        card = quote(card_id, safe="") if card_id is not None else "{card_id}"
        remediation = {"action": action, "method": "GET", "path": f"/api/v1/cards/{card}"}
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail={**detail, "remediation": [remediation]})


class RESTAdapterContract:
    """Thin REST inbound adapter contract."""

    source = "rest"

    @staticmethod
    def actor(
        user_id: str,
        *,
        realm_id: str | None = None,
        board_id: str | None = None,
        permissions=None,
        roles: tuple[str, ...] = (),
    ) -> ActorContext:
        """Build the transport-neutral actor from REST auth dependencies."""
        return ActorContext(
            user_id,
            "rest",
            actor_kind="human",
            board_id=board_id,
            # Community is local-first by product definition. Other editions
            # provide their own inbound adapter and must pass an explicit realm.
            realm_id=realm_id or LOCAL_REALM_ID,
            permissions=permissions,
            roles=roles,
        )

    @staticmethod
    def actor_from_principal(
        principal: Principal,
        *,
        board_id: str | None = None,
        verified_agent_board_access: bool = False,
    ) -> ActorContext:
        """Build an actor from the normalized authentication contract."""
        return actor_context_from_principal(
            principal,
            source="rest",
            board_id=board_id,
            verified_agent_board_access=verified_agent_board_access,
        )

    @staticmethod
    def http_error(
        exc: Exception, *, not_found_detail: str = "Not found", card_id: str | None = None,
    ) -> HTTPException:
        """Map a transport-neutral / domain error to the legacy HTTPException.

        Order matters: the typed gate errors are ValueError subclasses and must
        be matched before the plain ValueError fallback.
        """
        if isinstance(exc, PendingQuestionsError):
            return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.to_error_dict())
        if isinstance(exc, (DeliveryGateBlocked, DeliveryReportRejected)):
            return _delivery_http_error(exc, card_id=card_id)
        if isinstance(exc, CommandValidationError):
            return HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            )
        if isinstance(exc, EntityNotFoundError):
            return HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=not_found_detail
            )
        if isinstance(exc, PermissionDeniedError):
            return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
        if isinstance(exc, AmbiguityGateError):
            return HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            )
        if isinstance(exc, ResourceGateError):
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error": exc.code, "message": str(exc), "details": exc.details},
            )
        if isinstance(exc, PolicyTransitionRejected):
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=project_policy_transition_rejection(exc),
            )
        if isinstance(exc, SubjectEditRequiresDraftError):
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=project_subject_edit_requires_draft_error(exc),
            )
        if isinstance(exc, LifecycleTransitionConflictError):
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=exc.to_error_dict(),
            )
        if isinstance(exc, ValueError):
            return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
        # Not an error this contract owns — re-raise for the framework (500).
        raise exc
