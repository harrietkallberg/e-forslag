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


class FeedResponse:
    """What a Kommun's list feed answers with: a 200 whose JSON carries `rows`.

    For the tests that drive the real extractor (`fetch_municipality_lists`,
    `fetch_municipality_for_sync`) over a portal double. Each row is handed
    over in the provider's own list shape.
    """

    def __init__(self, rows):
        self._rows = rows

    def raise_for_status(self):
        return None

    def json(self):
        return {"rows": self._rows}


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
        self._conn.raise_if_the_session_is_gone()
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
    database — a constraint violation, a value psycopg cannot adapt. Real
    psycopg raises from `execute`, so the double does too.

    `dies_after` is the other kind of failure, and the double keeps them apart
    because the code under test does: after that many statements the session is
    gone, every statement raises `OperationalError` and `closed` reads True —
    which is what psycopg does once Neon has taken the compute away. Passing 0
    makes a connection that is dead on arrival. Nothing here re-opens itself;
    `ReconnectingConnection` is handed a factory that produces a *new* FakeConn.
    """

    def __init__(self, result_sets=(), *, execute_error=None, dies_after=None):
        self._result_sets = [list(rows) for rows in result_sets]
        self.statements: list[tuple[str, object]] = []
        self.execute_error = execute_error
        self.dies_after = dies_after
        self.closed = False

    def raise_if_the_session_is_gone(self) -> None:
        """Kill the session once `dies_after` statements have been recorded."""
        if self.dies_after is None:
            return
        if len(self.statements) > self.dies_after or self.closed:
            self.closed = True
            raise operational_error(
                "the connection is closed"
                if len(self.statements) > self.dies_after + 1
                else "SSL connection has been closed unexpectedly"
            )

    def next_rows(self) -> list[dict]:
        return self._result_sets.pop(0) if self._result_sets else []

    def cursor(self):
        if self.closed:
            raise operational_error("the connection is closed")
        return FakeCursor(self)

    def transaction(self):
        return FakeTransaction(self)

    def close(self):
        self.closed = True


def operational_error(message: str) -> Exception:
    """The exception psycopg raises when the session, not the statement, failed.

    Falls back to a plain `RuntimeError` if psycopg is not importable, so the
    doubles still work; every test that turns on the distinction asserts on
    behaviour rather than on the class.
    """
    try:
        import psycopg
    except ImportError:  # pragma: no cover - psycopg is a hard dependency
        return RuntimeError(message)
    return psycopg.OperationalError(message)


class FakeTransaction:
    """`psycopg`'s explicit transaction block, as far as the stores use it.

    Records that a block was opened and whether it came out cleanly, which is
    what a test needs to say "the drop landed inside the transaction".
    """

    def __init__(self, conn):
        self._conn = conn
        conn.transactions_opened = getattr(conn, "transactions_opened", 0) + 1

    def __enter__(self):
        self._conn.statements.append(("BEGIN", ()))
        return self

    def __exit__(self, exc_type, *_rest):
        self._conn.statements.append(("COMMIT" if exc_type is None else "ROLLBACK", ()))
        return False


class FakeSessions:
    """A connection factory that hands out one prepared `FakeConn` per call.

    `FakeSessions(FakeConn(dies_after=1), FakeConn())` reads as "the session
    dies on its second statement, and the next one opened is healthy" — the
    shape of the #109 incident. Calls past the prepared ones get a healthy
    connection, so a test only has to describe the sessions it cares about.
    """

    def __init__(self, *connections):
        self.prepared = list(connections)
        self.opened: list[FakeConn] = []

    def __call__(self) -> FakeConn:
        conn = self.prepared.pop(0) if self.prepared else FakeConn()
        self.opened.append(conn)
        return conn


class FakeClock:
    """A monotonic clock a test moves by hand, so an idle window needs no wait."""

    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def idle(self, seconds: float) -> None:
        self.now += seconds


def fake_ping(conn) -> bool:
    """The idle check, asked of a `FakeConn` over its cursor.

    The real check (`etl.infra.db.session_answers`) drives libpq directly so it
    can put a deadline on the wait, and a double has no libpq underneath. This
    asks the double the same question the only way it can answer: a `SELECT 1`
    that is recorded like any statement, and that fails if the session is gone.
    """
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1", ())
        return True
    except Exception:
        return False
