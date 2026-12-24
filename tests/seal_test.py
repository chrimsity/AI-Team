import json
import sys
from pathlib import Path

SEAL = Path(__file__).resolve().parents[1] / "example/seal"
sys.path.insert(0, str(SEAL))
from seal_check import validate

paths = sorted((SEAL / "cases").glob("*.json"))
assert paths
for path in paths:
    case = json.loads(path.read_text(encoding="utf-8"))
    before = json.dumps(case, sort_keys=True)
    assert validate(case)[0] == case["expected"], path.name
    assert json.dumps(case, sort_keys=True) == before, path.name
print("seal cases OK", len(paths))
