"""Reproduce historical Lite wheels from their committed package bytes."""

import argparse
from base64 import urlsafe_b64encode
from copy import copy
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path, PurePosixPath
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZIP_DEFLATED
import zlib

from lite_baseline_inventory import ROOT, git, tree_files
from verify_lite_file_delta import FRONTEND_DIST, read_blobs
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import read_json


BUNDLE_PREFIX = "pulse_lite/frontend_dist/"
REPORTS = {
    "threshold": ("r5-task-threshold-labels-verification.json", "source_commit", ("wheel", "sha256")),
    "lineage": ("r5-lineage-node-keyboard-verification.json", "product_commit", ("wheel", "sha256")),
    "analytics": ("r5-analytics-transport-replay.json", "lite_wheel_build_commit", ("lite_wheel", "wheel_sha256")),
    "stage": ("r5-stage-rest-knowledge-qa-replay.json", "wheel_source_commit", ("wheel_sha256",)),
    "kg-health": ("r5-kg-health-parity-probe-verification.json", "candidate_commit", ("wheel", "wheel_sha256")),
    "story-intake": ("r5-story-intake-rest-replay.json", "lite_source_commit", ("lite_wheel", "sha256")),
    "preset-manifest": ("r5-spec-preset-manifest-verification.json", "candidate_commit", ("wheels", "after", "sha256")),
    "cold-board-delete": ("r5-cold-board-delete-fix.json", "lite_source_commit", ("lite_wheel", "sha256")),
    "execution-credential": ("r5-target-execution-credential-replay.json", "lite_source_commit", ("lite_wheel", "sha256")),
    "target-receipt-previous": ("r5-target-receipt-rest-admission.json", "previous_source", ("previous_wheel", "sha256")),
    "target-receipt": ("r5-target-receipt-rest-admission.json", "source_commit", ("wheel", "sha256")),
    "startup-keyboard": ("r5-startup-metrics-keyboard-verification.json", "corrected_source_commit", ("wheel", "wheel_sha256")),
    "stage-creation-keyboard": ("r5-stage-creation-keyboard-verification.json", "corrected_source_commit", ("wheel", "wheel_sha256")),
    "code-evidence-remediation": ("r5-code-evidence-remediation-verification.json", "source_commit", ("after", "wheel", "wheel_sha256")),
    "guide-clipboard": ("r5-guide-clipboard-verification.json", "product_commit", ("wheel", "sha256")),
    "lineage-wheel-qualification": ("r5-lineage-wheel-release-qualification.json", "source_commit", ("wheel", "sha256")),
}
BACKEND_CHANGE_ROLES = {
    "analytics", "stage", "kg-health", "story-intake", "preset-manifest", "cold-board-delete",
    "target-receipt-previous", "startup-keyboard", "stage-creation-keyboard", "code-evidence-remediation", "guide-clipboard",
    "lineage-wheel-qualification",
}
PACKAGE_PATHS = ("src/core", "src/pulse_lite", "contracts/migration", "README.md", "LICENSE",
                 "CLA.md", "TRADEMARKS.md", "pyproject.toml")


def frontend_members(commit):
    tree = tree_files(commit)
    prefix = FRONTEND_DIST + "/"
    files = {path.removeprefix(prefix): blob for path, (_, blob, _) in tree.items() if path.startswith(prefix)}
    blobs = read_blobs(set(files.values()))
    # Hatchling adds files in each directory before descending into its children.
    ordered = sorted(files, key=lambda path: (PurePosixPath(path).parent.parts, PurePosixPath(path).name))
    return {BUNDLE_PREFIX + path: blobs[files[path]] for path in ordered}


def pack(archive, bundle, replacements=None):
    replacements = replacements or {}
    entries = [entry for entry in archive.infolist()
               if entry.filename not in replacements or replacements[entry.filename] is not None]
    frontend = [entry for entry in entries if entry.filename.startswith(BUNDLE_PREFIX)]
    start = entries.index(frontend[0])
    if entries[start:start + len(frontend)] != frontend:
        raise ValueError("Wheel frontend files are unexpectedly interleaved")
    frontend_entries = []
    for name in bundle:
        entry = copy(frontend[0])
        entry.filename = entry.orig_filename = name
        frontend_entries.append(entry)
    entries[start:start + len(frontend)] = frontend_entries
    record, = [entry.filename for entry in entries if entry.filename.endswith(".dist-info/RECORD")]
    rows = StringIO(newline="")
    writer = csv.writer(rows, lineterminator="\n")
    result = BytesIO()
    with ZipFile(result, "w", compression=ZIP_DEFLATED) as output:
        for entry in entries:
            name = entry.filename
            if name == record:
                writer.writerow((name, "", ""))
                output.writestr(copy(entry), rows.getvalue().encode())
                continue
            if name.startswith(BUNDLE_PREFIX):
                data = bundle[name]
            elif name in replacements:
                data = replacements[name]
            else:
                data = archive.read(name)
            digest = urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
            writer.writerow((name, f"sha256={digest}", len(data)))
            if ".dist-info/" in name:
                output.writestr(copy(entry), data)
                continue
            member = copy(entry)
            member.file_size = len(data)
            # Hatchling's file writer feeds its compressor 16 KiB at a time.
            with output.open(member, "w") as stream:
                for offset in range(0, len(data), 16384):
                    stream.write(data[offset:offset + 16384])
    return result.getvalue()


