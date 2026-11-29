"""Run the release smoke through the exact historical Task Validation installation."""

import argparse
import os
from pathlib import Path
from shutil import which
import sys
import sysconfig

from replay_lite_stage_creation import ROOT, read, write
from replay_lite_story_accessibility import verify_installation
from smoke_lite_wheel import smoke
from verify_lite_standard_followups import verify_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    workdir = args.workdir.resolve()
    release = read("r5-task-threshold-labels-verification.json")
    wheel = verify_file(ROOT, release["wheel"])
    site = Path(sysconfig.get_path("purelib")).resolve()
    python = Path(sys.executable).resolve()
    if sys.prefix == sys.base_prefix or not site.is_relative_to(Path(sys.prefix).resolve()):
        raise ValueError("Use a disposable environment with the historical wheel installed")
    if which("node", path=os.defpath):
        raise ValueError("Node is available on the release smoke PATH")
    _, members, _ = verify_installation(wheel, site, release["source_commit"])
    for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
                "OKTO_PULSE_CREDENTIALS", "OKTO_PULSE_API_KEY", "DEEPLINK_URL"):
        os.environ.pop(key, None)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    result = smoke(python, workdir, startup_timeout=240)
    result["provenance"] = {"wheel_sha256": release["wheel"]["sha256"],
                            "source_commit": release["source_commit"], "installed_package_members": members,
                            "original_stores_used": False, "node_available_on_smoke_path": False}
    write(workdir / "result.json", result)
    print(f"Historical wheel passed restart and restore of {result['backup_source_files']} files")


if __name__ == "__main__":
    main()
