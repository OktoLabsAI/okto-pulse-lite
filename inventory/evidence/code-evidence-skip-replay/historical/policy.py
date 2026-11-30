from argparse import ArgumentParser
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import site
import sys
from types import SimpleNamespace

parser = ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("wheel", type=Path)
parser.add_argument("directory", type=Path)
parser.add_argument("support", type=Path)
args = parser.parse_args()
root, directory = args.root.resolve(), args.directory.resolve()
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session, serve
from verify_lite_wheel import verify_installed_wheel

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from core.domain.enums import RefinementStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.realm import RealmScope
from core.domain.quality_canonicalization import canonical_sha256
from pulse_lite.adapters.sqlalchemy_models import Ideation, Refinement
from pulse_lite.adapters.sqlalchemy_policy_subject_versioning import CommunitySemanticSession
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment

site.addsitedir(str(args.support))
sys.path.append(str(root / "tests"))
from test_code_traceability_rest import _capture_policy_receipt, _contextual_evidence_payload

BOARD_FLAG = "skip_code_evidence_coverage_global"
SPEC_FLAG = "skip_code_evidence_coverage"
PENDING = "code_evidence_disposition_required"
SUBJECT = "test-code-evidence-refinement"
ANALYSIS = "The existing notes adapter constrains the revised view."

async def seed_refinement(path, board):
    engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}")
    sessions = async_sessionmaker(engine, expire_on_commit=False, sync_session_class=CommunitySemanticSession,
                                  info={"realm_scope": RealmScope.local()})
    try:
        async with sessions.begin() as db:
            db.add(Ideation(id="code-evidence-idea", board_id=board, title="Storage Idea", status="done",
                            created_by="local-user"))
            await db.flush()
            db.add(Refinement(id=SUBJECT, board_id=board, ideation_id="code-evidence-idea", title="Storage Refinement",
                              status=RefinementStatus.DRAFT, created_by="local-user", delivery_context="brownfield",
                              in_scope=["Read a durable note"], analysis=ANALYSIS))
            await db.flush()
            resources = CommunitySqlAlchemyResourceGateAdapter(db)
            for kind in ("architecture", "mockup"):
                await resources.save_not_applicable(
                    board, "refinement", SUBJECT, kind, "local-user",
                    justification="The existing note can be read without changing architecture or mockups.",
                    source_channel="test",
                )
            await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
                board_id=board, entity_type=PolicyEntityType.REFINEMENT, subject_id=SUBJECT,
                actor_id="local-user", idempotency_key="code-evidence-refinement-fixture",
                request_digest=canonical_sha256({"fixture": SUBJECT}), changed_at=datetime.now(timezone.utc),
            )
    finally:
        await engine.dispose()

async def capture(api, credential, board, version):
    headers = {"Authorization": "Bearer " + credential}

    class Attestor:
        async def post(self, path, *, json):
            value = api("POST", path, json, expect=201, headers=headers)
            return SimpleNamespace(status_code=201, json=lambda: value, text="")

    receipt = await _capture_policy_receipt(
        Attestor(), board, subject_type="refinement", subject_id=SUBJECT, subject_version=version,
        mode="metadata_only", revision="code-evidence-restart",
    )
    body = {
        **_contextual_evidence_payload(), "investigation_receipt_id": receipt["id"],
        "parent_type": "refinement", "parent_id": SUBJECT, "source_role": "current_implementation",
        "baseline_provenance": {
            "presence": "committed_snapshot", "workspace_state_id": "workspace-code-evidence-restart",
        },
    }
    result = api("POST", f"/boards/{board}/code-evidence", body, expect=201, headers=headers)
    return result["evidence"]["id"], receipt["id"]

