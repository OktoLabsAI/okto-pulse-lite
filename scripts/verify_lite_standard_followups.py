"""Verify retained case replays and authorized replacements for standard R5 tests."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_qualification import junit_identity, observe_junit, read_json, reconcile


def require(condition, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def verify_file(lab: Path, proof: dict) -> Path:
    path = lab / proof["path"]
    if path.suffix == ".whl" and not path.exists():
        digest = proof["sha256"]
        require(re.fullmatch(r"[a-f0-9]{64}", digest), f"Invalid wheel checksum: {path}")
        dist = lab / "dist"
        for folder in (dist / "historical" / digest, dist, dist / "baseline"):
            candidate = folder / path.name
            if candidate.is_file():
                with candidate.open("rb") as stream:
                    if file_digest(stream, "sha256").hexdigest() == digest:
                        return candidate.resolve()
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        require(file_digest(stream, "sha256").hexdigest() == proof["sha256"], f"Changed evidence: {path}")
    return path


def verify_replay_source(root: Path, proof: dict) -> None:
    path = proof["path"]
    if commit := proof.get("commit"):
        source = git("show", f"{commit}:{path}").replace(b"\r\n", b"\n")
    else:
        source = (root / path).read_text(encoding="utf-8").encode()
    require(sha256(source).hexdigest() == proof["sha256_lf"], f"Replay source differs from recorded evidence: {path}")


def require_pass(lab: Path, proof: dict, node: str) -> None:
    outcomes = observe_junit(verify_file(lab, proof))
    require(outcomes.get(junit_identity(node)) == ["passed"], f"No exact passing JUnit result for {node}")


def baseline_core_id(node: str) -> str:
    path, _, selector = node.partition("::")
    return "test_baseline:core:" + path.removeprefix("upstream/core/") + "#" + selector.replace("::", ".")


def verify_case(lab: Path, repo: Path, node: str, result: dict) -> str:
    require(result["outcome"] == "passed", f"Follow-up did not pass: {node}")
    reference_path = (repo / result["reference"]).resolve(strict=True)
    require(reference_path.is_relative_to(repo / "inventory"), f"Invalid reference for {node}")
    reference = read_json(reference_path)
    basis = result["basis"]
    if "junit" in result:
        executed = result["executed_node"]
        if executed != node:
            binding = reference["delegated_declarations"][baseline_core_id(node)]
            require(basis == "pinned_community_adapter_counterpart" and binding["executed_node"] == executed,
                    f"Unbound adapter counterpart for {node}")
        require_pass(lab, result["junit"], executed)
        for name in ("terminal", "log"):
            if name in result:
                verify_file(lab, result[name])
        return "adapter_counterpart" if executed != node else "passing_replay"

    require(result["authority"] == "M01/R07", f"No unified distribution authority for {node}")
    # A split-distribution test remains skipped. Its coverage comes from the
    # specific unified-wheel replacement, tied to the pinned case identity.
    proof = read_json(verify_file(lab, result["report"]))
    identity = baseline_core_id(node)
    if basis == "authorized_unified_distribution_replacement":
        binding = reference["authorized_replacement"]
        require(binding["baseline_test"] == identity and binding["authority"] == result["authority"],
                f"Unbound ownership replacement for {node}")
        require(proof["ok"] is True and proof["status"] == "passed" and "wheel" in proof["surfaces_audited"],
                f"Unified ownership gate did not pass for {node}")
        wheels = [path for path in proof["analyzed_paths"] if path.endswith(".whl")]
        require(len(wheels) == 1, f"Ownership gate does not identify one audited wheel for {node}")
        verify_file(lab, {"path": wheels[0], "sha256": result["wheel_sha256"]})
    else:
        require(basis == "authorized_unified_offline_replacement", f"Unexpected replacement for {node}")
        binding = next(
            (reference[key] for key in ("current_checkout_artifact_recheck", "current_artifact_replay")
             if key in reference and reference[key]["verified_offline_result"] == result["report"]),
            None,
        )
        require(binding is not None, f"No matching offline replay for {node}")
        require(reference["authorized_replays"][identity]["authority"] == result["authority"]
                and binding["authorized_cases"][node]["commands"] == result["validated_commands"],
                f"Unbound offline replacement for {node}")
        require(proof["wheel"] == binding["wheel"] and proof["wheel"]["sha256"] == result["wheel_sha256"],
                f"Incorrect replacement wheel for {node}")
        verify_file(lab, proof["wheel"])
        for command in result["validated_commands"]:
            observation = proof["commands"][command]
            require(observation["exit_code"] == 0, f"Replacement command {command} failed for {node}")
            verify_file(lab, observation["log"])
    return "authorized_replacement"


def verify_current_writer_pair(root: Path) -> dict:
    report = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")
    replay = report["current_installed_pair"]
    lite = read_json(root / "inventory/r5-current-generated-frontend-review.json")
    tagged = read_json(root / "inventory/r5-spec-missing-link-policy-restart.json")
    editions = replay["editions"]
    test_path = replay["test_path"]
    require(set(editions) == {"tagged", "lite"} and replay["source_commit"] == lite["source_commit"]
            and test_path == report["pinned_community"]["path"] == report["community_candidate"]["path"]
            and replay["matched_case_names"] == report["community_candidate"]["passed"],
            "The installed writer comparison does not match the recorded sources and tests")
    verify_file(root, replay["installed_package_probe"])
    expected_cases = {
        junit_identity(f"{test_path}::{case}"): ["passed"] for case in replay["matched_case_names"]
    }
    for label, commit, wheels, prefixes in (
        ("tagged", BASELINES["community"][1], tagged["tagged_wheels"].values(), ("okto_pulse/",)),
        ("lite", lite["source_commit"], [lite["wheel"]], ("core/", "pulse_lite/")),
    ):
        edition = editions[label]
        require(edition["commit"] == commit and edition["test_blob"] == git("rev-parse", f"{commit}:{test_path}").decode().strip()
                and (label == "tagged" or git("rev-parse", f"HEAD:{test_path}").decode().strip() == edition["test_blob"]),
                f"Unexpected {label} writer test source")
        files = {name: verify_file(root, proof) for name, proof in edition["artifacts"].items()}
        require(files["pytest.exit"].read_text().strip() == "0" and edition["passed"] == len(expected_cases)
                and observe_junit(files["pytest.xml"]) == expected_cases,
                f"Expected one passing {label} result per writer case")
        require(re.search(rf"\b{len(expected_cases)} passed\b", files["pytest.log"].read_text(encoding="utf-8")) is not None,
                f"Missing passing {label} writer test log")
        packages = []
        for proof in wheels:
            wheel = verify_file(root, proof)
            with ZipFile(wheel) as archive:
                members = sum(name.startswith(prefixes) and not name.endswith("/") for name in archive.namelist())
            packages.append({"wheel": wheel.name, "sha256": proof["sha256"], "members": members})
        require(read_json(files["installed.json"]) == {
            "edition": label, "packages": packages, "original_stores_used": False,
        }, f"Unexpected {label} writer installation evidence")

    expected_delegations = {
        "upstream/core/" + identity.removeprefix("test_baseline:core:").replace("#", "::"): binding["executed_node"]
        for identity, binding in report["delegated_declarations"].items()
    }
    require(replay["verified_delegated_core_cases"] == expected_delegations
            and all(junit_identity(node) in expected_cases for node in expected_delegations.values()),
            "The installed writer comparison omitted or changed delegated Core cases")
    return {"per_edition": {label: edition["passed"] for label, edition in editions.items()},
            "delegated_core_cases": len(expected_delegations), "source_commit": replay["source_commit"]}


def qualify(lab: Path, repo: Path, followup_path: Path) -> dict:
    return qualify_reconciled(reconcile(lab), lab, repo, followup_path)


def qualify_reconciled(snapshot: dict, lab: Path, repo: Path, followup_path: Path) -> dict:
    ledger_bytes = followup_path.read_bytes()
    followups = json.loads(ledger_bytes)
    require(followups["standard_candidate"] == snapshot["launch"]["candidate"],
            "Follow-ups target a different frozen qualification")
    require(followups["case_count"] == len(followups["cases"]), "Incorrect follow-up case count")
    closure = {}
    for edition, summary in snapshot["editions"].items():
        closure[edition] = {}
        for label, entry in summary["groups"].items():
            original = entry["original"]
            replay = entry.get("disk_full_replay", {})
            selected = original if entry["case_outcome_source"] == "original" else replay["result"]
            resolved = {}
            for node, status in selected["nonpassing_cases"].items():
                recorded = followups["cases"].get(node)
                if recorded and original["nonpassing_cases"].get(node) == status:
                    prior = recorded["original"]
                    require((prior["edition"], prior["group"], prior["node"], prior["outcome"])
                            == (edition, label, node, original["nonpassing_cases"][node]),
                            f"Follow-up targets the wrong original result: {node}")
                    require(verify_file(lab, prior["junit"]) == verify_file(lab, original["artifacts"]["junit"]),
                            f"Follow-up refers to another original JUnit report: {node}")
                    resolved[node] = verify_case(lab, repo, node, recorded["verification"])
                elif entry["case_outcome_source"] == "disk_full_replay":
                    key = "core_disk_full_replay_residuals" if edition == "core" else "disk_full_replay_residuals"
                    residuals = followups[key]
                    case = residuals["cases"].get(node)
                    if not case:
                        continue
                    require((residuals["edition"], residuals["group"]) == (edition, label)
                            and verify_file(lab, residuals["junit"]) == verify_file(lab, selected["artifacts"]["junit"])
                            and status == "failure", f"Residual is not bound to the disk-full replay: {node}")
                    evidence = residuals["retained_test_module"] if edition == "core" else case
                    require_pass(lab, evidence["junit"], node)
                    verify_file(lab, evidence["terminal"])
                    verify_file(lab, evidence["log"])
                    resolved[node] = "passing_replay"

            closure[edition][label] = {
                "direct_passes": selected["case_outcomes"].get("passed", 0),
                "verified_followups": resolved,
                "unresolved": {node: value for node, value in selected["nonpassing_cases"].items() if node not in resolved},
                "missing_cases": selected["missing_cases"],
                "unexpected_cases": selected["unexpected_cases"],
                "unresolved_repeated_cases": sorted(selected["repeated_observations"].keys() - resolved.keys()),
                "runner_exit_code": selected["exit_code"],
            }

    editions = {}
    for edition, groups in closure.items():
        summary = snapshot["editions"][edition]
        counts = Counter(method for result in groups.values() for method in result["verified_followups"].values())
        verified_cases = sum(item["direct_passes"] for item in groups.values()) + counts.total()
        unqualified = {
            label: result for label, result in groups.items()
            if result["unresolved"] or result["missing_cases"] or result["unexpected_cases"]
            or result["unresolved_repeated_cases"] or result["runner_exit_code"] not in (0, 1)
        }
        editions[edition] = {
            "verified_cases": verified_cases,
            "expected_cases": summary["expected_standard_cases"],
            "terminal_groups": len(groups),
            "expected_groups": summary["expected_groups"],
            "verified_followups_by_basis": dict(counts),
            "open_terminal_groups": unqualified,
            "reviewed_followup_groups": {label: result for label, result in groups.items() if result["verified_followups"]},
            "complete": len(groups) == summary["expected_groups"] and not unqualified
                        and verified_cases == summary["expected_standard_cases"],
        }
    return {
        "scope": "Coverage of the frozen standard cases, preserving separately reported direct outcomes and case-specific follow-ups.",
        "standard_candidate": snapshot["launch"]["candidate"],
        "followup_ledger": {
            "path": followup_path.relative_to(repo).as_posix(),
            "sha256": sha256(ledger_bytes).hexdigest(),
        },
        "editions": editions,
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("qualification_directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    ledger = repo / "inventory/r5-standard-case-followups.json"
    report = qualify(args.qualification_directory.resolve(), repo, ledger)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for edition, result in report["editions"].items():
        print(f"{edition}: {result['verified_cases']} of {result['expected_cases']} cases have checked evidence")


if __name__ == "__main__":
    main()