def backend_replacements(archive, commit, reference_commit, paths):
    old, reference = tree_files(commit), tree_files(reference_commit)
    if any(not path.startswith(("src/core/", "src/pulse_lite/")) or path not in reference for path in paths):
        raise ValueError("The backend diff changes the archive layout or adds a historical package member")
    blobs = read_blobs({tree[path][1] for tree in (old, reference) for path in paths if path in tree})
    replacements = {}
    for path in paths:
        member = path.removeprefix("src/")
        reference_bytes = blobs[reference[path][1]]
        archived = archive.read(member)
        if archived == reference_bytes:
            convert_crlf = False
        elif b"\r\n" not in reference_bytes and archived == reference_bytes.replace(b"\n", b"\r\n"):
            convert_crlf = True
        else:
            raise ValueError(f"The reference archive differs from the committed backend input: {path}")
        if path not in old:
            replacements[member] = None
            continue
        source_bytes = blobs[old[path][1]]
        replacements[member] = source_bytes.replace(b"\n", b"\r\n") if convert_crlf else source_bytes
    return replacements


def rebuild(role):
    inventory = ROOT / "inventory"
    legacy_packaging = role == "execution-credential"
    reference_report = "r5-cold-board-delete-fix.json" if legacy_packaging else "r5-stage-creation-visual-pair.json"
    release = read_json(inventory / reference_report)
    current, reference_proof = release["lite_source_commit"], release["lite_wheel"]
    reference = verify_file(ROOT, reference_proof)
    report_name, commit_key, digest_fields = REPORTS[role]
    report = read_json(inventory / report_name)
    commit = report[commit_key]
    changed = list(filter(None, git(
        "diff", "--name-only", "-z", commit, current, "--", *PACKAGE_PATHS, f":(exclude){FRONTEND_DIST}/**",
    ).decode().split("\0")))
    if changed and role not in BACKEND_CHANGE_ROLES:
        raise ValueError(f"The {role} wheel also changed files outside the frontend")
    with ZipFile(reference) as archive:
        if not legacy_packaging and sha256(pack(archive, frontend_members(current))).hexdigest() != reference_proof["sha256"]:
            raise ValueError(
                f"Unable to reproduce the reference wheel with Python {sys.version.split()[0]} and {zlib.ZLIB_RUNTIME_VERSION}"
            )
        replacements = backend_replacements(archive, commit, current, changed) if changed else {}
        if legacy_packaging:
            # The original release used Hatchling 1.29.0 with CPython 3.13.1.
            for name, newer, older in (
                ("METADATA", b"Metadata-Version: 2.5\n", b"Metadata-Version: 2.4\n"),
                ("WHEEL", b"Generator: hatchling 1.33.0\n", b"Generator: hatchling 1.29.0\n"),
            ):
                member, = (entry for entry in archive.namelist() if entry.endswith(".dist-info/" + name))
                original = archive.read(member)
                if original.count(newer) != 1:
                    raise ValueError(f"Unexpected packaging metadata in {member}")
                replacements[member] = original.replace(newer, older, 1)
        data = pack(archive, frontend_members(commit), replacements)
    digest = sha256(data).hexdigest()
    expected = report
    for field in digest_fields:
        expected = expected[field]
    if digest != expected:
        raise ValueError(f"Unable to reproduce the {role} wheel: {digest}")
    path = ROOT / "dist" / "historical" / digest / reference.name
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return {"role": role, "commit": commit, "path": path.relative_to(ROOT).as_posix(),
            "sha256": digest, "reference_sha256": reference_proof["sha256"],
            "python": sys.version.split()[0], "zlib": zlib.ZLIB_RUNTIME_VERSION}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roles", choices=tuple(REPORTS), nargs="+")
    args = parser.parse_args()
    for role in args.roles:
        print(json.dumps(rebuild(role)))


if __name__ == "__main__":
    main()
