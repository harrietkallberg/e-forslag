"""Make the shared test helpers in `tests/` importable from any test module.

pytest's default import mode puts each test file's own directory on sys.path,
not this one, so `tests/neon_test_schema.py` would otherwise be reachable from
`tests/` but not from `tests/etl/load/`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
