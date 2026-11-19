"""Enumerate every initial acceptance requirement and its checkpoint evidence."""

from __future__ import annotations

import re

from lite_baseline_inventory import ROOT, write_csv


CHECKPOINTS = {
    1: ("PASS", "BASELINE_LOCK.md"),
    2: ("PARTIAL", "inventory/source-census.json; inventory/baseline-contract-counts.json; GATE_MATRIX.csv"),
    3: ("PARTIAL", "inventory/transplant-blob-coverage.json; inventory/feature-preservation-coverage.json"),
    4: ("PARTIAL", "CHANGE_MATRIX.csv; inventory/module-relocation.csv"),
    6: ("CHECKPOINT", "UI_PRESERVATION_REPORT.md; frontend/tests/visual/r5-preservation.spec.ts"),
    9: ("PARTIAL", "tests/test_spec_lineage_error_contract.py; tests/test_lineage_query_transport.py"),
    15: ("PARTIAL", "GATE_MATRIX.csv; frontend/src/components/board/__tests__/BoardSettingsForm.test.tsx"),
    19: ("PARTIAL", "tests/test_lineage_query_transport.py verifies the board context binding before MCP registration"),
    20: ("PARTIAL", "tests/test_spec_lineage_design_system_conformance.py; UI_PRESERVATION_REPORT.md"),
    22: ("CHECKPOINT", "UI_PRESERVATION_REPORT.md"),
    23: ("PARTIAL", "tests/test_spec_c_knowledge_workspace_backend.py"),
    28: ("CHECKPOINT", "UI_PRESERVATION_REPORT.md"),
    30: ("PARTIAL", "tests/test_spec_coverage_read.py"),
    40: ("PARTIAL", "inventory/offline-backup-wheel-smoke.json; tests/test_joint_recovery_snapshot.py; docs/INSTALL_LITE.md"),
    41: ("PENDING", "inventory/local-wheel-smoke.json records the original transport count"),
    42: ("PARTIAL", "tests/test_lite_operational_resources.py; tests/test_lineage_query_transport.py"),
    43: ("PARTIAL", "contracts/migration/validated-examples.json"),
    44: ("PARTIAL", "MCP_TOOL_CROSSWALK.csv"),
    48: ("PARTIAL", "tests/test_lite_reviewer_attribution.py; tests/test_lite_ideation_lifecycle.py"),
    49: ("PARTIAL", "tests/test_lite_ideation_lifecycle.py"),
    52: ("PARTIAL", "tests/test_lite_scope_progress.py"),
    53: ("PARTIAL", "tests/test_lite_scope_progress.py"),
    54: ("PARTIAL", "tests/test_lite_scope_progress.py"),
    57: ("PARTIAL", "tests/test_lite_scope_progress.py"),
    58: ("PARTIAL", "tests/test_lite_scope_progress.py"),
    59: ("CHECKPOINT", "inventory/visual-comparison.json"),
    60: ("CHECKPOINT", "inventory/visual-comparison.json"),
    61: ("PARTIAL", "CHANGE_MATRIX.csv; inventory/visual-comparison.json"),
    62: ("PARTIAL", "frontend/tests/visual/r5-preservation.spec.ts"),
    64: ("PARTIAL", "inventory/local-wheel-smoke.json"),
    66: ("CHECKPOINT", "inventory/local-wheel-smoke.json; scripts/smoke_lite_wheel.py"),
    68: ("PARTIAL", "inventory/feature-preservation-coverage.json"),
}
for number in (*range(33, 40), 65, 67):
    CHECKPOINTS[number] = ("CHECKPOINT", "inventory/local-wheel-smoke.json")


def main() -> None:
    plan = (ROOT / "PLAN.md").read_text(encoding="utf-8")
    section = plan.split("## 15.", 1)[1].split("## 16.", 1)[0]
    cases = re.findall(r"\*\*A(\d\d)\*\*\s+(.*?)(?=;\s*\*\*A|\n|$)", section)
    if [int(number) for number, _ in cases] != list(range(1, 69)):
        raise ValueError("Expected the 68 ordered acceptance requirements from PLAN.md")
    rows = []
    for number, requirement in cases:
        status, evidence = CHECKPOINTS.get(int(number), ("PENDING", ""))
        rows.append({
            "id": f"A{number}", "requirement": requirement.strip(),
            "status": status, "evidence": evidence,
        })
    write_csv(ROOT / "inventory/acceptance-cases.csv", "id requirement status evidence", rows)


if __name__ == "__main__":
    main()
