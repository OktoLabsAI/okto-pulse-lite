"""Verify the installed desktop and mobile stage creation comparisons."""

from hashlib import sha256
import json
from pathlib import Path

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


REPORT = Path("inventory/r5-stage-creation-visual-pair.json")
CAPTURES = Path("output/playwright/r5-stage-creation-visual-pair")
FORMS = {"story": 8, "ideation": 5, "refinement": 7, "spec": 9, "card": 6}
VIEWPORTS = {"desktop": [1440, 960], "mobile": [390, 844]}
EDITIONS = ("baseline", "lite")


def verify_stage_creation_visual_pair(root, screenshots, pinned, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    require(report["baseline"] == pinned and report["fixture"]["theme"] == "light"
            and report["fixture"]["collections_unchanged"] and report["fixture"]["writes"] == 0
            and not report["fixture"]["original_stores_used"],
            "Stage creation comparison must use the pinned tag, the same theme and untouched collections")
    require(set(report["pairs"]) == set(FORMS), "Stage creation review lacks one or more of the five forms")
    observed = {}
    if verify_artifacts:
        for proof in report["runners"]:
            source = git("show", f"{proof['commit']}:{proof['path']}").replace(b"\r\n", b"\n")
            require(sha256(source).hexdigest() == proof["sha256_lf"],
                    f"The archived stage creation runner does not match: {proof['path']}")
        for proof in (*report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, proof)
        for edition in EDITIONS:
            proof = verify_file(root, report["raw_observations"][edition])
            run = json.loads(proof.read_bytes())
            require(run["collections_unchanged"] and not run["writes"] and len(run["results"]) == 10
                    and run["original_stores_used"] is False and all(run["installed_package_members"].values()),
                    f"Incomplete stage creation run for {edition}")
            observed[edition] = {row["screenshot"]: row for row in run["results"]}

    identical = 0
    identical_crops = 0
    for form, count in FORMS.items():
        viewports = report["pairs"][form]
        require(set(viewports) == set(VIEWPORTS), f"Missing viewport for {form} form")
        for viewport, (width, height) in VIEWPORTS.items():
            pair = viewports[viewport]
            filename = f"{viewport}-new-{form}.png"
            changed = pair["pixels_changed"]
            require(pair["dimensions"] == [width, height] and 0 <= changed <= width * height
                    and (pair["bounding_box"] is None) == (changed == 0)
                    and (pair["baseline"]["sha256"] != pair["lite"]["sha256"] or changed == 0),
                    f"Invalid screenshot comparison for {filename}")
            crop = pair["form_crop"]
            x1, y1, x2, y2 = crop["bounds"]
            require(0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height
                    and crop["corner_size"] == 16 and crop["interior_pixels_changed"] == 0
                    and 0 <= crop["pixels_changed"] <= min(changed, 4 * crop["corner_size"] ** 2),
                    f"Compared form interior differs or the rounded corner count is invalid for {filename}")
            identical += int(changed == 0)
            identical_crops += int(crop["pixels_changed"] == 0)
            for edition in EDITIONS:
                image = pair[edition]
                path = (CAPTURES / edition / filename).as_posix()
                require(image["path"] == path and screenshots[path] == {
                    "width": width, "height": height, "sha256": image["sha256"],
                }, f"Stage creation capture is missing from the screenshot index for {edition} {filename}")
                controls = pair["form_controls"][edition]
                require(controls["count"] == count, f"Stage creation controls changed for {edition} {filename}")
                if verify_artifacts:
                    row = observed[edition][filename]
                    require(row["theme"] == "light" and row["dismissed"] and row["viewport"] == viewport
                            and row["heading"] == "New " + form.title()
                            and row["named_dialog"] is (edition == "lite" or form == "card")
                            and [row["width"], row["height"]] == [width, height]
                            and controls == {"count": row["fields"], "labels": row["labels"], "dialog": row["dialog"]},
                            f"Stage creation capture disagrees with Chromium for {edition} {filename}")
                    if form == "story":
                        focus = row["keyboard_focus"]
                        require(focus["inside_dialog"] is (edition == "lite") and focus["tag"] == "button"
                                and focus["label"] == ("Close story" if edition == "lite" else "New Story"),
                                f"Story's initial keyboard focus differs for {edition} {filename}")
    return {"paired_forms": len(FORMS), "viewports": len(VIEWPORTS),
            "image_pairs": len(FORMS) * len(VIEWPORTS), "identical_pairs": identical,
            "identical_form_crops": identical_crops, "identical_form_interiors": len(FORMS) * len(VIEWPORTS)}
