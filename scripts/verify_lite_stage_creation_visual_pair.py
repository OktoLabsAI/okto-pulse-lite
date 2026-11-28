"""Verify the installed desktop and mobile stage creation comparisons."""

import json
from pathlib import Path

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
        for proof in (*report["runners"], *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, proof)
        for edition in EDITIONS:
            proof = verify_file(root, report["raw_observations"][edition])
            run = json.loads(proof.read_bytes())
            require(run["collections_unchanged"] and not run["writes"] and len(run["results"]) == 10,
                    f"Incomplete stage creation run for {edition}")
            observed[edition] = {row["screenshot"]: row for row in run["results"]}

    identical = 0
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
            x1, y1, x2, y2 = pair["form_crop"]["bounds"]
            require(0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height
                    and pair["form_crop"]["pixels_changed"] == 0,
                    f"Compared dialog pixels are different or outside {filename}")
            identical += int(changed == 0)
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
                            and [row["width"], row["height"]] == [width, height]
                            and controls == {"count": row["fields"], "labels": row["labels"], "dialog": row["dialog"]},
                            f"Stage creation capture disagrees with Chromium for {edition} {filename}")
    return {"paired_forms": len(FORMS), "viewports": len(VIEWPORTS),
            "image_pairs": len(FORMS) * len(VIEWPORTS), "identical_pairs": identical,
            "identical_form_crops": len(FORMS) * len(VIEWPORTS)}
