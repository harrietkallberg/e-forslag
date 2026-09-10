"""Nothing the sync waits on over the network waits without a bound.

REQUIRED 2 of the #110 review. A socket left half-open — by a network blip, or a
pooler that reclaimed a connection without sending a reset — does not fail: a
statement sent into it simply never gets an answer, and `cursor().execute()`
has no client-side timeout, so it waits for as long as the operating system
keeps the TCP connection. That is minutes to hours, and a hang is worse than a
failure: a failure is caught and written to `sync_runs`, a hang writes nothing
until the workflow's 360-minute limit kills the job.

Two things are shown here, each against the real thing rather than a double:

* **Opening a session is bounded.** A server that accepts the TCP connection and
  then says nothing makes `connect` give up at `connect_timeout`. No database
  is needed for that, so it runs in CI.
* **The idle check is bounded.** A relay between libpq and the Neon branch is
  frozen mid-session: it keeps both sockets open and discards everything, so the
  client's bytes are acknowledged but never answered — a half-open session as
  libpq sees one. A plain `execute` on it is shown still waiting; the idle
  check, `session_answers`, gives up inside its bound; and the proxy replaces
  the frozen session and the operation goes through. These need the branch.

What is *not* shown here: TCP keepalives and `tcp_user_timeout`, which bound a
statement that is already in flight when the peer vanishes. Proving those needs
packets dropped at the network layer, not a relay whose kernel still
acknowledges them; the last test checks they are set on every session, and
their effect is libpq's and the kernel's, on the Linux runner the sync uses.
"""

from __future__ import annotations

import socket
import threading
import time
import unittest

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

from neon_test_schema import DATABASE_URL, connect_to_temporary_schema, drop_schema, needs_database

from etl.infra.db import (
    CONNECT_OPTIONS,
    PING_TIMEOUT_SECONDS,
    ReconnectingConnection,
    connect,
    session_answers,
)

# Slack on every timing assertion: the claim is "bounded, and near the bound",
# not a precise duration, and a CI runner can be slow to schedule a thread.
SLACK_SECONDS = 3.0


class SilentServer:
    """Accepts TCP connections and never sends a byte back."""

    def __init__(self):
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen()
        self.port = self._listener.getsockname()[1]
        self._accepted: list[socket.socket] = []
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self):
        while True:
            try:
                sock, _ = self._listener.accept()
            except OSError:
                return
            self._accepted.append(sock)

    def close(self):
        for sock in [self._listener, *self._accepted]:
            try:
                sock.close()
            except OSError:
                pass


class FreezableRelay:
    """A TCP relay to a real server that can be frozen mid-session.

    Until frozen it copies bytes both ways. Once frozen it keeps reading from
    both sockets and throws everything away, so the client's writes are still
    acknowledged by this process's kernel and nothing ever answers them. The
    client is then holding a half-open session: nothing fails, nothing replies.
    Closing the relay closes its sockets, which is what finally releases a
    client that is blocked reading.
    """

    def __init__(self, upstream_host: str, upstream_port: int):
        self._upstream = (upstream_host, upstream_port)
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen()
        self.port = self._listener.getsockname()[1]
        self.frozen = threading.Event()
        self._sockets: list[socket.socket] = [self._listener]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                client, _ = self._listener.accept()
            except OSError:
                return
            upstream = socket.create_connection(self._upstream, timeout=10)
            upstream.settimeout(None)
            self._sockets += [client, upstream]
            for src, dst in ((client, upstream), (upstream, client)):
                threading.Thread(target=self._pump, args=(src, dst), daemon=True).start()

    def _pump(self, src, dst):
        while True:
            try:
                data = src.recv(65536)
            except OSError:
                return
            if not data:
                return
            if self.frozen.is_set():
                continue  # acknowledged by our kernel, answered by nobody
            try:
                dst.sendall(data)
            except OSError:
                return

    def close(self):
        for sock in self._sockets:
            try:
                sock.close()
            except OSError:
                pass


class OpeningASessionIsBounded(unittest.TestCase):
    """`connect_timeout` — the reconnect after a suspend goes to a compute that
    may still be starting, and must not be the thing that hangs."""

    def test_a_server_that_never_answers_is_given_up_on_at_connect_timeout(self):
        server = SilentServer()
        self.addCleanup(server.close)
        bound = CONNECT_OPTIONS["connect_timeout"]

        started = time.monotonic()
        with self.assertRaises(psycopg.OperationalError):
            # Built from its parts, never inlined: a loopback address and the
            # port this test just opened, with no credentials at all.
            connect(make_conninfo(host="127.0.0.1", port=server.port, dbname="none",
                                  user="sync", sslmode="disable"))
        elapsed = time.monotonic() - started

        self.assertGreaterEqual(elapsed, bound - 1)  # it did wait for the server...
        self.assertLess(elapsed, bound + SLACK_SECONDS)  # ...and no longer than the bound


