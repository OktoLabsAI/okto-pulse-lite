"""Bound Card resume manifests without shortening a cursor-bearing page."""

import json


def bound_card_resume(result: dict, *, reserve: int = 0) -> None:
    def oversized() -> bool:
        return len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > result["response_limit_bytes"] - reserve

    for name in ("targets", "obligations", "implementation_proofs", "tests", "verification_plan"):
        manifest = result[name]
        while manifest["items"] and oversized():
            manifest["items"].pop()
            manifest["truncated"] = True
            result["response_truncated"] = True
    if oversized():
        impact = result["accumulated_impact"]
        result["accumulated_impact"] = {"status": impact["status"], "claim_only": True,
            "history_count": impact["history_count"], "detail_omitted": True}
        result["response_truncated"] = True
    if oversized():
        raise ValueError("delivery_resume_response_limit")
