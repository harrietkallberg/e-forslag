"""Make the shared test helpers in `tests/` importable from any test module.

pytest's default import mode puts each test file's own directory on sys.path,
not this one, so `tests/neon_test_schema.py` would otherwise be reachable from
`tests/` but not from `tests/etl/load/`.

`backend/scripts/` used to go on the path here too, for the two backup scripts.
It does not any more. This file runs for the whole suite, so an entry-point
directory on `sys.path` shadowed any module sharing a name with one of its
files — in every test, to let one test module import two things. That module
loads them by path now (`tests/jobs/test_reference_data_backups.py`), and what
the two scripts share lives in `jobs.reference_backup`, which
`pip install -e .` publishes like the rest.
"""

import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
