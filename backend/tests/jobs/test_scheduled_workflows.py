"""Scheduled workflows must hand the Python jobs a Neon connection string.

This is the item that bites on the merge to `main` rather than before it.
Scheduled workflows run from the default branch, so while the migration sits on
a feature branch the daily sync keeps working against Supabase and nothing
looks wrong — and the first scheduled run after the merge fails, because Phase
1b replaced every `.table(...)` with SQL and the workflows were still passing
SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY to jobs that now read DATABASE_URL.

Nothing else in the suite reads these files, so a repoint that missed one would
be invisible until the cron fired. These tests are the tripwire.

`backend-tests.yml` is excluded from the *job* workflows below: it runs no
production job, takes no secrets, and its `backend/**` path filter stays as it
is (frontend tests in CI are issue #93). It is still asserted on here, at the
bottom — this file is where the repo's workflow assertions live, so that a
change to a `.yml` has one place to break rather than several unrelated ones.
"""

from __future__ import annotations

import json
import re
import unittest

from repo_paths import BACKEND_DIR, WORKFLOWS_DIR

# Every workflow that invokes a Python job, and the console script or module it
# runs. backend-tests.yml is not one of them — it runs the test suites.
#
# All four read DATABASE_URL; only three of them currently run on a schedule.
# `embed-classify-proposals.yml` is `workflow_dispatch:` only while the Ämne work
# is paused (ADR 0014, #112), so it fires only when someone runs it by hand. That
# is asserted below, because a workflow with no trigger at all is a broken file
# to GitHub (#113). Uncommenting its cron is a decision, not a regression.
JOB_WORKFLOWS = {
    "sync-proposals.yml": "sync-proposals",
    "embed-classify-proposals.yml": "embed-classify-proposals",
    "check_decision_mappings.yml": "check-decision-mappings",
    "backup-reference-data.yml": "scripts/backup_decision_mappings.py",
}

SECRET_REFERENCE = re.compile(r"\$\{\{\s*secrets\.([A-Za-z0-9_]+)\s*\}\}")


def workflow_text(name: str) -> str:
    return (WORKFLOWS_DIR / name).read_text(encoding="utf-8")


class ScheduledJobWorkflowsTargetNeonTests(unittest.TestCase):
    def test_every_job_workflow_exists_and_runs_what_it_says(self):
        for name, invocation in JOB_WORKFLOWS.items():
            with self.subTest(workflow=name):
                self.assertIn(invocation, workflow_text(name))

    def test_no_job_workflow_still_passes_supabase_credentials(self):
        for name in JOB_WORKFLOWS:
            with self.subTest(workflow=name):
                self.assertNotIn(
                    "SUPABASE",
                    workflow_text(name),
                    "Phase 1b moved this job onto SQL; a Supabase key gets it"
                    " nothing and DATABASE_URL is what it reads.",
                )

    def test_every_job_workflow_passes_the_neon_connection_string(self):
        for name in JOB_WORKFLOWS:
            with self.subTest(workflow=name):
                self.assertIn(
                    "DATABASE_URL: ${{ secrets.DATABASE_URL }}", workflow_text(name)
                )

    def test_the_repository_secrets_the_workflows_ask_for_stay_a_known_set(self):
        """A new secret name is a human task, so it must not appear silently.

        Everything below except DATABASE_URL and the AWS_* four was already
        configured on the repository before this phase.
        """
        known = {
            "DATABASE_URL",  # added before the merge to main
            # Neon Object Storage, not Amazon. `jobs.sync_proposals` calls
            # `create_object_store()` unconditionally at start-up, so the sync
            # dies on the first line without these — as it did on the first
            # real run against Neon, 2026-09-09. `neon env pull` writes them.
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_ENDPOINT_URL_S3",
            "AWS_REGION",
            "GOTEBORG_API_KEY",
            "API_SYNC_URL",
            "SYNC_TOKEN",
            "AI_GATEWAY_API_KEY",
            "ANTHROPIC_API_KEY",
        }

        requested = set()
        for name in JOB_WORKFLOWS:
            requested.update(SECRET_REFERENCE.findall(workflow_text(name)))

        self.assertEqual(sorted(requested - known), [])
        self.assertIn("DATABASE_URL", requested)
        for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                     "AWS_ENDPOINT_URL_S3", "AWS_REGION"):
            self.assertIn(name, requested, f"{name} must reach the sync job")


