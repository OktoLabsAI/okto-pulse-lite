"""Reproduce the two historical Lite wheels whose committed frontend differs."""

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
    "threshold": ("r5-task-threshold-labels-verification.json", "source_commit"),
    "lineage": ("r5-lineage-node-keyboard-verification.json", "product_commit"),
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


def pack(archive, bundle):
    entries = archive.infolist()
    frontend = [entry for entry in entries if entry.filename.startswith(BUNDLE_PREFIX)]
    start = entries.index(frontend[0])
    if entries[start:start + len(frontend)] != frontend:
        raise ValueError("Wheel frontend files are unexpectedly interleaved")
    replacements = []
    for name in bundle:
        entry = copy(frontend[0])
        entry.filename = entry.orig_filename = name
        replacements.append(entry)
    entries[start:start + len(frontend)] = replacements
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
            data = bundle[name] if name.startswith(BUNDLE_PREFIX) else archive.read(name)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roles", choices=tuple(REPORTS), nargs="+")
    args = parser.parse_args()
    inventory = ROOT / "inventory"
    release = read_json(inventory / "r5-stage-creation-visual-pair.json")
    current = release["lite_source_commit"]
    reference = verify_file(ROOT, release["lite_wheel"])
    with ZipFile(reference) as archive:
        calibration = pack(archive, frontend_members(current))
        if sha256(calibration).hexdigest() != release["lite_wheel"]["sha256"]:
            raise ValueError(
                f"Unable to reproduce the reference wheel with Python {sys.version.split()[0]} and {zlib.ZLIB_RUNTIME_VERSION}"
            )
        for role in args.roles:
            report_name, commit_key = REPORTS[role]
            report = read_json(inventory / report_name)
            commit = report[commit_key]
            if git("diff", "--name-only", commit, current, "--", *PACKAGE_PATHS, f":(exclude){FRONTEND_DIST}/**"):
                raise ValueError(f"The {role} wheel also changed files outside the frontend")
            data = pack(archive, frontend_members(commit))
            digest = sha256(data).hexdigest()
            if digest != report["wheel"]["sha256"]:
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
            print(json.dumps({"role": role, "commit": commit, "path": path.relative_to(ROOT).as_posix(),
                              "sha256": digest, "reference_sha256": release["lite_wheel"]["sha256"],
                              "python": sys.version.split()[0], "zlib": zlib.ZLIB_RUNTIME_VERSION}))


if __name__ == "__main__":
    main()
