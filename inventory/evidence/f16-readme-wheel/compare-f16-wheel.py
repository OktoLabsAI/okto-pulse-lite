from email.parser import BytesParser
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

root, lab = map(Path, sys.argv[1:])
sys.path.insert(0, str(root / "scripts"))
from verify_lite_wheel import verify_wheel_archive

filename = "okto_pulse_lite-0.4.3-py3-none-any.whl"
prior = root / "dist" / filename
current = lab / "wheel" / filename

def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()

assert digest(prior) == "5d62f2b2aff4573d689edd648571c0065ff510a5bd32da40081ca0b876db1a13"
with ZipFile(prior) as before, ZipFile(current) as after:
    proof = verify_wheel_archive(after, root)
    assert proof == verify_wheel_archive(before, root)
    assert set(before.namelist()) == set(after.namelist())
    changes = {name for name in before.namelist() if before.read(name) != after.read(name)}
    dist_info = proof["record_path"].rsplit("/", 1)[0]
    metadata_path = dist_info + "/METADATA"
    assert {metadata_path, proof["record_path"]} <= changes <= {
        metadata_path, proof["record_path"], dist_info + "/WHEEL"
    }
    old_metadata = BytesParser().parsebytes(before.read(metadata_path))
    new_metadata = BytesParser().parsebytes(after.read(metadata_path))
    headers_changed = {
        key for key in set(old_metadata.keys()) | set(new_metadata.keys())
        if old_metadata.get_all(key) != new_metadata.get_all(key)
    }
    assert headers_changed <= {"Metadata-Version"}, headers_changed
    old_readme = subprocess.check_output(["git", "show", "9ef65d8a:README.md"], cwd=root).decode()
    new_readme = (root / "README.md").read_text(encoding="utf-8")
    assert before.read(metadata_path).decode("utf-8").split("\n\n", 1)[1].replace("\r\n", "\n").strip() == old_readme.strip()
    assert after.read(metadata_path).decode("utf-8").split("\n\n", 1)[1].replace("\r\n", "\n").strip() == new_readme.strip()
    if dist_info + "/WHEEL" in changes:
        old_headers, new_headers = [BytesParser().parsebytes(wheel.read(dist_info + "/WHEEL")) for wheel in (before, after)]
        changes_in_wheel = {key for key in set(old_headers.keys()) | set(new_headers.keys())
                            if old_headers.get_all(key) != new_headers.get_all(key)}
        assert changes_in_wheel == {"Generator"}, changes_in_wheel
result = {
    "scope": "Rebuild the Lite wheel after the F16 README correction and compare the package against the previously qualified wheel and source.",
    "before_wheel_sha256": digest(prior),
    "after_wheel_sha256": digest(current),
    "package_members": proof["source_member_count"],
    "identical_payload_sha256": proof["payload_sha256"],
    "changed_archive_members": sorted(changes),
    "changed_metadata_headers": sorted(headers_changed),
    "metadata_readme_matches_git_before_and_checkout_after": True,
}
(lab / "wheel-comparison.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result))


