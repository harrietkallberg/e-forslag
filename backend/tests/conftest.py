"""Make the shared test helpers in `tests/` importable from any test module.

pytest's default import mode puts each test file's own directory on sys.path,
not this one, so `tests/neon_test_schema.py` would otherwise be reachable from
`tests/` but not from `tests/etl/load/`.

`backend/scripts/` goes on the path for the same reason. It is a directory of
entry points rather than a package — `pip install -e .` publishes `etl`, `jobs`
and `migration`, not `scripts` — so putting it where an import can find it is
what lets the two backup scripts have tests at all.
"""

import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(TESTS_DIR.parent / "scripts"))
