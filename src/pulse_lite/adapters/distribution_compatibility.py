"""Verify the installed Lite wheel before loading runtime composition."""

from importlib import import_module, metadata

from pulse_lite import __version__ as community_code_version

DISTRIBUTION_NAME = "okto-pulse-lite"
EXPECTED_CORE_CONTRACT = "pulse-edition-api/4"


class IncompatiblePulseDistribution(RuntimeError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(
            f"incompatible_pulse_distribution: {reason}; reinstall the matching Pulse Lite wheel."
        )


def require_compatible_core() -> None:
    try:
        installed_version = metadata.version(DISTRIBUTION_NAME)
    except metadata.PackageNotFoundError as exc:
        raise IncompatiblePulseDistribution("lite_distribution_missing") from exc
    if installed_version != community_code_version:
        raise IncompatiblePulseDistribution("lite_version_mismatch")
    try:
        contract = import_module("core.ports.edition_compatibility")
        from core import __version__ as core_code_version
    except ImportError as exc:
        raise IncompatiblePulseDistribution("core_contract_unavailable") from exc
    if core_code_version != installed_version:
        raise IncompatiblePulseDistribution("core_code_version_mismatch")
    if getattr(contract, "EDITION_API_CONTRACT", None) != EXPECTED_CORE_CONTRACT:
        raise IncompatiblePulseDistribution("core_contract_mismatch")
