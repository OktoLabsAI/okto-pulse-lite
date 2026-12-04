"""Refresh the acceptance requirements from the plan and its addendum."""

from __future__ import annotations

import csv
import re

from lite_baseline_inventory import ROOT, write_csv


def requirements() -> list[tuple[str, str]]:
    plan = (ROOT / "PLAN.md").read_text(encoding="utf-8")
    initial = plan.split("## 15.", 1)[1].split("## 16.", 1)[0]
    cases = re.findall(r"\*\*(A\d\d)\*\*\s+(.*?)(?=;\s*\*\*A|\n|$)", initial)

    addendum = (ROOT / "PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md").read_text(encoding="utf-8")
    extension = addendum.split("### Critérios de aceite incrementais", 1)[1].split("## 9.", 1)[0]
    cases += re.findall(r"^- \*\*(A\d\d)\*\* (.+)$", extension, re.MULTILINE)
    if [identifier for identifier, _ in cases] != [f"A{number:02d}" for number in range(1, 93)]:
        raise ValueError("Expected ordered requirements A01–A92 from the plan and its addendum")
    return cases


def main() -> None:
    cases = requirements()
    path = ROOT / "inventory" / "acceptance-cases.csv"
    evidence = {}
    if path.exists():
        valid_ids = {identifier for identifier, _ in cases}
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                identifier = row["id"]
                if identifier not in valid_ids or identifier in evidence:
                    raise ValueError(f"Unexpected or duplicate acceptance ID {identifier}")
                evidence[identifier] = row["status"], row["evidence"]
    rows = []
    for identifier, requirement in cases:
        status, source = evidence.get(identifier, ("PENDING", ""))
        rows.append({
            "id": identifier,
            "requirement": requirement.strip(),
            "status": status,
            "evidence": source,
        })
    write_csv(path, "id requirement status evidence", rows)


if __name__ == "__main__":
    main()
