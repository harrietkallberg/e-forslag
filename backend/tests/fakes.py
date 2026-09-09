"""Shared test doubles for the two external boundaries the ETL now talks to.

Both are deliberately hand-written rather than mocked: each mirrors a real
surface — `etl.infra.storage_client.NeonObjectStore` and a psycopg connection —
so a test that passes against the double is saying something about the code
under test, not about a mock's configuration.
"""

from __future__ import annotations

DEFAULT_PUBLIC_BASE = "https://storage.example"


class FakeResponse:
    """What `requests.get` returns for a successfully downloaded attachment."""

    def __init__(self, content=b"png-bytes", content_type="image/png"):
        self.content = content
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        return None


class FakeSession:
    """A `requests.Session` that always answers the same way."""

    def __init__(self, response=None, error=None):
        self.response = response or FakeResponse()
        self.error = error
        self.requested: list[str] = []

    def get(self, url, timeout=None):
        self.requested.append(url)
        if self.error:
            raise self.error
        return self.response


class FakeObjectStore:
    """The surface `NeonObjectStore` exposes: upload, remove, exists, list, URL.

    `present` names keys the bucket already holds but whose bytes the test does
    not care about; `upload_error` makes every upload fail.
    """

    def __init__(
        self,
        objects=None,
        *,
        base: str = DEFAULT_PUBLIC_BASE,
        present=(),
        upload_error=None,
    ):
        self.objects = dict(objects or {})
        self.removed: list[str] = []
        self.content_types: dict[str, str] = {}
        self.present = set(present)
        self.upload_error = upload_error
        self._base = base.rstrip("/")

    def upload(self, key, body, *, content_type):
        if self.upload_error:
            raise self.upload_error
        self.objects[key] = body
        self.content_types[key] = content_type

    def remove(self, keys):
        self.removed.extend(keys)
        for key in keys:
            self.objects.pop(key, None)

    def exists(self, key):
        return key in self.present or key in self.objects

    def list_keys(self, prefix):
        return [key for key in self.objects if key.startswith(prefix)]

    def public_url(self, key):
        return f"{self._base}/{key}"


class FakeCursor:
    def __init__(self, conn):
        self._conn = conn
        self._rows: list[dict] = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, params=()):
        self._conn.statements.append((" ".join(sql.split()), params))
        if self._conn.execute_error is not None:
            raise self._conn.execute_error
        self._rows = self._conn.next_rows()

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class FakeConn:
    """A psycopg connection that answers each execute from a queue of row sets.

    `FakeConn([[row], []])` answers the first statement with one row and the
    second with none. Statements are recorded as (whitespace-collapsed SQL,
    params), so a test can assert on the shape of the query without pinning its
    formatting.

    `execute_error` makes every statement raise it *after* being recorded,
    which is how a test says "the database rejected this write" without a
    database — a constraint violation, a dead connection, a value psycopg
    cannot adapt. Real psycopg raises from `execute`, so the double does too.
    """

    def __init__(self, result_sets=(), *, execute_error=None):
        self._result_sets = [list(rows) for rows in result_sets]
        self.statements: list[tuple[str, object]] = []
        self.execute_error = execute_error

    def next_rows(self) -> list[dict]:
        return self._result_sets.pop(0) if self._result_sets else []

    def cursor(self):
        return FakeCursor(self)
