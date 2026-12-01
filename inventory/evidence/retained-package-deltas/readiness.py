from pathlib import Path
import json
import runpy
import shutil
import sys

repo, qa = map(Path, sys.argv[1:3])
edition, case = sys.argv[3:5]
assert edition in {"tagged", "lite"} and case in {"benchmark", "stress", "odd"}
root = qa / f"{edition}-{case}/scripts"
root.mkdir(parents=True, exist_ok=False)
scripts = repo / ("../validation/repos/okto-pulse/scripts" if edition == "tagged" else "scripts")
site = (repo / f"../qa-r5-package-deltas-1796084574099/{edition}-site").resolve()
for name in ("benchmark_readiness_fixture.py", "stress_readiness_fixture.py"):
    shutil.copyfile(scripts / name, root / name)
sys.path[:0] = [str(root), str(site)]
target = root / ("stress_readiness_fixture.py" if case == "stress" else "benchmark_readiness_fixture.py")
if edition == "tagged":
    import okto_pulse.community.adapters.current_relational_schema as schema
else:
    import pulse_lite.adapters.current_relational_schema as schema
assert Path(schema.__file__).resolve().is_relative_to(site)
shared = ["--specs", "2", "--cards", "3" if case == "odd" else "4", "--obligations", "3",
          "--scenarios", "3", "--facts", "20", "--history", "3", "--fixture-profile", "simple"]
args = (["--mode", "persisted", "--read-surface", "service", "--duration-seconds", "3",
         "--reads-per-second", "4", "--writes-per-second", "0", "--clients", "2",
         "--resource-sample-seconds", "0", "--output", str(qa / f"{edition}-stress.json")]
        if case == "stress" else ["--reads", "3", "--projection-timeout", "90"])
sys.argv = [str(target), *shared, *args]
if case == "odd":
    from sqlalchemy.exc import IntegrityError
    try:
        runpy.run_path(str(target), run_name="__main__")
    except IntegrityError as exc:
        assert str(exc.orig) == "UNIQUE constraint failed: cards.id"
        print(json.dumps({"error": str(exc.orig), "cards_per_spec": 3}))
    else:
        raise AssertionError("The odd-card fixture unexpectedly passed")
else:
    runpy.run_path(str(target), run_name="__main__")
