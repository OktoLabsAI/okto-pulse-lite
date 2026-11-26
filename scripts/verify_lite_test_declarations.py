"""Bind pinned pytest declarations to checked outcomes from the frozen R5 run."""

import argparse
from collections import Counter
import csv
from hashlib import file_digest
import json
from pathlib import Path
import subprocess

from verify_lite_standard_followups import qualify_reconciled, require
from verify_lite_standard_qualification import expected_shards, read_json, reconcile


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo).decode("utf-8")


def standard_outcomes(manifest: dict, collection: list[dict], edition: dict, qualification: dict):
    verified = {}
    group_for = {}
    for number, cases in enumerate(expected_shards(collection, manifest), 1):
        label = f"{number:03}"
        expected = set(cases.values())
        group_for.update(dict.fromkeys(expected, label))
        group = edition["groups"].get(label)
        if group is None:
            continue
        selected = group["original"]
        if group["case_outcome_source"] == "disk_full_replay":
            selected = group["disk_full_replay"]["result"]
        followups = qualification["reviewed_followup_groups"].get(label, {}).get("verified_followups", {})
        if selected["exit_code"] in (0, 1) and not selected["unexpected_cases"]:
            direct = expected.difference(
                selected["missing_cases"], selected["nonpassing_cases"], selected["repeated_observations"],
            )
            verified.update(dict.fromkeys(direct, "direct_pass"))
        verified.update(followups)
    require(len(verified) == qualification["verified_cases"], "Per-case evidence disagrees with the standard qualification")
    return verified, group_for


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def compare(lab: Path, repo: Path) -> tuple[list[dict], dict]:
    inventory = repo / "inventory"
    baseline_path = inventory / "test_baseline.csv"
    census_path = inventory / "r5-current-pytest-collection-census.json"
    baseline = read_csv(baseline_path)
    census = read_json(census_path)
    matrix = {row["id"]: row["disposition"] for row in read_csv(repo / "CHANGE_MATRIX.csv")}
    require(len({row["id"] for row in baseline}) == len(baseline) == census["pinned_inventory"]["declarations"],
            "Pinned test identities differ from the collection census")

    snapshot = reconcile(lab)
    qualification = qualify_reconciled(snapshot, lab, repo, inventory / "r5-standard-case-followups.json")
    frozen = snapshot["launch"]["candidate"]
    require(frozen == census["candidate"], "Pinned declaration census targets another frozen candidate")
    checkout = git(repo, "rev-parse", "HEAD").strip()
    changed_paths = git(
        repo, "diff", "--name-only", "--no-renames", "-z", frozen, checkout,
        "--", "src", "tests", "upstream/core/tests", "pyproject.toml", "uv.lock",
    )
    changed = set(changed_paths.split("\0")) - {""}

    rows = []
    editions = {}
    for name, suite in snapshot["editions"].items():
        for kind in ("manifest", "collection"):
            require(suite[kind]["sha256"] == census["editions"][name][kind]["sha256"],
                    f"The {name} {kind} differs from the pinned selector census")
        manifest = read_json(lab / suite["manifest"]["path"])
        collection = read_json(lab / suite["collection"]["path"])
        result = qualification["editions"][name]
        verified, group_for = standard_outcomes(manifest, collection, suite, result)
        collected = {}
        prefix = "upstream/core/" if name == "core" else ""
        for case in collection:
            path, separator, name_and_params = case["node"].partition("::")
            require(separator and path.startswith(prefix), f"Unrecognized {name} selector: {case['node']}")
            selector = name_and_params.partition("[")[0].replace("::", ".")
            key = (path.removeprefix(prefix), selector)
            collected.setdefault(key, []).append(case)

        counts = Counter()
        by_disposition = {}
        matched = Counter()
        for row in (row for row in baseline if row["repository"] == name):
            selected = collected.get((row["path"], row["symbol"]), [])
            standard = [case["node"] for case in selected if not case["opt_in"]]
            methods = Counter(verified[node] for node in standard if node in verified)
            status = "outside_collection"
            if selected:
                status = "opt_in_only"
            if standard:
                status = "all_standard_variants_verified" if methods.total() == len(standard) else "open_standard_variants"
            disposition = matrix[row["id"]]
            counts[status] += 1
            by_disposition.setdefault(disposition, Counter())[status] += 1
            matched.update(methods)
            groups = {group_for[node] for node in standard}
            require(len(groups) <= 1, f"A declaration spans multiple standard groups: {row['id']}")
            rows.append({
                "id": row["id"],
                "disposition": disposition,
                "status": status,
                "standard_group": next(iter(groups), ""),
                "standard_variants": len(standard),
                "verified_variants": methods.total(),
                "opt_in_variants": len(selected) - len(standard),
                "test_file_changed_since_frozen": prefix + row["path"] in changed,
            })
        reference = census["editions"][name]
        require(counts.total() == reference["pinned_declarations"] and
                counts["outside_collection"] == sum(reference["pinned_declarations_without_same_selector"].values()),
                f"The {name} declaration counts differ from the census")
        editions[name] = {
            "pinned_declarations": counts.total(),
            "declaration_statuses": dict(counts),
            "by_current_disposition": by_disposition,
            "verified_standard_variants_at_pinned_selectors": dict(matched),
            "all_verified_standard_variants": result["verified_cases"],
            "all_expected_standard_variants": result["expected_cases"],
            "terminal_standard_groups": result["terminal_groups"],
            "expected_standard_groups": result["expected_groups"],
            "collection": suite["collection"],
            "manifest": suite["manifest"],
            "terminal_group_artifacts": {
                label: {
                    "original": group["original"]["terminal"],
                    "selected_outcomes": group["case_outcome_source"],
                    **({"replay": group["disk_full_replay"]["result"]["terminal"]}
                       if group["case_outcome_source"] == "disk_full_replay" else {}),
                }
                for label, group in suite["groups"].items()
            },
        }

    require(len(rows) == len(baseline), "Some pinned declarations have no registered edition")
    return rows, {
        "scope": "Execution evidence for same-selector pinned Python declarations in the frozen standard suite. The opt-in and standalone runners have separate reports. A declaration outside this collection may have other evidence.",
        "evidence_root": lab.as_posix(),
        "frozen_commit": frozen,
        "frozen_wheel_sha256": snapshot["launch"]["wheel_sha256"],
        "compared_commit": checkout,
        "changed_backend_and_test_paths": sorted(path for path in changed if not path.startswith("src/pulse_lite/frontend_dist/")),
        "embedded_frontend_paths_changed": sum(path.startswith("src/pulse_lite/frontend_dist/") for path in changed),
        "pinned_test_inventory_sha256": digest(baseline_path),
        "collection_census_sha256": digest(census_path),
        "followup_ledger": qualification["followup_ledger"],
        "editions": editions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qualification_directory", type=Path)
    parser.add_argument("--details", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows, report = compare(args.qualification_directory.resolve(), Path(__file__).resolve().parents[1])
    with args.details.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report["declaration_results"] = {"file": args.details.name, "sha256": digest(args.details)}
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, evidence in report["editions"].items():
        print(f"{name}: {evidence['declaration_statuses']}")


if __name__ == "__main__":
    main()
