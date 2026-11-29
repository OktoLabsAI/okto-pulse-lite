"""Reconcile generated frontend replacements with tagged files and the installed wheel."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from lite_baseline_inventory import BASELINES, git, tree_files
from verify_lite_current_release_delta import DIST, PROGRESS_PAGINATION, verify_served_assets
from verify_lite_file_delta import FILE_REVIEW, FRONTEND_DIST, read_blobs
from verify_lite_standard_followups import require, verify_file


REPORT = Path("inventory/r5-current-generated-frontend-review.json")
TAGGED_DIST = "src/okto_pulse/community/frontend_dist"
RELEASE = Path(PROGRESS_PAGINATION)
VITE_HASH = re.compile(r"-[A-Za-z0-9_-]{8}(?=\.(?:js|css)$)")


def frontend_entries(commit, directory):
    prefix = directory + "/"
    return {path.removeprefix(prefix): entry for path, entry in tree_files(commit).items() if path.startswith(prefix)}


def generated_frontend_changes(candidate):
    tagged = frontend_entries(BASELINES["community"][1], TAGGED_DIST)
    current = frontend_entries(candidate, FRONTEND_DIST)
    by_stem = defaultdict(list)
    for path in sorted(current):
        by_stem[VITE_HASH.sub("", path)].append(path)
    renamed = {}
    for path in sorted(tagged.keys() - current.keys()):
        matches = by_stem[VITE_HASH.sub("", path)]
        require(len(matches) == 1 and VITE_HASH.search(path) is not None and VITE_HASH.search(matches[0]) is not None,
                f"No unique regenerated asset for {path}")
        renamed[path] = matches[0]
    require(len(set(renamed.values())) == len(renamed)
            and set(renamed.values()).isdisjoint(tagged), "Several tagged asset identities overlap in the current build")
    changed = sorted(path for path in tagged.keys() & current.keys() if tagged[path] != current[path])
    additions = sorted(current.keys() - tagged.keys() - set(renamed.values()))
    return tagged, current, {"renamed": renamed, "changed_at_same_path": changed, "added": additions}


def verify_generated_frontend(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    release = json.loads((root / RELEASE).read_bytes())
    candidate = report["source_commit"]
    dist_tree = git("rev-parse", f"{candidate}:{FRONTEND_DIST}").decode().strip()
    require(candidate == release["source_commit"] and report["wheel"] == release["wheel"]
            and report["frontend_git_tree"] == release["frontend_tree"] == dist_tree
            and git("rev-parse", f"HEAD:{FRONTEND_DIST}").decode().strip() == dist_tree,
            "Generated asset review is stale for the current embedded frontend")
    tagged, current, changes = generated_frontend_changes(candidate)
    require(report["changes"] == changes
            and changes["changed_at_same_path"] == ["index.html", "pulse-frontend-contract.json"]
            and len(changes["renamed"]) == 30 and len(changes["added"]) == 1
            and changes["added"][0].startswith("assets/mermaid-preview.generated-"),
            "Generated asset classification differs from the tagged and current trees")
    review = json.loads((root / FILE_REVIEW).read_bytes())
    asset_reviews = {
        item["id"].split(f":{TAGGED_DIST}/", 1)[1]: item for item in review["files"]
        if item["id"].startswith(f"files:community:{TAGGED_DIST}/")
    }
    expected = changes["renamed"].keys() | set(changes["changed_at_same_path"])
    require(asset_reviews.keys() == expected, "Generated frontend changes are missing their file-authority records")
    linked = {key for key, entry in entries.items() if REPORT.as_posix() in entry["evidence"]}
    require(linked == {f"files:community:{TAGGED_DIST}/{path}" for path in expected},
            "Generated frontend evidence does not match the reviewed file identities")
    for path, entry in asset_reviews.items():
        identity = f"files:community:{TAGGED_DIST}/{path}"
        original = tagged[path]
        candidate_entry = current.get(path)
        require(matrix[identity]["disposition"] == "MODIFY" and matrix[identity]["authority"] == entry["authority"]
                and entry["generated_dist_git_tree"] == dist_tree and entry["baseline_blob"] == original[1]
                and entry["baseline_mode"] == original[0]
                and entry["candidate_blob"] == (candidate_entry[1] if candidate_entry else None)
                and entry["candidate_mode"] == (candidate_entry[0] if candidate_entry else None)
                and entry["observed"] == ("changed" if candidate_entry else "destination_missing"),
                f"Stale or unapproved generated frontend review for {path}")

    counts = {"tagged_files": len(tagged), "wheel_frontend_files": len(current), "served_files": len(current) - 1,
              "renamed_generated_assets": len(changes["renamed"]), "refreshed_file_reviews": len(expected)}
    rebuild = review["verified_asset_rebuild"]
    require(report["counts"] == counts and rebuild["reverification_evidence"] == REPORT.as_posix()
            and rebuild["reverified_source_commit"] == candidate and rebuild["embedded_frontend_git_tree"] == dist_tree
            and rebuild["generated_asset_paths"] == sorted(current.keys() - tagged.keys())
            and rebuild["superseded_asset_paths"] == sorted(changes["renamed"]),
            "Generated asset totals or file-review reference differ")
    if verify_artifacts:
        runner = report["runner"]
        source = (root / runner["path"]).read_text(encoding="utf-8")
        require(sha256(source.encode()).hexdigest() == runner["sha256_lf"], "The installed asset replay runner changed")
        log = verify_file(root, report["log"]).read_text(encoding="utf-8")
        require(log.strip() == f"Verified {counts['served_files']} assets over HTTP from the installed Lite wheel",
                "The installed asset replay log does not confirm the manifest count")
        require(verify_file(root, report["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "The generated asset replay did not finish")
        response = json.loads(verify_file(root, report["served"]).read_bytes())
        server = json.loads(verify_file(root, report["fixture_terminal"]).read_bytes())
        installed = server["wheels"]["lite"]
        require(response["wheel"] == release["wheel"] and response["original_stores_used"] is False
                and response["server"] == server and server["original_stores_used"] is False
                and installed["sha256"] == release["wheel"]["sha256"] and installed["members"] > 0
                and all(record["status"] == 200 for record in response["served_files"].values()),
                "The asset responses did not come from the reviewed installed release")
        blobs = read_blobs({entry[1] for entry in current.values()})
        with ZipFile(verify_file(root, report["wheel"])) as wheel:
            require({name.removeprefix(DIST) for name in wheel.namelist() if name.startswith(DIST)} == current.keys()
                    and all(wheel.read(DIST + path) == blobs[entry[1]] for path, entry in current.items()),
                    "The wheel frontend differs from the exact reviewed Git tree")
            verify_served_assets(wheel, response["served_files"], counts["served_files"])
    return counts
