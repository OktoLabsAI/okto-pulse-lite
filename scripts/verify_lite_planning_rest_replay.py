"""Verify paired HTTP replays for Card collaboration, Knowledge and Spec structure."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID

from lite_baseline_inventory import git
from verify_lite_rest_regressions import contract_only_operations_at, installed_members, verify_replayed_test_plan
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit


EVIDENCE = Path("inventory/r5-card-spec-native-rest-replay.json")
GROUPS = {"collaboration", "dependencies", "knowledge", "structure"}


def digest(value, *, ascii_only=False):
    canonical = json.dumps(value, ensure_ascii=ascii_only, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def card_scenario_fingerprint(card):
    if card.get("test_scenario_ids"):
        raise ValueError("The collaboration fixture must have no linked scenarios")
    return digest(["card-scenario-source/v1", card["board_id"], card["id"], card["spec_id"], True, [], []],
                  ascii_only=True)


def knowledge_fingerprint(record):
    return digest({field: record[field] for field in ("id", "title", "description", "content", "mime_type")})


def planning_cases(group, exercise, restart, normalize):
    if exercise["outcome"] != "passed" or restart["outcome"] != "passed":
        raise ValueError(f"Card and Spec replay did not complete: {group}")
    raw = deepcopy(exercise["cases"])
    readbacks = {name + ".restart": raw[name] for name in exercise["readbacks"]}
    if restart["cases"] != readbacks or exercise["ids"] != restart["ids"] or raw.keys() & readbacks.keys():
        raise ValueError(f"Restart reads differ from the persisted {group} responses")
    raw.update(deepcopy(readbacks))
    identifiers = dict(exercise["ids"])
    if group == "knowledge":
        detail = raw["knowledge.knowledge.detail"]["body"]
        generated = detail["knowledge_assignment"]["assignment_id"]
        uuid = UUID(generated.removeprefix("kbasg_"))
        if generated != "kbasg_" + uuid.hex or uuid.version != 4:
            raise ValueError("Knowledge assignment did not return its generated stable identity")
        identifiers[generated] = "knowledge:assignment"
    result = normalize(raw, identifiers)
    for name, case in result.items():
        original_name = name.removesuffix(".restart")
        origin = raw[name]["body"]
        body = case["body"]
        if original_name == "collaboration.readback":
            context = origin["scenario_reference_context"]
            if context["source_fingerprint"] != card_scenario_fingerprint(origin) or context["findings"]:
                raise ValueError("Card context fingerprint does not match the empty scenario fixture")
            body["scenario_reference_context"]["source_fingerprint"] = card_scenario_fingerprint(body)
        if original_name in {"knowledge.knowledge.detail", "knowledge.knowledge.list"}:
            source = origin["knowledge"][0] if "knowledge" in origin else origin
            target = body["knowledge"][0] if "knowledge" in body else body
            canonical = knowledge_fingerprint(source)
            if source["content_hash"] != canonical or source["source_content_sha256"] != canonical:
                raise ValueError("Card Knowledge digest does not match the retained content envelope")
            if target["knowledge_assignment"]["assignment_id"] != "<knowledge:assignment>":
                raise ValueError("Card Knowledge detail and list refer to different assignments")
            target["content_hash"] = target["source_content_sha256"] = knowledge_fingerprint(target)
        if original_name in {"structure.structure.card", "structure.structure.spec"}:
            actual_nodes = raw["structure.structure.spec"]["body"]["nodes"]
            if origin["digest"] != digest(actual_nodes):
                raise ValueError("Project structure digest does not describe its canonical nodes")
            body["digest"] = digest(result["structure.structure.spec"]["body"]["nodes"])
    return {
        name: {
            "operation": f"{case['method']}:{case['route']}", "status": case["status"],
            "response_sha256": digest(case),
        }
        for name, case in result.items()
    }


def verify_qualified_planning_tests(root, report, fresh):
    for proof in fresh["runners"].values():
        verify_file(root, proof)
    plan = verify_replayed_test_plan(root, fresh["selection"], report["lite_source_commit"], report["lite_wheel"],
                                    selector_key="suites")
    if plan.keys() != report["test_suites"].keys() or fresh["test_suites"].keys() != plan.keys():
        raise ValueError("The Card and Spec test replay missed an original suite")
    for suite, artifacts in fresh["test_suites"].items():
        verify_file(root, artifacts["log"])
        outcomes = observe_junit(verify_file(root, artifacts["junit"]))
        modules = {junit_identity(selector.partition("::")[0])[0] for selector in plan[suite]}
        if ({module for module, _ in outcomes} != modules
                or verify_file(root, artifacts["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
            raise ValueError(f"The Card and Spec test replay changed the {suite} selection")
    installed = json.loads(verify_file(root, fresh["test_suites"]["installed"]["capture"]).read_bytes())
    if installed["suite"] != [selector.removeprefix("tests/") for selector in plan["installed"]]:
        raise ValueError("The installed Card and Spec observer used different selectors")


def verify_qualified_planning_observations(root, report, fresh, normalize):
    verify_file(root, fresh["runner"])
    wheels = {"tagged": list(report["tagged_wheels"].values()), "lite": [report["lite_wheel"]]}
    if fresh["observations"].keys() != wheels.keys() or fresh["runtime"].keys() != wheels.keys():
        raise ValueError("The Card and Spec replay needs both installed editions")
    expected = report["paired_cases"]
    for edition, groups in fresh["observations"].items():
        metadata = json.loads(verify_file(root, fresh["runtime"][edition]).read_bytes())
        if metadata != {"edition": edition, "installed": installed_members(root, wheels[edition]),
                        "original_stores_used": False, "sqlite_integrity": "ok"} or set(groups) != GROUPS:
            raise ValueError(f"The Card and Spec runtime differs for {edition}")
        reproduced = {}
        for group, proofs in groups.items():
            exercise, restart = (json.loads(verify_file(root, proofs[key]).read_bytes())
                                 for key in ("exercise", "restart"))
            reproduced.update(planning_cases(group, exercise, restart, normalize))
        if reproduced != expected:
            differing = sorted(name for name in expected.keys() | reproduced.keys() if expected.get(name) != reproduced.get(name))
            raise ValueError(f"The installed Card and Spec response fingerprints differ for {edition}: {differing}")


def verify_planning_rest_replay(root, routes, entries, normalize, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    preceding = json.loads((root / "inventory/r5-spec-preset-manifest-verification.json").read_bytes())
    story = json.loads((root / "inventory/r5-story-intake-rest-replay.json").read_bytes())
    if (report["lite_wheel"] != preceding["wheels"]["after"]
            or report["lite_source_commit"] != preceding["candidate_commit"]
            or report["tagged_wheels"] != story["tagged_wheels"] or report["tags"] != story["tags"]):
        raise ValueError("Card and Spec replay does not use the frozen comparison wheels")
    if set(report["observations"]) != {"tagged", "lite"} or any(
        set(groups) != GROUPS for groups in report["observations"].values()
    ):
        raise ValueError("Card and Spec replay did not cover the four groups in both editions")
    cases = report["paired_cases"]
    paired = {case["operation"] for case in cases.values()}
    restarts = {name for name in cases if name.endswith(".restart")}
    if len(cases) != 55 or len(paired) != 17 or len(restarts) != 11 or any(
        cases[name] != cases[name.removesuffix(".restart")] for name in restarts
    ):
        raise ValueError("Card and Spec parity cases or restart observations are incomplete")
    if any(cases[name]["status"] != status for name, status in {
        "dependencies.add.reverse_cycle": 409, "dependencies.add.cross_board": 404,
        "dependencies.delete.current": 204, "collaboration.reply.invalid": 422,
        "collaboration.reply.replace": 200, "collaboration.qa.answer": 200,
        "knowledge.knowledge.download": 200, "knowledge.download.sibling": 404,
        "structure.structure.replay": 200, "structure.structure.stale": 409,
        "structure.validation.current_pending": 200,
    }.items()):
        raise ValueError("Card and Spec replay omitted one of its required REST behaviors")
    installed = report["installed_witnesses"]
    source = report["source_witnesses"]
    supplemental = {record["operation"] for record in (*installed, *source)}
    linked = {f"api_routes:community:{operation}" for operation in paired | supplemental}
    actual = {key for key, row in entries.items() if EVIDENCE.as_posix() in row["evidence"]}
    coverage = report["coverage"]
    prior = contract_only_operations_at(coverage["input_commit"])
    newly_qualified = linked & prior
    if (actual != linked or not linked <= routes.keys() or coverage["linked_operations"] != sorted(linked)
            or coverage["newly_qualified"] != sorted(newly_qualified)
            or len(prior) != preceding["coverage"]["remaining_contract_only_total"]
            or coverage["remaining_contract_only_total"] != len(prior) - len(newly_qualified)):
        raise ValueError("Card and Spec replay coverage differs from the pinned inventory")
    if verify_artifacts:
        for proof in (report["lite_wheel"], *report["tagged_wheels"].values(), *report["runners"]):
            verify_file(root, proof)
        fresh = report.get("qualified_replay")
        if fresh:
            verify_qualified_planning_observations(root, report, fresh, normalize)
            verify_qualified_planning_tests(root, report, fresh)
            test_proofs = fresh["test_suites"]
        else:
            test_proofs = report["test_suites"]
            for edition, groups in report["observations"].items():
                reproduced = {}
                for group, proofs in groups.items():
                    exercise, restart = (json.loads(verify_file(root, proofs[key]).read_bytes())
                                         for key in ("exercise", "restart"))
                    reproduced.update(planning_cases(group, exercise, restart, normalize))
                if reproduced != cases:
                    raise ValueError(f"Card and Spec response fingerprints differ for {edition}")
        all_tests = {}
        for suite, artifacts in test_proofs.items():
            outcomes = observe_junit(verify_file(root, artifacts["junit"]))
            if len(outcomes) != report["test_suites"][suite]["passed"] or any(
                result != ["passed"] for result in outcomes.values()
            ):
                raise ValueError(f"Card and Spec test suite differs from its recorded outcomes: {suite}")
            all_tests[suite] = outcomes
        observed = json.loads(verify_file(root, test_proofs["installed"]["capture"]).read_bytes())
        if observed["exit"] != 0:
            raise ValueError("The installed Card and Spec tests did not finish successfully")
        for witness in (*installed, *source):
            proof = witness["test_source"]
            if fresh:
                data = git("show", f"{report['lite_source_commit']}:{proof['path']}").replace(b"\r\n", b"\n")
                if proof["sha256"] not in {sha256(data).hexdigest(), sha256(data.replace(b"\n", b"\r\n")).hexdigest()}:
                    raise ValueError(f"The Card and Spec witness source differs for {proof['path']}")
            else:
                verify_file(root, proof)
            case = proof["path"] + "::" + witness["test"]
            if all_tests[witness["suite"]].get(junit_identity(case)) != ["passed"]:
                raise ValueError(f"No passing result for the cited Card or Spec witness: {case}")
        for witness in installed:
            node = Path(witness["test_source"]["path"]).stem + "::" + witness["test"]
            statuses = Counter(row["status"] for row in observed["cases"][node]
                               if row["operation"] == witness["operation"] and row["requests"] > 0)
            if sorted(statuses) != witness["http_statuses"]:
                raise ValueError(f"The installed test did not dispatch the cited operation: {node}")
    return {
        "paired_operations": len(paired), "paired_cases": len(cases), "restart_reads_per_edition": len(restarts),
        "linked_operations": len(linked), "newly_qualified_operations": len(newly_qualified),
        "remaining_contract_only_operations": coverage["remaining_contract_only_total"],
        "installed_test_passes": report["test_suites"]["installed"]["passed"],
    }