@needs_database
class TheIdleCheckIsBounded(unittest.TestCase):
    """The check that finds a dead session must not hang on one."""

    @classmethod
    def setUpClass(cls):
        cls.reader, cls.schema = connect_to_temporary_schema("bounded_session_check")
        target = conninfo_to_dict(DATABASE_URL)
        cls.host = target["host"]
        cls.port = int(target.get("port") or 5432)

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.reader, cls.schema)

    def through_a_relay(self):
        """A real session to the branch, routed through a relay this test can freeze.

        `hostaddr` sends the TCP connection to the relay while `host` still
        names the Neon endpoint, so TLS and Neon's routing see what they
        always see.
        """
        relay = FreezableRelay(self.host, self.port)
        self.addCleanup(relay.close)
        conn = psycopg.connect(
            DATABASE_URL,
            hostaddr="127.0.0.1",
            port=relay.port,
            autocommit=True,
            row_factory=dict_row,
            **CONNECT_OPTIONS,
        )
        self.addCleanup(conn.close)
        with conn.cursor() as cur:
            cur.execute("SELECT 1")  # it is a real, working session
        return relay, conn

    def test_before_a_plain_execute_on_a_half_open_session_just_waits(self):
        """The hazard, shown rather than asserted from the docs. The statement is
        still waiting well past any bound this module sets; only closing the
        relay's sockets lets it go."""
        relay, conn = self.through_a_relay()
        relay.frozen.set()
        outcome = []

        def plain_execute():
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                outcome.append("answered")
            except Exception as error:
                outcome.append(type(error).__name__)

        waiting = threading.Thread(target=plain_execute, daemon=True)
        waiting.start()
        waiting.join(PING_TIMEOUT_SECONDS * 2)

        self.assertTrue(waiting.is_alive(), f"expected it to still be waiting, got {outcome}")
        relay.close()  # release it, so the test leaves nothing blocked behind
        waiting.join(10)
        self.assertNotEqual(outcome, ["answered"])

    def test_after_the_idle_check_gives_up_within_its_bound(self):
        relay, conn = self.through_a_relay()
        self.assertTrue(session_answers(conn, within=PING_TIMEOUT_SECONDS))

        relay.frozen.set()
        started = time.monotonic()
        answered = session_answers(conn, within=PING_TIMEOUT_SECONDS)
        elapsed = time.monotonic() - started

        self.assertFalse(answered)
        self.assertLess(elapsed, PING_TIMEOUT_SECONDS + SLACK_SECONDS)

    def test_the_proxy_replaces_a_frozen_session_and_the_operation_goes_through(self):
        """End to end: the first session goes through the relay and is frozen
        during the 'walk'; the next operation after the idle window finds that
        out inside the ping's bound, gets a direct session, and runs."""
        relay, frozen = self.through_a_relay()
        opened = [frozen]

        def open_session():
            session = connect(DATABASE_URL)
            with session.cursor() as cur:
                cur.execute(f'SET search_path TO "{self.schema}"')
            opened.append(session)
            self.addCleanup(session.close)
            return session

        sessions = iter([frozen])
        conn = ReconnectingConnection(
            lambda: next(sessions, None) or open_session(), idle_check_seconds=0
        )
        with conn.cursor() as cur:
            cur.execute("SELECT 1")

        relay.frozen.set()  # the walk: the session goes half-open under it
        started = time.monotonic()
        with conn.cursor() as cur:
            cur.execute("SELECT current_schema() AS schema")
            schema = cur.fetchone()["schema"]
        elapsed = time.monotonic() - started

        self.assertEqual(schema, self.schema)  # it ran, on the new session
        self.assertEqual(len(opened), 2)
        self.assertLess(elapsed, PING_TIMEOUT_SECONDS + SLACK_SECONDS)

    def test_every_session_carries_keepalives_and_a_user_timeout(self):
        """What cannot be shown with a relay is at least shown to be *set*."""
        conn = connect(DATABASE_URL)
        self.addCleanup(conn.close)

        parameters = conn.info.get_parameters()
        for name, value in CONNECT_OPTIONS.items():
            with self.subTest(name):
                self.assertEqual(parameters.get(name), str(value))


if __name__ == "__main__":
    unittest.main()
