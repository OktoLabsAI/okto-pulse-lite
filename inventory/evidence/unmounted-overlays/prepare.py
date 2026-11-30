"""Extract pinned source fixtures and record their provenance."""
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

repo, work = map(Path,sys.argv[1:3])
pins = {
    "baseline":"d2bfa4d235dfc4e522fcb94588fe9640c2795cad",
    "lite":"0c832d0fd1a48aec416eb844da0937e7380c94df",
}
components = (
    "frontend/src/components/layout/ShareBoardModal.tsx",
    "frontend/src/components/policy-compliance/PolicyWaiverDialogs.tsx",
    "frontend/src/adapters/portal/standalone.ts",
    "frontend/src/index.css",
    "frontend/package-lock.json",
)
for edition, commit in pins.items():
    folder = work/edition
    folder.mkdir()
    captured = subprocess.check_output(["git","-c","core.autocrlf=false","archive",commit,"frontend/src",
        "frontend/postcss.config.js","frontend/tailwind.config.cjs","frontend/package.json","frontend/package-lock.json"],cwd=repo)
    with tarfile.open(fileobj=io.BytesIO(captured)) as archive:
        archive.extractall(folder,filter="data")
    proof = {}
    for path in components:
        raw = subprocess.check_output(["git","show",f"{commit}:{path}"],cwd=repo)
        assert raw == (folder/path).read_bytes(), path
        proof[path] = {"git_blob":subprocess.check_output(["git","rev-parse",f"{commit}:{path}"],cwd=repo,text=True).strip(),
                       "sha256":sha256(raw).hexdigest()}
    (folder/"source.json").write_text(json.dumps({"source_commit":commit,"artifacts":proof},indent=2)+"\n",
                                    encoding="utf-8",newline="\n")
