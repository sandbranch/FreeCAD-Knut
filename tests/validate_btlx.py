"""Validate BTLx files against the BTLx 2.3.1 schema (host Python, lxml):
python3 tests/validate_btlx.py FILE... ; prints BTLX_VALID or the errors."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from btlx_schema import validate  # noqa: E402

bad = 0
for f in sys.argv[1:]:
    ok, errors = validate(open(f, encoding="utf-8").read())
    print(f, "valid" if ok else ("schema unavailable" if ok is None else "INVALID"))
    for e in errors[:10]:
        print("  ", e)
    bad += ok is False
print("BTLX_VALID" if not bad else "BTLX_INVALID")
