"""Spec #12 (card 19f982ec) — core-pure boundary audit suite.

Focused impl tests for the four gates + GateReport contract. The dedicated test
cards (23866493 / 7b095a87 / 8fc9f361 / 5b68dd36 / e65b107e / 49165d15) own the
full scenario matrix; these lock the implementation behaviour.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from repository_checkout_testing import core_source_for

from core.application.boundary import (
    DependencyAuditGate,
    DependencyAuditGateInput,
    GateException,
    GateReport,
    ImportBoundaryGate,
    ImportBoundaryGateInput,
    ImportSideEffectSmokeGate,
    ImportSideEffectSmokeInput,
    LayerResolver,
    PackageManifestGate,
    PackageManifestGateInput,
    enforce_exception_policy,
)

PURE_LAYERS = {"domain", "application", "ports", "future_target"}

AF11_ELIMINATED_APPLICATION_IMPORTS = (
    ("okto_pulse/core/application/use_cases/cognitive_readiness.py", 29, "core.kg.cognitive_readiness", "kg"),
    ("okto_pulse/core/application/use_cases/cognitive_readiness.py", 30, "core.kg.rebuild_audit", "kg"),
    ("okto_pulse/core/application/use_cases/cognitive_readiness.py", 82, "core.kg.bug_cognitive_closure", "kg"),
    ("okto_pulse/core/application/use_cases/cognitive_readiness.py", 146, "core.kg.cognitive_action_center", "kg"),
    ("okto_pulse/core/application/use_cases/consolidation.py", 44, "core.kg.primitives", "kg"),
    ("okto_pulse/core/application/use_cases/consolidation.py", 72, "core.kg.primitives", "kg"),
    ("okto_pulse/core/application/use_cases/consolidation.py", 105, "core.kg.commit_coordinator", "kg"),
    ("okto_pulse/core/application/use_cases/consolidation.py", 106, "core.kg.primitives", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 60, "core.kg.dashboard_readers", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 107, "core.kg.dashboard_readers", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 108, "core.kg.kg_service", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 148, "core.kg.governance", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 181, "core.kg.governance", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 213, "core.kg.governance", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 245, "core.kg.governance", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 284, "core.kg.dashboard_readers", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 317, "core.kg.dashboard_readers", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 357, "core.kg.governance", "kg"),
    ("okto_pulse/core/application/use_cases/kg_routes_crud.py", 410, "core.kg.governance", "kg"),
    ("okto_pulse/core/application/use_cases/list_stale_canonical_parity.py", 15, "core.kg.stale_canonical_parity", "kg"),
    ("okto_pulse/core/application/use_cases/mcp_kg_crud.py", 127, "core.kg.canonical_partition_integrity", "kg"),
    ("okto_pulse/core/application/use_cases/mcp_kg_crud.py", 176, "core.kg.global_discovery.layer_parity", "kg"),
    ("okto_pulse/core/application/use_cases/architecture_crud.py", 46, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/guidelines_crud.py", 43, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_card_crud.py", 490, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 368, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 472, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 571, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 753, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 907, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 1091, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 1213, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 1350, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 1526, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 1696, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_spec_crud.py", 2006, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/spec_crud.py", 23, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/spec_crud.py", 603, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/spec_crud.py", 678, "core.models.schemas", "schemas"),
    ("okto_pulse/core/application/use_cases/mcp_ideation_crud.py", 594, "core.infra.permissions", "permissions"),
    ("okto_pulse/core/application/use_cases/mcp_ideation_crud.py", 651, "core.infra.permissions", "permissions"),
    ("okto_pulse/core/application/use_cases/mcp_ideation_crud.py", 719, "core.infra.permissions", "permissions"),
    ("okto_pulse/core/application/use_cases/spec_crud.py", 350, "core.infra.permissions", "permissions"),
    ("okto_pulse/core/application/use_cases/spec_crud.py", 790, "core.infra.permissions", "permissions"),
    ("okto_pulse/core/application/use_cases/stories_crud.py", 80, "core.infra.permissions", "permissions"),
    ("okto_pulse/core/application/use_cases/card_crud.py", 575, "sqlalchemy.orm.attributes", "sqlalchemy"),
    ("okto_pulse/core/application/use_cases/card_crud.py", 656, "sqlalchemy.orm.attributes", "sqlalchemy"),
    ("okto_pulse/core/application/use_cases/ideations_crud.py", 281, "sqlalchemy.orm.attributes", "sqlalchemy"),
    ("okto_pulse/core/application/use_cases/mcp_card_crud.py", 94, "sqlalchemy.orm.attributes", "sqlalchemy"),
    ("okto_pulse/core/application/use_cases/mcp_ideation_crud.py", 559, "sqlalchemy.orm.attributes", "sqlalchemy"),
)


@pytest.mark.parametrize(
    "path,expected",
    [
        ("src/core/domain/x.py", "domain"),
        ("src/core/application/use_cases/y.py", "application"),
        ("okto_pulse/core/app.py", "composition"),
        ("okto_pulse/core/services/main.py", "legacy_application_transitional_debt"),
        ("okto_pulse/core/commands/x.py", "legacy_application_transitional_debt"),
        ("okto_pulse/core/inbound/adapter.py", "inbound"),
        ("okto_pulse/core/api/router.py", "inbound"),
        ("okto_pulse/core/mcp/server.py", "inbound"),
        ("okto_pulse/core/repositories/board_repo.py", "outbound"),
        ("okto_pulse/core/infra/database.py", "ports"),
        ("okto_pulse/core/kg/schema.py", "application"),
        ("okto_pulse/core/telemetry/store.py", "outbound"),
        ("okto_pulse/core/models/db.py", "domain"),
        ("okto_pulse/core/events/bus.py", "event_runtime_messaging"),
        ("okto_pulse/core/ports/foo.py", "ports"),
        ("okto_pulse/tools/x.py", "packaging_ops_edition"),
        ("pyproject.toml", "packaging_ops_edition"),
        ("okto_pulse/weird/z.py", "unclassified"),
    ],
)
def test_layer_resolver_current_tree_v2(path: str, expected: str) -> None:
    assert LayerResolver().resolve(path).layer == expected


def test_layer_resolver_current_core_ports_is_not_future_governance() -> None:
    resolution = LayerResolver().resolve("okto_pulse/core/ports/foo.py")
    assert resolution.layer == "ports"
    assert resolution.requires_governance is False


def test_import_boundary_pure_layers_have_no_blocking_on_real_tree() -> None:
    report = ImportBoundaryGate().run(ImportBoundaryGateInput(mode="blocking"))
    pure_blocking = [
        v
        for v in report.evidence["violations"]
        if v["status"] == "blocking" and v["layer"] in PURE_LAYERS
    ]
    assert pure_blocking == [], pure_blocking


def test_import_boundary_is_terminal_in_bootstrap_and_blocking_modes() -> None:
    boot = ImportBoundaryGate().run(ImportBoundaryGateInput(mode="bootstrap"))
    enforced = ImportBoundaryGate().run(ImportBoundaryGateInput(mode="blocking"))
    assert boot.status == "passed"
    assert enforced.status == "passed"
    assert boot.evidence["unclassified_layers"] == []
    assert enforced.evidence["unclassified_layers"] == []


@pytest.mark.parametrize("package", ["src/core", "src/okto_pulse/core"])
def test_import_boundary_scans_both_checkout_layouts(tmp_path: Path, package: str) -> None:
    module = tmp_path / package / "domain" / "boundary_fixture.py"
    module.parent.mkdir(parents=True)
    module.write_text("import pulse_lite\n", encoding="utf-8")

    report = ImportBoundaryGate().run(ImportBoundaryGateInput(source_root=tmp_path, mode="blocking"))

    assert report.status == "blocking"
    assert report.evidence["scanned_files"] == 1
    violation, = report.evidence["violations"]
    assert violation["imported"] == "pulse_lite"
    assert violation["file"] == f"{package.removeprefix('src/')}/domain/boundary_fixture.py"


@pytest.mark.parametrize("malformed", [False, True], ids=["empty", "malformed"])
def test_import_boundary_blocks_an_incomplete_source_scan(tmp_path: Path, malformed: bool) -> None:
    core = tmp_path / "src" / "core" / "domain"
    core.mkdir(parents=True)
    unreadable = []
    if malformed:
        (core / "valid.py").write_text("VALUE = 1\n", encoding="utf-8")
        (core / "malformed.py").write_text("def invalid(", encoding="utf-8")
        unreadable = ["core/domain/malformed.py"]

    report = ImportBoundaryGate().run(ImportBoundaryGateInput(source_root=tmp_path))

    assert report.status == "blocking"
    assert report.evidence["error"] == "incomplete_source_scan"
    assert report.evidence["scanned_files"] == int(malformed)
    assert report.evidence["unreadable_files"] == unreadable


def test_af11_application_import_ratchet_real_tree_stays_zero() -> None:
    report = ImportBoundaryGate().run(ImportBoundaryGateInput(mode="bootstrap"))
    blocking = [
        v
        for v in report.evidence["violations"]
        if v["status"] == "blocking" and v["layer"] in PURE_LAYERS
    ]
    assert report.observed_value == 0
    assert blocking == []

    eliminated = {(file, imported, category) for file, _line, imported, category in AF11_ELIMINATED_APPLICATION_IMPORTS}
    reintroduced = [
        {
            "file": v["file"],
            "line": v["line"],
            "imported": v["imported"],
            "category": v["category"],
            "rule": v["rule"],
        }
        for v in report.evidence["violations"]
        if (v["file"], v["imported"], v["category"]) in eliminated
    ]
    assert reintroduced == []


def test_af11_application_import_ratchet_negative_fixture_reports_categories(tmp_path: Path) -> None:
    use_cases = tmp_path / "okto_pulse" / "core" / "application" / "use_cases"
    use_cases.mkdir(parents=True)
    rogue = use_cases / "ratchet_regression.py"
    rogue.write_text(
        "from core.kg.governance import start_historical_consolidation\n"
        "from core.models.schemas import SpecUpdate\n"
        "from core.infra.permissions import check_permission\n"
        "from sqlalchemy.orm.attributes import flag_modified\n",
        encoding="utf-8",
    )

    report = ImportBoundaryGate().run(
        ImportBoundaryGateInput(source_root=tmp_path, mode="bootstrap")
    )
    assert report.status == "blocking"
    assert report.observed_value == 1

    by_import = {v["imported"]: v for v in report.evidence["violations"]}
    expected = {
        "sqlalchemy.orm.attributes": ("sqlalchemy", "forbidden_import_root"),
    }
    assert set(expected) <= set(by_import)
    for imported, (category, rule) in expected.items():
        violation = by_import[imported]
        assert violation["file"] == "okto_pulse/core/application/use_cases/ratchet_regression.py"
        assert violation["line"] > 0
        assert violation["layer"] == "application"
        assert violation["status"] == "blocking"
        assert violation["category"] == category
        assert violation["rule"] == rule


def test_package_manifest_tools_loc_baseline_passes() -> None:
    report = PackageManifestGate().run(PackageManifestGateInput())
    assert report.evidence["tools_loc_expected"] == 0
    assert report.evidence["tools_loc_observed"] == 0
    assert report.status == "passed"
    assert report.evidence["force_includes"], "force-includes must be enumerated"
    assert report.evidence["missing_required_resources"] == []


def test_package_manifest_missing_required_source_resource_fails_closed(
    tmp_path,
) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[tool.hatch.build.targets.wheel]\n'
        'packages = ["src/okto_pulse"]\n'
        '[tool.hatch.build.targets.wheel.force-include]\n'
        '"src/required/release.json" = '
        '"okto_pulse/core/required/release.json"\n',
        encoding="utf-8",
    )

    report = PackageManifestGate().run(
        PackageManifestGateInput(
            source_root=tmp_path / "src",
            pyproject_path=pyproject,
            required_resource_paths=(),
        )
    )

    assert report.status == "blocking"
    assert report.evidence["error"] == "required_resource_missing"
    assert report.evidence["missing_required_resources"] == [
        "src/required/release.json"
    ]


def test_package_manifest_missing_required_wheel_resource_fails_closed(
    tmp_path,
) -> None:
    source_resource = tmp_path / "src" / "required" / "release.json"
    source_resource.parent.mkdir(parents=True)
    source_resource.write_text("{}\n", encoding="utf-8")
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[tool.hatch.build.targets.wheel]\n'
        'packages = ["src/okto_pulse"]\n'
        '[tool.hatch.build.targets.wheel.force-include]\n'
        '"src/required/release.json" = '
        '"okto_pulse/core/required/release.json"\n',
        encoding="utf-8",
    )
    record = tmp_path / "RECORD"
    record.write_text(
        "okto_pulse/core/app.py,sha256=abc,12\n"
        "okto_pulse_core-0.3.3.dist-info/METADATA,sha256=def,100\n",
        encoding="utf-8",
    )

    report = PackageManifestGate().run(
        PackageManifestGateInput(
            source_root=tmp_path / "src",
            pyproject_path=pyproject,
            wheel_record_path=record,
            required_resource_paths=(),
            verify_required_resources_in_wheel=True,
        )
    )

    assert report.status == "blocking"
    assert report.evidence["error"] == "required_resource_missing"
    assert report.evidence["surface"] == "wheel_record"
    assert report.evidence["missing_required_wheel_resources"] == [
        "okto_pulse/core/required/release.json"
    ]


def test_package_manifest_loc_drift_blocks() -> None:
    report = PackageManifestGate().run(PackageManifestGateInput(tools_loc_baseline=999))
    assert report.status == "blocking"
    assert report.evidence["error"] == "tools_loc_drift"
    assert report.observed_value == 0
    assert report.expected_value == 999


def test_package_manifest_reintroduced_edition_tools_block(tmp_path) -> None:
    # Edition-owned tools reintroduced in Core block without a temporary exception.
    tools = tmp_path / "core" / "tools"
    tools.mkdir(parents=True)
    (tools / "drifted.py").write_text(
        "\n".join(f"x{i} = {i}" for i in range(50)), encoding="utf-8"
    )
    repo_root = core_source_for(Path(__file__).resolve().parent).parents[1]
    report = PackageManifestGate().run(
        PackageManifestGateInput(
            source_root=tmp_path,
            pyproject_path=repo_root / "pyproject.toml",
        )
    )
    assert report.status == "blocking"
    assert report.evidence["error"] == "tools_loc_drift"
    assert report.observed_value == 50
    assert report.expected_value == 0
    assert report.evidence["tools_loc_expected"] == 0
    assert report.owner == "okto-pulse-core/architecture"
    assert report.promotion_criteria and report.remediation_hint


def test_dependency_audit_missing_policy_blocks() -> None:
    report = DependencyAuditGate().run(DependencyAuditGateInput())
    assert report.status == "blocking"
    assert report.evidence["error"] == "dependency_policy_missing"


def test_dependency_audit_forbidden_match_blocks() -> None:
    report = DependencyAuditGate().run(
        DependencyAuditGateInput(forbidden_dependencies=["pyyaml"])
    )
    assert report.status == "blocking"
    assert "pyyaml" in report.evidence["forbidden_matches"]


def test_gate_report_expired_exception_is_rejected() -> None:
    expired = GateException(
        owner="arch", justification="known debt", deadline="2020-01-01",
        promotion_criteria="migrate", status="active",
    )
    report = GateReport(gate_id="g", subject="s", status="baseline", exception=expired)
    out = enforce_exception_policy(report, today=date(2026, 6, 24))
    assert out.status == "reject"
    assert out.evidence["expired_exception"]["reason"] == "expired_exception"
    # owner/deadline/promotion_criteria preserved
    assert out.owner == "arch"
    assert out.exception is not None and out.exception.deadline == "2020-01-01"


def test_gate_report_status_expired_exception_rejects_with_full_governance() -> None:
    # ts_8dc314aa: exception.status=expired (independent of a future deadline) must
    # produce reject, preserving owner, deadline, promotion_criteria and
    # remediation_hint in the report.
    exc = GateException(
        owner="arch", justification="known debt", deadline="2099-01-01",
        promotion_criteria="migrate behind a port", status="expired",
    )
    report = GateReport(
        gate_id="import_boundary", subject="legacy debt", status="baseline",
        owner="arch", exception=exc, promotion_criteria="migrate behind a port",
        remediation_hint="depend on a port",
    )
    out = enforce_exception_policy(report, today=date(2026, 6, 24))
    assert out.status == "reject"
    assert out.evidence["expired_exception"]["reason"] == "expired_exception"
    assert out.owner == "arch"
    assert out.exception is exc
    assert out.exception.deadline == "2099-01-01"
    assert out.promotion_criteria == "migrate behind a port"
    assert out.remediation_hint  # preserved


def test_gate_report_active_exception_is_honoured() -> None:
    active = GateException(
        owner="arch", justification="known debt", deadline="2099-01-01",
        promotion_criteria="migrate",
    )
    report = GateReport(gate_id="g", subject="s", status="baseline", exception=active)
    out = enforce_exception_policy(report, today=date(2026, 6, 24))
    assert out.status == "baseline"


def test_side_effect_smoke_pure_module_starts_no_runtime() -> None:
    report = ImportSideEffectSmokeGate().run(
        ImportSideEffectSmokeInput(
            modules=[
                "core.application.boundary.report",
                "core.application.purity_gate",
            ],
            forbidden_side_effects=["ladybug", "apscheduler.schedulers"],
        )
    )
    assert report.status == "passed", report.evidence
    assert report.evidence["side_effects_detected"] == {}


# --------------------------------------------------------------------------- #
# rework (codex validation msg_72f4417): RECORD reading + 4-gate CLI
# --------------------------------------------------------------------------- #
def test_package_manifest_missing_record_blocks_not_silently_passes(tmp_path) -> None:
    report = PackageManifestGate().run(
        PackageManifestGateInput(wheel_record_path=tmp_path / "MISSING_RECORD")
    )
    assert report.status == "blocking"
    assert report.evidence["error"] == "manifest_not_found"
    assert "wheel_files" not in report.evidence or report.evidence.get("wheel_files") is None


def test_package_manifest_unreadable_record_blocks_when_wheel_verification_is_disabled(
    tmp_path,
    monkeypatch,
) -> None:
    record = tmp_path / "RECORD"
    record.write_text("okto_pulse/core/app.py,sha256=abc,12\n", encoding="utf-8")
    original_read_text = Path.read_text

    def read_text_or_raise(path: Path, *args, **kwargs) -> str:
        if path == record:
            raise PermissionError("RECORD is unreadable")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text_or_raise)

    report = PackageManifestGate().run(
        PackageManifestGateInput(
            wheel_record_path=record,
            verify_required_resources_in_wheel=False,
        )
    )

    assert report.status == "blocking"
    assert report.evidence["error"] == "manifest_not_found"
    assert report.evidence["wheel_record_path"] == str(record)
    assert "wheel_files" not in report.evidence


def test_package_manifest_reads_record_and_reports_wheel_files(tmp_path) -> None:
    record = tmp_path / "RECORD"
    record.write_text(
        "core/app.py,sha256=def,3400\n"
        "pulse_lite/main.py,sha256=abc,12\n"
        "okto_pulse_lite-0.4.3.dist-info/METADATA,sha256=ghi,900\n",
        encoding="utf-8",
    )
    report = PackageManifestGate().run(PackageManifestGateInput(wheel_record_path=record))
    assert report.status == "passed", report.evidence
    assert report.evidence["wheel_record_audited"] is True
    assert "core/app.py" in report.evidence["wheel_files"]
    assert "pulse_lite/main.py" in report.evidence["wheel_files"]


def test_package_manifest_unexpected_runtime_file_in_record_blocks(tmp_path) -> None:
    record = tmp_path / "RECORD"
    record.write_text(
        "okto_pulse/__init__.py,sha256=abc,12\n"
        "rogue_runtime.py,sha256=zzz,50\n",
        encoding="utf-8",
    )
    report = PackageManifestGate().run(PackageManifestGateInput(wheel_record_path=record))
    assert report.status == "blocking"
    assert report.evidence["error"] == "unexpected_runtime_file"
    assert "rogue_runtime.py" in report.observed_value


def test_package_manifest_blocks_community_package_path_in_core_wheel(
    tmp_path,
) -> None:
    record = tmp_path / "RECORD"
    record.write_text(
        "okto_pulse/__init__.py,sha256=abc,12\n"
        "okto_pulse/core/app.py,sha256=def,3400\n"
        "okto_pulse/community/adapters/rogue.py,sha256=zzz,50\n",
        encoding="utf-8",
    )

    manifest = tmp_path / "pyproject.toml"
    manifest.write_text('[project]\nname = "okto-pulse-core"\n', encoding="utf-8")
    report = PackageManifestGate().run(PackageManifestGateInput(
        pyproject_path=manifest, required_resource_paths=(), wheel_record_path=record,
    ))

    assert report.status == "blocking"
    assert report.evidence["error"] == "unexpected_runtime_file"
    assert "okto_pulse/community/adapters/rogue.py" in report.observed_value


def test_dependency_audit_bootstrap_records_forbidden_as_baseline() -> None:
    # Bootstrap still records an explicitly forbidden direct dependency.
    report = DependencyAuditGate().run(
        DependencyAuditGateInput(
            forbidden_dependencies=["pyyaml"], mode="bootstrap"
        )
    )
    assert report.status == "baseline"
    assert report.evidence["error"] == "forbidden_dependency"
    assert report.promotion_criteria
    blocking = DependencyAuditGate().run(
        DependencyAuditGateInput(forbidden_dependencies=["pydantic"], mode="blocking")
    )
    assert blocking.status == "blocking"


def test_cli_audit_orchestrates_all_four_gates() -> None:
    from core.application.boundary import cli

    reports = cli._run_audit(
        source_root=None,
        mode="bootstrap",
        wheel_record=None,
        dependency_policy=None,
        side_effect_modules=["core.application.boundary.report"],
    )
    gate_ids = {r.gate_id for r in reports}
    assert gate_ids == {
        "import_boundary",
        "package_manifest",
        "dependency_audit",
        "import_side_effect_smoke",
    }


def test_cli_main_emits_json_with_four_gate_ids(capsys) -> None:
    import json as _json

    from core.application.boundary import cli

    rc = cli.main(
        ["audit", "--format", "json", "--side-effect-module",
         "core.application.boundary.report"]
    )
    out = _json.loads(capsys.readouterr().out)
    assert {r["gate_id"] for r in out} == {
        "import_boundary",
        "package_manifest",
        "dependency_audit",
        "import_side_effect_smoke",
    }
    assert rc in (0, 1)


def test_import_boundary_skips_type_checking_guarded_imports() -> None:
    import ast

    from core.application.boundary.gates import ImportBoundaryGate
    from core.application.boundary.import_matrix import rule_for

    source = (
        "from __future__ import annotations\n"
        "from typing import TYPE_CHECKING\n"
        "import fastapi\n"
        "if TYPE_CHECKING:\n"
        "    from sqlalchemy.ext.asyncio import AsyncSession\n"
    )
    tree = ast.parse(source)
    gate = ImportBoundaryGate()
    violations = gate._scan_file("okto_pulse/core/ports/x.py", "future_target", tree, rule_for("future_target"))
    imported = {v.imported for v in violations}
    assert "fastapi" in imported  # runtime import flagged
    assert not any("sqlalchemy" in i for i in imported)  # TYPE_CHECKING import skipped


def test_import_boundary_blocks_community_import_nodes_but_ignores_literals() -> None:
    import ast

    from core.application.boundary.gates import ImportBoundaryGate
    from core.application.boundary.import_matrix import rule_for

    source = '''"""Documentation may name pulse_lite without coupling."""
from typing import TYPE_CHECKING

COMMUNITY_EXAMPLE = "from pulse_lite.docs import Example"
import pulse_lite.runtime
from pulse_lite.adapters import Repository
from okto_pulse import community

if TYPE_CHECKING:
    from pulse_lite.types import CommunityType
'''
    violations = ImportBoundaryGate()._scan_file(
        "okto_pulse/core/services/legacy.py",
        "legacy_application_transitional_debt",
        ast.parse(source),
        rule_for("legacy_application_transitional_debt"),
    )

    assert {violation.imported for violation in violations} == {
        "okto_pulse.community",
        "pulse_lite.adapters",
        "pulse_lite.runtime",
        "pulse_lite.types",
    }
    assert {violation.rule for violation in violations} == {
        "forbidden_core_edition_import"
    }
    assert {violation.status for violation in violations} == {"blocking"}


def test_import_boundary_prohibited_import_reports_full_evidence() -> None:
    # ts_9c161104 negative: a prohibited import is reported with resolved layer,
    # file, import, owner, severity, remediation_hint and promotion_criteria.
    import ast

    from core.application.boundary.gates import ImportBoundaryGate
    from core.application.boundary.import_matrix import rule_for

    gate = ImportBoundaryGate()

    # legacy/transitional debt layer -> baseline WITH owner + promotion_criteria
    legacy = gate._scan_file(
        "okto_pulse/core/services/main.py",
        "legacy_application_transitional_debt",
        ast.parse("import fastapi\n"),
        rule_for("legacy_application_transitional_debt"),
    )
    assert legacy, "prohibited framework import in legacy layer must be reported"
    v = legacy[0]
    assert v.layer == "legacy_application_transitional_debt"
    assert v.file == "okto_pulse/core/services/main.py"
    assert "fastapi" in v.imported
    assert v.status == "baseline"
    assert v.owner and v.promotion_criteria and v.remediation_hint

    # pure layer -> blocking (must be clean immediately), with file/layer/import/hint
    pure = gate._scan_file(
        "okto_pulse/core/domain/x.py",
        "domain",
        ast.parse("import sqlalchemy\n"),
        rule_for("domain"),
    )
    assert pure and pure[0].status == "blocking"
    assert pure[0].layer == "domain"
    assert "sqlalchemy" in pure[0].imported
    assert pure[0].remediation_hint


def test_package_manifest_force_includes_and_edition_tools_absent() -> None:
    # package_manifest reports force-includes and protects the Core boundary.
    report = PackageManifestGate().run(PackageManifestGateInput())
    assert report.status == "passed"
    assert report.evidence["tools_loc_expected"] == 0
    assert report.evidence["tools_loc_observed"] == 0
    assert "contracts/migration" in report.evidence["force_includes"]
    assert report.evidence["required_resources"]["src/core/mcp/agent_instructions.md"] == (
        "core/mcp/agent_instructions.md"
    )
    assert report.evidence["required_resources"]["contracts/migration/baseline-schema-diffs.json"] == (
        "pulse_lite/resources/mcp-contracts/baseline-schema-diffs.json"
    )
    assert report.evidence["tools_classification"] == "ops/edition"


def test_bootstrap_report_is_terminal_with_no_unknown_or_baseline() -> None:
    report = ImportBoundaryGate().run(ImportBoundaryGateInput(mode="bootstrap"))
    statuses = {v["status"] for v in report.evidence["violations"]}
    assert statuses == set()
    assert report.status == "passed"
    assert report.evidence["unclassified_layers"] == []


def test_bootstrap_baseline_exception_preserves_owner_and_promotion() -> None:
    # ts_dc8191bf: a baseline item with an ACTIVE exception keeps owner, exception,
    # promotion_criteria and remediation_hint (not promoted away).
    exc = GateException(
        owner="arch", justification="known decoupling debt", deadline="2099-01-01",
        promotion_criteria="migrate behind a port",
    )
    report = GateReport(
        gate_id="import_boundary", subject="legacy debt", status="baseline",
        owner="arch", exception=exc, promotion_criteria="migrate behind a port",
        remediation_hint="depend on a port",
    )
    out = enforce_exception_policy(report, today=date(2026, 6, 24))
    assert out.status == "baseline"  # active exception is honoured, stays baseline
    assert out.exception is exc
    assert out.owner == "arch"
    assert out.promotion_criteria == "migrate behind a port"
    assert out.remediation_hint == "depend on a port"


def test_dependency_audit_forbidden_dependency_reports_full_evidence() -> None:
    # ts_5cab7f4f: a forbidden runtime dependency blocks with dependency, owner,
    # severity and the offending matches; a missing catalog fails closed.
    report = DependencyAuditGate().run(
        DependencyAuditGateInput(forbidden_dependencies=["pydantic", "pyyaml"], mode="blocking")
    )
    assert report.status == "blocking"
    assert report.evidence["error"] == "forbidden_dependency"
    assert {"pydantic", "pyyaml"} <= set(report.evidence["forbidden_matches"])
    assert report.owner == "okto-pulse-core/architecture"
    assert report.severity in ("high", "critical")
    assert report.observed_value and report.remediation_hint
    # no policy at all -> dependency_policy_missing (never a silent approval)
    missing = DependencyAuditGate().run(DependencyAuditGateInput())
    assert missing.status == "blocking" and missing.evidence["error"] == "dependency_policy_missing"


def test_side_effect_smoke_detects_runtime_init_on_import(tmp_path) -> None:
    # ts_38016393: importing a module that starts a runtime thread (scheduler/worker
    # proxy) is detected as a side effect, never passed silently.
    mod = tmp_path / "sidefx_runtime.py"
    mod.write_text(
        "import threading\n"
        "_evt = threading.Event()\n"
        "threading.Thread(target=_evt.wait, name='rogue-worker', daemon=True).start()\n",
        encoding="utf-8",
    )
    report = ImportSideEffectSmokeGate().run(
        ImportSideEffectSmokeInput(
            modules=["sidefx_runtime"], extra_sys_path=(str(tmp_path),)
        )
    )
    assert report.status == "blocking", report.evidence
    assert report.evidence["error"] == "import_side_effect"
    assert "thread:rogue-worker" in report.evidence["side_effects_detected"]["sidefx_runtime"]


def test_side_effect_smoke_known_debt_is_baseline_not_silent(tmp_path) -> None:
    # ts_38016393: known accepted debt is recorded as baseline with owner +
    # promotion_criteria, NEVER a silent pass and never blocking.
    mod = tmp_path / "sidefx_known.py"
    mod.write_text(
        "import threading\n"
        "_evt = threading.Event()\n"
        "threading.Thread(target=_evt.wait, name='known-worker', daemon=True).start()\n",
        encoding="utf-8",
    )
    report = ImportSideEffectSmokeGate().run(
        ImportSideEffectSmokeInput(
            modules=["sidefx_known"],
            extra_sys_path=(str(tmp_path),),
            known_side_effect_debt=("sidefx_known",),
        )
    )
    assert report.status == "baseline", report.evidence
    assert report.owner == "okto-pulse-core/architecture"
    assert report.promotion_criteria
    assert "sidefx_known" in report.evidence["baseline_side_effect_debt"]
