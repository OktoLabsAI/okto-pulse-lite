from __future__ import annotations

import ast
import tomllib
from pathlib import Path

from core.domain.worker_policy import RetryPolicy, WorkState


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CORE_ROOT = REPOSITORY_ROOT / "src/core"
PROCESSOR_ROOT = CORE_ROOT / "application/processors"


def test_core_worker_processors_create_no_asyncio_tasks() -> None:
    offenders: list[str] = []
    forbidden_classes = {"EventDispatcher", "ConsolidationWorker", "OutboxWorker"}
    processor_files = sorted(PROCESSOR_ROOT.glob("*.py"))
    assert processor_files
    for path in processor_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name in forbidden_classes:
                offenders.append(f"{path.name}:{node.lineno}:{node.name}")
            if isinstance(node, ast.Call):
                dotted = _dotted_name(node.func)
                if dotted.endswith("create_task") or dotted.endswith("ensure_future"):
                    offenders.append(f"{path.name}:{node.lineno}:{dotted}")
    assert offenders == []


def test_legacy_worker_implementation_modules_are_absent() -> None:
    legacy = (
        CORE_ROOT / "events/dispatcher.py",
        CORE_ROOT / "kg/workers/consolidation.py",
        CORE_ROOT / "kg/workers/cleanup.py",
        CORE_ROOT / "kg/global_discovery/outbox_worker.py",
    )
    assert [str(path) for path in legacy if path.exists()] == []


def test_processor_resource_packaging_paths_exist() -> None:
    manifest = tomllib.loads(
        (REPOSITORY_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    wheel = manifest["tool"]["hatch"]["build"]["targets"]["wheel"]

    missing = [
        source
        for source in wheel["force-include"]
        if not (REPOSITORY_ROOT / source).exists()
    ]
    assert missing == []
    resource = PROCESSOR_ROOT / "tech_entities.yml"
    assert resource.is_file()
    assert "src/core" in wheel["packages"]
    assert resource.relative_to(REPOSITORY_ROOT).as_posix() in wheel["artifacts"]


def test_retry_policy_is_deterministic_and_fail_closed() -> None:
    policy = RetryPolicy(max_attempts=5, base=2, cap_seconds=10)

    assert policy.after_failure(1).delay_seconds == 2
    assert policy.after_failure(4).delay_seconds == 10
    terminal = policy.after_failure(5)
    assert terminal.state is WorkState.DEAD_LETTER
    assert terminal.terminal is True


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""
