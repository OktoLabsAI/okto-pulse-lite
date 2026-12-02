"""Shared source identity for authored decisions reviewed against prior knowledge."""

from core.domain.delivery_inventory import delivery_digest


KNOWLEDGE_REVIEW_OPERATION = "spec_knowledge_resolution"


def decision_knowledge_digest(decision: dict) -> str:
    return delivery_digest({key: decision.get(key) for key in (
        "id", "title", "rationale", "context", "alternatives_considered",
        "linked_requirements", "status", "supersedes_decision_id",
    )})
