from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.application.use_cases.policy_governance import require_policy_assessment_lifecycle
from core.domain.guideline_policy import PolicyEntityType, PolicySubjectRef
from core.ports.guideline_policy import GuidelinePolicyLifecycleConflict


@pytest.mark.asyncio
@pytest.mark.parametrize("entity_type", [PolicyEntityType.REFINEMENT, PolicyEntityType.SPEC])
async def test_semantic_assessment_allows_review_and_approved_but_rejects_draft(
    entity_type: PolicyEntityType,
) -> None:
    live = SimpleNamespace(board_id="board", edition=2, status=SimpleNamespace(value="review"))
    load = AsyncMock(return_value=live)
    uow = SimpleNamespace(services=SimpleNamespace(
        refinements=SimpleNamespace(get_refinement=load),
        specs=SimpleNamespace(get_spec=load),
    ))
    subject = PolicySubjectRef(
        board_id="board", entity_type=entity_type, subject_id="subject",
        subject_version=3, subject_edition=2,
    )

    await require_policy_assessment_lifecycle(uow, subject=subject)
    live.status.value = "approved"
    await require_policy_assessment_lifecycle(uow, subject=subject)
    live.status.value = "draft"
    with pytest.raises(GuidelinePolicyLifecycleConflict, match="guideline_policy_lifecycle_conflict"):
        await require_policy_assessment_lifecycle(uow, subject=subject)