class BackupWorkflowCommitsWhatItExportsTests(unittest.TestCase):
    """The backup is only a backup once it is committed (ADR 0009)."""

    def setUp(self):
        self.workflow = workflow_text("backup-reference-data.yml")

    def test_it_runs_on_a_schedule_rather_than_waiting_to_be_remembered(self):
        self.assertIn("schedule:", self.workflow)
        self.assertIn("cron:", self.workflow)

    def test_it_exports_both_pieces_of_unrecoverable_reference_data(self):
        self.assertIn("scripts/backup_decision_mappings.py", self.workflow)
        self.assertIn("scripts/backup_municipality_urls.py", self.workflow)

    def test_it_can_and_does_commit_the_result(self):
        self.assertIn("contents: write", self.workflow)
        self.assertIn("git add backend/backups", self.workflow)
        self.assertIn("git commit", self.workflow)
        self.assertIn("git push", self.workflow)

    def test_a_lost_push_race_is_retried_rather_than_failing_the_backup(self):
        """One rebase-and-push is not enough — the next racer wins the same way.

        The commit *is* the backup (ADR 0009), so a push rejected because the
        branch moved has to be retried rather than reported as a failed run.
        """
        self.assertIn("for attempt in", self.workflow)
        self.assertIn("git pull --rebase --autostash", self.workflow)

    def test_the_checkout_fetches_the_history_the_rebase_needs(self):
        # actions/checkout defaults to fetch-depth: 1, which leaves the rebase
        # above with no common history to rebase onto.
        self.assertIn("fetch-depth: 0", self.workflow)


class BackendTestsWorkflowStaysAsItIsTests(unittest.TestCase):
    """What CI runs on a push, and what it must never run.

    These moved here from `tests/jobs/test_check_decision_mappings.py`, which
    had nothing to do with either: a change to `backend-tests.yml` should break
    the file about workflows, not the file about decision mappings.
    """

    def test_the_path_filter_is_not_widened_to_the_frontend(self):
        # Frontend tests in CI are filed as issue #93, deliberately not built.
        workflow = workflow_text("backend-tests.yml")
        self.assertIn("backend/**", workflow)
        self.assertNotIn("frontend/", workflow)

    def test_backend_ci_runs_real_test_suites_without_production_jobs_or_secrets(self):
        workflow = workflow_text("backend-tests.yml")

        self.assertIn("pull_request:", workflow)
        self.assertIn("push:", workflow)
        self.assertIn("npm test", workflow)
        self.assertIn("npm run test:aggregation", workflow)
        self.assertIn("pytest", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("schedule:", workflow)
        for production_job in (
            "sync-proposals",
            "embed-classify-proposals",
            "check-decision-mappings",
        ):
            self.assertNotIn(production_job, workflow)

    def test_public_backend_test_commands_target_the_current_maintained_suites(self):
        package = json.loads((BACKEND_DIR / "package.json").read_text())

        # Phase 1a put eslint in front of the Node suite. What this test is for
        # is that `npm test` still runs the maintained suite, not the exact
        # command line, so it asserts on the tail rather than the whole string.
        self.assertTrue(
            package["scripts"]["test"].endswith("node --test api/lib/*.test.js"),
            package["scripts"]["test"],
        )
        self.assertEqual(
            package["scripts"]["test:aggregation"],
            "python -m pytest tests/etl tests/jobs tests/migration -q",
        )


def active_lines(name: str) -> str:
    """The workflow with its comment lines removed, which is what GitHub reads."""
    return "\n".join(
        line for line in workflow_text(name).splitlines()
        if not line.lstrip().startswith("#")
    )


class WorkflowTriggersTests(unittest.TestCase):
    """When each job fires (#113)."""

    def test_the_daily_sync_is_scheduled_off_the_hour(self):
        """GitHub delays scheduled runs that start on the hour the most; the
        04:00 run of 2026-09-11 started 4½ hours late."""
        crons = re.findall(r'cron:\s*"([^"]+)"', active_lines("sync-proposals.yml"))

        self.assertEqual(crons, ["17 3 * * *"])
        self.assertNotEqual(crons[0].split()[0], "0")

    def test_embed_classify_is_manual_only_while_the_amne_work_is_paused(self):
        """No trigger at all is a broken workflow to GitHub; a schedule would
        restart the paused Ämne work (ADR 0014, #112). So: dispatch, only."""
        workflow = active_lines("embed-classify-proposals.yml")

        self.assertRegex(workflow, r"(?m)^\s*workflow_dispatch:\s*$")
        self.assertNotRegex(workflow, r"(?m)^\s*schedule:")
        self.assertNotIn("cron:", workflow)


if __name__ == "__main__":
    unittest.main()
