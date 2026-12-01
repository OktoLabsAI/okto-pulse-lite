"""Present authorized native readiness actions through the Lite REST routes."""

from urllib.parse import quote, urlencode


_DELIVERY_WRITES = {"associate_implementation", "associate_verification"}
_REST_KINDS = _DELIVERY_WRITES | {"review_decision", "inspect_lifecycle", "restore_evaluation"}


def _target(action: dict) -> dict | None:
    if action["state"] in {"forbidden", "unavailable"}:
        return None
    args = action["arguments"]
    board = args.get("board_id")
    if not isinstance(board, str) or not board:
        return None
    board_path = "/api/v1/boards/" + quote(board, safe="")
    kind = action["kind"]
    if kind == "inspect_lifecycle":
        entity, identity = args.get("entity_type"), args.get("entity_id")
        if entity not in {"card", "spec"} or not isinstance(identity, str) or not identity:
            return None
        query = urlencode({"entity_type": entity, "entity_id": identity})
        return {"method": "GET", "path": f"{board_path}/allowed-transitions?{query}"}

    spec, card = args.get("spec_id"), args.get("card_id")
    if not isinstance(spec, str) or not spec:
        return None
    spec_path = "/specs/" + quote(spec, safe="")
    if kind in _DELIVERY_WRITES:
        if not isinstance(card, str) or not card:
            return None
        return {"method": "POST", "path": f"{board_path}/cards/{quote(card, safe='')}{spec_path}/delivery-evidence",
                "body_argument": "evidence"}
    if kind == "review_decision":
        return {"method": "GET", "path": f"{board_path}{spec_path}/decision-reviews"}
    query = {"view": "readiness"}
    if isinstance(card, str) and card:
        query["card_id"] = card
    return {"method": "GET", "path": f"{board_path}{spec_path}/delivery-evidence?{urlencode(query)}"}


def _project_action(action: dict) -> dict:
    if action["kind"] not in _REST_KINDS:
        return action
    return {**action, "execution_surface": "rest", "pulse_tool": None, "rest_action": _target(action)}


def project_readiness_actions(payload: dict) -> dict:
    if "next_actions" in payload:
        return {**payload, "next_actions": [_project_action(action) for action in payload["next_actions"]]}
    if "entries" in payload:
        return {**payload, "entries": [
            {**entry, "value": _project_action(entry["value"])} if entry["type"] == "action" else entry
            for entry in payload["entries"]
        ]}
    return payload
