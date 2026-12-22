"""Simulated supplier portals on the loopback interface, with the standard library."""

import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from config.settings import Account
from demo.dataset import CURRENT_REVISION
from demo.site import Request, Response
from demo.site_a import FerrajubaSite
from demo.site_b import MaruviraSite

HOST = "127.0.0.1"
MAX_BODY_BYTES = 16 * 1024
SITES = (FerrajubaSite, MaruviraSite)


@dataclass(frozen=True)
class ReceivedRequest:
    method: str
    path: str
    time: float


@dataclass(frozen=True)
class PlannedFailure:
    """Answer that replaces a page, to exercise the retries.

    ``after_processing`` lets the site handle the request before the failure,
    as when a server saves something and then loses the connection.
    """

    status: int
    method: str
    path: str
    retry_after: str | None
    delay: float
    after_processing: bool


class _PortalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, site, latency):
        super().__init__((HOST, 0), _PortalHandler)
        self.site = site
        self.latency = latency
        self.received: list[ReceivedRequest] = []
        self.failures: deque[PlannedFailure] = deque()
        self.lock = threading.Lock()

    def register(self, method, path):
        with self.lock:
            self.received.append(ReceivedRequest(method, path, time.monotonic()))
            if self.failures and (method, path) == (
                self.failures[0].method,
                self.failures[0].path,
            ):
                return self.failures.popleft()
        return None

    def handle_error(self, request, client_address):
        """Ignore clients that close the connection before the answer."""


class _PortalHandler(BaseHTTPRequestHandler):
    server: _PortalServer
    timeout = 10

    def log_message(self, format, *args):  # noqa: A002 - inherited signature
        """Keep the terminal quiet; the activity log already tells the story."""

    def do_GET(self):  # noqa: N802 - http.server contract
        self._answer({})

    def do_POST(self):  # noqa: N802 - http.server contract
        self._answer(self._read_form())

    def _answer(self, form):
        time.sleep(self.server.latency)
        parts = urlsplit(self.path)
        failure = self.server.register(self.command, parts.path)
        request = Request(
            method=self.command,
            path=parts.path,
            query=self._first_values(parts.query),
            form=form,
            session=self._session(),
        )
        if failure is None:
            self._send(self.server.site.handle(request))
            return

        if failure.after_processing:
            self.server.site.handle(request)
        time.sleep(failure.delay)
        headers = {"Retry-After": failure.retry_after} if failure.retry_after else {}
        self._send(Response(status=failure.status, headers=headers))

    def _session(self):
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        cookie = cookies.get(self.server.site.cookie)
        return cookie.value if cookie is not None else None

    def _read_form(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        body = self.rfile.read(max(0, min(length, MAX_BODY_BYTES)))
        return self._first_values(body.decode("utf-8", "replace"))

    @staticmethod
    def _first_values(encoded):
        fields = parse_qs(encoded, keep_blank_values=True)
        return {name: values[0] for name, values in fields.items()}

    def _send(self, response):
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        for name, value in response.headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(response.body)


class DemoPortal:
    """Serve one supplier site in a background thread, on a free port."""

    def __init__(self, site, latency=0.0):
        self.site = site
        self._server = _PortalServer(site, latency)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.1},
            name=site.name,
            daemon=True,
        )

    @property
    def base_url(self):
        return f"http://{HOST}:{self._server.server_port}"

    @property
    def account(self):
        return replace(self.site.account, base_url=self.base_url)

    @property
    def received(self):
        """Requests received so far, in order."""
        return tuple(self._server.received)

    def fail_next(
        self,
        method,
        path,
        status=503,
        times=1,
        retry_after=None,
        delay=0.0,
        after_processing=False,
    ):
        """Replace the next answers of one address with a failure."""
        failure = PlannedFailure(
            status, method, path, retry_after, delay, after_processing
        )
        self._server.failures.extend([failure] * times)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


class DemoPortals:
    """Every simulated supplier, by profile name."""

    def __init__(self, latency: float = 0.0, revision: int = CURRENT_REVISION) -> None:
        self._portals = {
            site.name: DemoPortal(site(revision), latency) for site in SITES
        }

    def __getitem__(self, name):
        return self._portals[name]

    @property
    def accounts(self) -> dict[str, Account]:
        return {name: portal.account for name, portal in self._portals.items()}

    def start(self) -> DemoPortals:
        for portal in self._portals.values():
            portal.start()
        return self

    def stop(self) -> None:
        for portal in self._portals.values():
            portal.stop()
