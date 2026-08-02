"""Retired legacy sync entrypoint.

Use sync_to_api.py (CI's supported path). This script used to upsert without
left-active reconcile (ADR 0002), so a manual run could leave stale Aktivt
förslag. Reconcile for the supported sync lives on sync_to_api (#30/#31), not here.
"""


def main() -> None:
    raise SystemExit(
        "fetch2.py is retired. Use sync_to_api.py (the CI sync entrypoint). "
        "Upsert-only sync skips left-active reconcile (ADR 0002)."
    )


if __name__ == "__main__":
    main()
