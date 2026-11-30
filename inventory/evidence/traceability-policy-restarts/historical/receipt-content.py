import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import site
import sys

root, lab, wheel = (Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0, str(root / "scripts"))
site.addsitedir(site.getusersitepackages())
sys.path.append(str(root / "tests"))
import httpx
from test_code_traceability_rest import _capture_policy_receipt, _contextual_evidence_payload
from verify_lite_board_settings_runtime import serve
from verify_lite_traceability_policy_restart import saved_policy
from verify_lite_wheel import verify_installed_wheel

os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
for key in ("OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "API_KEY", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
    os.environ.pop(key, None)

python = Path(sys.executable)
package = verify_installed_wheel(wheel, root, python)
stage = lab / "receipt-content"
stage.mkdir()
excerpt = "return value"
digest = sha256(excerpt.encode()).hexdigest()
receipt_route = None

def endpoint(attempt):
    log = (stage / f"serve-{attempt}.log").read_bytes()
    match = re.search(rb"App:\s*(http://127\.0\.0\.1:\d+)", log)
    assert match
    return match[1].decode() + "/api/v1/"

def agent_http(attempt, credential):
    return httpx.AsyncClient(base_url=endpoint(attempt), headers={"Authorization": "Bearer " + credential},
                             timeout=50, trust_env=False)

async def author_excerpt(attempt, credential, board, spec, version):
    async with agent_http(attempt, credential) as client:
        receipt = await _capture_policy_receipt(
            client, board, subject_type="spec", subject_id=spec, subject_version=version,
            mode="safe_excerpt", revision="fixture-version-1",
        )
        payload = {
            **_contextual_evidence_payload(), "parent_id": spec, "investigation_receipt_id": receipt["id"],
            "excerpt": excerpt, "excerpt_sha256": digest,
            "baseline_provenance": {"presence": "committed_snapshot",
                                    "workspace_state_id": receipt["workspace_state"]["workspace_state_id"]},
        }
        route = f"/boards/{board}/code-evidence"
        created = await client.post(route, json=payload)
        assert created.status_code == 201, created.text
        evidence_id = created.json()["evidence"]["id"]
        detail = await client.get(f"{route}/{evidence_id}")
        assert detail.status_code == 200, detail.text
        assert (detail.json()["excerpt"], detail.json()["excerpt_sha256"]) == (excerpt, digest)
        return payload, receipt, evidence_id, detail.json()

async def replay(attempt, credential, board, spec, version, original):
    payload, previous_receipt, identity, previous = original
    route = f"/boards/{board}/code-evidence"
    denied = {}
    async with agent_http(attempt, credential) as client:
        for name, url, body in (
            ("same_request", route, payload),
            ("fresh_request", route, {**payload, "idempotency_key": "fresh-excerpt"}),
            ("supersede", f"{route}/{identity}/supersede", {
                **payload, "idempotency_key": "supersede-excerpt", "supersession_reason": "Replace the excerpt.",
            }),
        ):
            response = await client.post(url, json=body)
            assert response.status_code == 409, response.text
            detail = response.json()["detail"]
            assert detail["code"] == "code_evidence_submission_failed"
            assert detail["details"] == {
                "reason": "excerpt_forbidden_by_receipt_content", "receipt_content": "metadata_only",
            }
            denied[name] = {"http": response.status_code, "code": detail["code"], "reason": detail["details"]["reason"]}
        receipt = await _capture_policy_receipt(
            client, board, subject_type="spec", subject_id=spec, subject_version=version,
            mode="metadata_only", revision="fixture-version-2", source_ref=previous_receipt["source_ref"],
        )
        assert receipt["generation"] == previous_receipt["generation"] + 1
        assert "safe_excerpt" not in receipt["capabilities"]
        metadata = {key: value for key, value in payload.items() if key not in ("excerpt", "excerpt_sha256")}
        metadata.update(
            investigation_receipt_id=receipt["id"], idempotency_key="metadata-evidence",
            baseline_provenance={"presence": "committed_snapshot",
                                 "workspace_state_id": receipt["workspace_state"]["workspace_state_id"]},
        )
        accepted = await client.post(route, json=metadata)
        assert accepted.status_code == 201, accepted.text
        readback = await client.get(f"{route}/{accepted.json()['evidence']['id']}")
        assert readback.status_code == 200 and readback.json().get("excerpt") is None
        assert readback.json()["excerpt_omitted_reason"] == "not_submitted"
        historical = await client.get(f"{route}/{identity}")
        assert historical.status_code == 200 and historical.json() == previous
    return {"rejected_writes": denied, "metadata_only_http": accepted.status_code,
            "excerpt_omitted_reason": "not_submitted", "historical_excerpt_unchanged": True}

with serve(python, stage, 1) as (api, _):
    control, = api("GET", "/boards")
    board = api("POST", "/boards", {"name": "Receipt content fixture"}, expect=201)["id"]
    route = f"/boards/{board}"
    api("PATCH", route, {"settings": {"require_full_context_for_critical_actions": False,
                                    "skip_cognitive_consolidation": True}})
    initial = saved_policy(api, route, {"receipt_content": "safe_excerpt"})
    spec = api("POST", route + "/specs", {"title": "Code Evidence fixture", "delivery_context": "greenfield"}, expect=201)
    agent = api("POST", "/agents", {"name": "Receipt content verifier"}, expect=201)
    credential = agent["reveal_once_secret"]
    api("POST", f"/agents/{agent['agent']['id']}/boards/{board}", expect=201)
    original = asyncio.run(author_excerpt(1, credential, board, spec["id"], spec["version"]))
    strict = saved_policy(api, route, {"receipt_content": "metadata_only"})
    assert strict == {**initial, "receipt_content": "metadata_only"}
    print("Excerpt stored under safe_excerpt. Changed Board to metadata_only.", flush=True)

with serve(python, stage, 2) as (api, _):
    assert api("GET", route)["settings"]["code_traceability"] == strict
    assert api("GET", f"/boards/{control['id']}")["settings"] == control["settings"]
    observations = asyncio.run(replay(2, credential, board, spec["id"], spec["version"], original))
    print("After restart, all three excerpt writes were refused and the metadata write passed.", flush=True)

(lab / "receipt-content.json").write_text(json.dumps({
    "wheel": package, "initial_policy": initial, "policy_read_back_after_restart": strict,
    "control_board_unchanged": True, "observed": observations,
}, indent=2) + "\n", encoding="utf-8")

