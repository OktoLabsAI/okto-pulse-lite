"""Recover the audited Excalidraw wheel from its two locally retained inputs."""

from argparse import ArgumentParser
from base64 import urlsafe_b64encode
from copy import copy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from verify_lite_current_release_delta import DIST, DIST_INFO, REPORT, compare_wheels
from verify_lite_standard_followups import require, verify_file


def recover(root: Path, rebuilt_path: Path) -> Path:
    audit = json.loads((root / REPORT).read_bytes())
    previous_path = verify_file(root, audit["previous_wheel"])
    current = audit["current_wheel"]
    output_sha256 = current["sha256"]
    output_path = root / "dist" / "historical" / output_sha256 / Path(current["path"]).name
    metadata = {DIST_INFO + filename for filename in ("METADATA", "WHEEL", "RECORD")}
    record = DIST_INFO + "RECORD"

    output = BytesIO()
    with ZipFile(previous_path) as previous, ZipFile(rebuilt_path) as rebuilt, ZipFile(output, "w") as archive:
        before = {name for name in previous.namelist() if name not in metadata and not name.startswith(DIST)}
        after = {name for name in rebuilt.namelist() if name not in metadata and not name.startswith(DIST)}
        require(before == after, "Rebuilt wheel member names differ outside frontend and generated metadata")
        rows = []
        for info in rebuilt.infolist():
            name = info.filename
            data = rebuilt.read(name)
            if name == record:
                require(info == rebuilt.infolist()[-1], "Expected RECORD at the end of the rebuilt wheel")
                data = ("\n".join([*rows, f"{name},,"]) + "\n").encode()
            else:
                if name in before:
                    original = previous.read(name)
                    require(original.replace(b"\r\n", b"\n") == data.replace(b"\r\n", b"\n"),
                            f"Rebuilt wheel changed a member beyond line endings: {name}")
                    data = original
                digest = urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
                rows.append(f"{name},sha256={digest},{len(data)}")
            archive.writestr(copy(info), data, compresslevel=6)

    package = output.getvalue()
    require(sha256(package).hexdigest() == output_sha256, "Reconstructed wheel does not match the historical SHA-256")
    require(compare_wheels(previous_path, BytesIO(package)) == audit["backend_payload"],
            "Reconstructed wheel does not match the audited member comparison")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        verify_file(root, {"path": str(output_path), "sha256": output_sha256})
    else:
        with output_path.open("xb") as stream:
            stream.write(package)
    return output_path


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("rebuilt_wheel", type=Path)
    args = parser.parse_args()
    print(recover(Path(__file__).resolve().parents[1], args.rebuilt_wheel))
