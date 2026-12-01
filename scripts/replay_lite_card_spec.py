"""Run the recovered Card and Spec REST scenarios against disposable installed stores."""

from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from replay_lite_preset_pair import server
from replay_lite_requirement_lint import store_integrity
from replay_lite_stage_creation import ROOT, read, write
from replay_lite_stage_rest import verify_packages
from verify_lite_standard_followups import verify_file


OLD_HELPER = 'sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")'


def prepare_runner(report, output):
    proofs = {Path(proof["path"]).name: proof for proof in report["runners"]}
    helper = verify_file(ROOT, proofs["stage_replay.py"])
    (output / helper.name).write_bytes(helper.read_bytes())
    source = verify_file(ROOT, proofs["replay.py"]).read_text(encoding="utf-8-sig")
    if source.count(OLD_HELPER) != 1:
        raise ValueError("The recovered Card and Spec runner references an unexpected helper")
    runner = output / "replay.py"
    runner.write_text(source.replace(OLD_HELPER, ""), encoding="utf-8", newline="\n")
    return runner


def run(edition, output, report):
    runtime = verify_packages(edition, {**report, "wheel_sha256": report["lite_wheel"]["sha256"]})
    runner = prepare_runner(report, output)
    directory = output / edition
    directory.mkdir()
    for number, phase in enumerate(("exercise", "restart"), start=1):
        with server(edition, directory, number) as origin:
            write(directory / f"ready-{number}.json", {"origin": origin})
            with (directory / f"{phase}.log").open("wb") as log:
                subprocess.run([sys.executable, "-E", "-s", "-B", str(runner), edition, phase, "main"],
                               cwd=output, stdout=log, stderr=subprocess.STDOUT, timeout=600, check=True)
        if store_integrity(directory) != "ok":
            raise ValueError(f"SQLite integrity failed after the {phase} phase")
    write(directory / "observed.json", {"edition": edition, "installed": runtime,
                                        "original_stores_used": False, "sqlite_integrity": "ok"})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Use a disposable directory outside the checkout")
    output.mkdir(parents=True)
    report = read("r5-card-spec-native-rest-replay.json")
    run(args.edition, output, report)
    print(f"{args.edition}: captured four Card and Spec groups before and after restart", flush=True)


if __name__ == "__main__":
    main()
