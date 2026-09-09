"""Where the repository is, counted once.

Three test modules under `tests/jobs/` reach outside `backend/` — for the
workflow files, for `package.json`, for `git check-ignore` — and each had its
own `Path(__file__).resolve().parents[3]`. That number is a count of directories
between a test file and the repository root, so it is wrong the moment a test
moves one level, and wrong silently: `parents[n]` returns a directory either
way, and the failure arrives as a missing file somewhere else.
"""

from pathlib import Path

# tests/repo_paths.py -> tests -> backend -> repo
REPOSITORY = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPOSITORY / "backend"
SCRIPTS_DIR = BACKEND_DIR / "scripts"
WORKFLOWS_DIR = REPOSITORY / ".github" / "workflows"
