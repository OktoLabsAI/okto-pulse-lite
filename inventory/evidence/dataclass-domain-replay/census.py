import ast
from pathlib import Path
import sys
sys.path.insert(0, "scripts")
from lite_baseline_inventory import dataclass_declarations
from verify_lite_inventory import indexed_csv, verify_domain_dataclasses
root = Path.cwd()
domain = indexed_csv(root, Path("inventory/domain.csv"))
files = indexed_csv(root, Path("inventory/files.csv"))
matrix = indexed_csv(root, Path("CHANGE_MATRIX.csv"))
counts, changed = verify_domain_dataclasses(root, domain, files, matrix)
assert [node.name for node in dataclass_declarations(ast.parse("""
import dataclasses as dc
from dataclasses import dataclass as data
@dc.dataclass
class A: pass
@data(frozen=True)
class B: pass
@unrelated.dataclass
class C: pass
"""))] == ["A", "B"]
example = next(identity for identity, row in domain.items() if row["kind"] == "dataclass" and identity not in changed)
try:
    verify_domain_dataclasses(root, {key: row for key, row in domain.items() if key != example}, files, matrix)
except ValueError as error:
    assert "Pinned dataclass declarations" in str(error) and example in str(error)
else:
    raise AssertionError("A missing baseline dataclass passed the audit")
example = next(iter(changed))
matrix[example] = {**matrix[example], "disposition": "KEEP"}
try:
    verify_domain_dataclasses(root, domain, files, matrix)
except ValueError as error:
    assert "Unapproved dataclass declaration difference" in str(error) and example in str(error)
else:
    raise AssertionError("An unapproved dataclass difference passed the audit")
print(counts)
print("Import aliases resolved. Missing and unapproved declarations were rejected.")