def observe(api, mcp, board, spec_id, evidence, *, board_skip=False, spec_skip=False):
    assert api("GET", f"/boards/{board}")["settings"][BOARD_FLAG] is board_skip
    path = f"/specs/{spec_id}"
    spec = api("GET", path)
    assert spec[SPEC_FLAG] is spec_skip
    rest = api("GET", path + "/validation-cycle?include_planning=true")
    guided = call_tool(mcp, "pulse_next", {
        "board_id": board, "target_type": "spec", "target_id": spec_id,
        "validation_cycle": {"include_planning": True},
    })["validation_cycle"]
    native, public = (
        next(gate for gate in cycle["planning_readiness"]["components"] if gate["key"] == "code_evidence")
        for cycle in (rest, guided)
    )
    assert native == public, (native, public)
    bypass = board_skip or spec_skip
    expected = ("ready", "off", "off", ["disabled_by_board_policy" if board_skip else "disabled_by_spec_exception"]) if bypass else (
        "blocked", "blocking", "failed", [PENDING],
    )
    actual = tuple(native[key] for key in ("state", "mode", "native_result", "reason_codes"))
    assert native["applicable"] and actual == expected, native
    projection = api("GET", f"/boards/{board}/code-traceability-projection"
                     f"?subject_type=spec&subject_id={spec_id}&subject_version={spec['version']}")
    coverage = projection["coverage"]
    assert projection["inherited_evidence_ids"] == [evidence], projection
    assert (coverage["total"], coverage["pending"], coverage["pending_ids"]) == (1, 1, [evidence]), coverage
    state = {key: spec[key] for key in ("status", "version", "edition", "source_refinement_snapshot_id")}
    assert all(api("GET", path)[key] == value for key, value in state.items())
    return {"gate": native, "coverage": coverage, "spec_state": state, "board_skip": board_skip, "spec_skip": spec_skip}

python = Path(sys.executable).absolute()
wheel = verify_installed_wheel(args.wheel.resolve(), root, python)
directory.mkdir(parents=True)
with serve(python, directory, 1) as (api, _):
    control, = api("GET", "/boards")
    board = api("POST", "/boards", {"name": "Code Evidence pending coverage"}, expect=201)["id"]
    board_path = f"/boards/{board}"
    traceability = {"mode": "blocking", "evidence_attestation": "required", "receipt_content": "metadata_only"}
    api("PATCH", board_path, {"settings": {"code_traceability": traceability, "require_spec_validation": False}})
    agent = api("POST", "/agents", {"name": "Code Evidence fixture attestor"}, expect=201)
    api("POST", f"/agents/{agent['agent']['id']}{board_path}", expect=201)
    credential = agent["reveal_once_secret"]
asyncio.run(seed_refinement(directory / "lite-home/data/pulse.db", board))
observations = {}
with serve(python, directory, 2) as (api, url):
    ref = f"/refinements/{SUBJECT}"
    version = api("GET", ref)["version"]
    evidence, receipt = asyncio.run(capture(api, credential, board, version))
    assert api("PATCH", ref, {"analysis": f"{ANALYSIS} evidence:{evidence}"})["version"] == version
    assert api("POST", ref + "/move", {"status": "review"})["status"] == "review"
    assert api("POST", ref + "/move", {"status": "done"})["status"] == "done"
    spec_id = api("POST", board_path + "/specs", {"title": "Read a durable note", "refinement_id": SUBJECT},
                  expect=201)["id"]
    spec_path = f"/specs/{spec_id}"
    with mcp_session(url, credential, bearer=True) as mcp:
        observations["strict"] = observe(api, mcp, board, spec_id, evidence)
    assert api("PATCH", board_path, {"settings": {BOARD_FLAG: True}})["settings"][BOARD_FLAG]
    print("Inherited item blocks planning, saved Board exception", flush=True)

with serve(python, directory, 3) as (api, url):
    assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
    with mcp_session(url, credential, bearer=True) as mcp:
        observations["board_override"] = observe(api, mcp, board, spec_id, evidence, board_skip=True)
    assert observations["board_override"]["spec_state"] == observations["strict"]["spec_state"]
    assert api("PATCH", board_path, {"settings": {BOARD_FLAG: False}})["settings"][BOARD_FLAG] is False
    assert api("PATCH", spec_path, {SPEC_FLAG: True})[SPEC_FLAG]
    print("Board exception survived restart, saved the Spec exception", flush=True)

with serve(python, directory, 4) as (api, url):
    assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
    with mcp_session(url, credential, bearer=True) as mcp:
        observations["spec_override"] = observe(api, mcp, board, spec_id, evidence, spec_skip=True)
        assert api("PATCH", spec_path, {SPEC_FLAG: False})[SPEC_FLAG] is False
        observations["strict_restored"] = observe(api, mcp, board, spec_id, evidence)
    assert observations["strict"]["gate"] == observations["strict_restored"]["gate"]
    print("Spec exception survived restart; restoring strict coverage blocked the same item", flush=True)

report = {"installed_wheel": wheel, "board_untouched": True, "spec_id": spec_id,
          "evidence_id": evidence, "receipt_id": receipt, "observations": observations}
(directory.parent / "observations.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

