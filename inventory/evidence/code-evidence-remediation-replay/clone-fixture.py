"""Copy the stopped Code Evidence fixture into both installed replay homes."""
from pathlib import Path
from hashlib import sha256
import gzip,json,re,shutil,sqlite3

stage=Path(__file__).resolve().parent
source=stage/"run-1/lite-home"
database=source/"data/pulse.db"
assert source.resolve().is_relative_to(stage.resolve()) and database.is_file()
assert (stage/"policy.exit").read_text(encoding="utf-8-sig").strip()=="0"
assert (stage/"transition.exit").read_text(encoding="utf-8-sig").strip()=="0"
before=database.read_bytes()
assert not re.search(rb'(?:dash_|sk-)[0-9a-zA-Z_-]{24,}',before)
with sqlite3.connect(database.as_uri()+"?mode=ro",uri=True) as connection:
    assert connection.execute("PRAGMA quick_check").fetchone()==("ok",)
hashes={}
for variant in ("before","after"):
    target=stage/variant/"lite-home"
    shutil.copytree(source,target)
    hashes[variant]=sha256((target/"data/pulse.db").read_bytes()).hexdigest()
digest=sha256(before).hexdigest()
assert hashes=={"before":digest,"after":digest} and database.read_bytes()==before
(stage/"fixture.sqlite.gz").write_bytes(gzip.compress(before,mtime=0))
(stage/"fixture-fingerprints.json").write_text(json.dumps({
    "initial_database_sha256":digest,"copies_before_launch":hashes,
},indent=2)+"\n",encoding="utf-8")
print("Verified two copies against the stopped disposable input")
