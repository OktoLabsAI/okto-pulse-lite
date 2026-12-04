"""Public application errors shared by inbound adapters."""

from core.services.board_governance import QASelfAnsweringNotAllowedError
from core.services.canonical_debt_service import CanonicalDebtFilterError
from core.services.cancellation import CancellationReasonRequiredError
from core.services.card_errors import AmendmentCoverageNotFoundError
from core.services.cognitive_effectiveness_service import (
    CognitiveEffectivenessError,
)
from core.services.effective_resource_propagation import (
    ResourceLineageResolutionError,
)
from core.services.kg_health_service import BoardNotFoundError
from core.services.main import (
    AmbiguityGateError,
    CARD_RESOURCE_READ_ONLY_MESSAGE,
    CardOperationError,
    CardResourceReadOnlyError,
    InvalidTopicMergeError,
    SpecLineagePreflightError,
    TopicNameConflictError,
    TopicNotEmptyError,
    TopicOperationError,
)
from core.services.resource_gate import ResourceGateError
from core.domain.spec_dependency import SpecDependencyOperationError
from core.services.qa_selection import QASelectionError

__all__ = [
    "AmbiguityGateError",
    "AmendmentCoverageNotFoundError",
    "BoardNotFoundError",
    "CARD_RESOURCE_READ_ONLY_MESSAGE",
    "CancellationReasonRequiredError",
    "CanonicalDebtFilterError",
    "CardOperationError",
    "CardResourceReadOnlyError",
    "CognitiveEffectivenessError",
    "InvalidTopicMergeError",
    "QASelfAnsweringNotAllowedError",
    "QASelectionError",
    "ResourceGateError",
    "ResourceLineageResolutionError",
    "SpecLineagePreflightError",
    "SpecDependencyOperationError",
    "TopicNameConflictError",
    "TopicNotEmptyError",
    "TopicOperationError",
]
