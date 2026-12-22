"""HTTP session of one portal: login, search, pages and files, without a browser."""

import io
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import requests

from config.address import is_safe_address
from config.settings import Connection
from core.i18n import text
from services.http_policy import (
    TEMPORARY_STATUSES,
    may_repeat_error,
    may_repeat_status,
    retry_delay,
    shared_limiter,
)
from services.portal_http_parser import (
    HtmlForm,
    HtmlNode,
    find_login_form,
    find_search_form,
    parse_html,
)

HTTP_TIMEOUT = (10, 30)
# The timeout above restarts at each part received; this one covers the whole body.
TRANSFER_SECONDS = 180
PART_BYTES = 16 * 1024
# Counted after decompression, in bytes.
SIZE_LIMITS = {"page": 5 * 1024 * 1024, "file": 25 * 1024 * 1024}
MAX_REDIRECTS = 10
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


type Payload = list[tuple[str, str]]


class PortalHttpError(Exception):
    def __init__(self, code: str = "failed") -> None:
        super().__init__(code)
        self.code = code


class PortalHttpCancellationError(PortalHttpError):
    pass


class PortalHttpAuthenticationError(PortalHttpError):
    pass


class PortalHttpSessionError(PortalHttpError):
    pass


class PortalHttpSearchError(PortalHttpError):
    pass


class PortalHttpResourceError(PortalHttpError):
    pass


@dataclass(frozen=True)
class PortalPage:
    document: HtmlNode
    url: str


class PortalHttpClient:
    def __init__(
        self,
        connection: Connection,
        cancel_event: threading.Event | None = None,
        on_retry: Callable[[str, int, int, float], None] | None = None,
        session_factory: Callable[[], requests.Session] = requests.Session,
    ) -> None:
        """``on_retry`` receives the reason, the next attempt, the limit and the wait."""
        self._connection = connection
        self._profile = connection.profile
        self._limits = connection.profile.limits
        self._limiter = shared_limiter(
            connection.account.base_url, self._limits.requests_per_second
        )
        self._cancel_event = cancel_event
        self._on_retry = on_retry
        self._session_factory = session_factory
        self._session: requests.Session | None = None
        self._search_form: HtmlForm | None = None
        self._search_page_url: str | None = None

    def start(self) -> None:
        """Log in and find the search form described by the profile."""
        self._check_cancellation()
        self.close()
        if not self._connection.ready:
            raise PortalHttpAuthenticationError("not_configured")

        self._session = self._session_factory()
        try:
            page = self._log_in()
            search = self._profile.search
            if search.path is not None:
                url = urljoin(self._connection.account.base_url, search.path)
                page = self._get_page(url, PortalHttpAuthenticationError)
            form = find_search_form(page.document, search)
            if form is None:
                raise PortalHttpAuthenticationError("unexpected_page")
            self._search_form = form
            self._search_page_url = page.url
        except Exception:
            self.close()
            raise

    def search(self, term: str) -> PortalPage:
        self._check_cancellation()
        form, page_url = self._search_form, self._search_page_url
        if self._session is None or form is None or page_url is None:
            raise PortalHttpSessionError("not_started")

        search = self._profile.search
        if not (search.fixed_field_names | {search.term_field}) <= form.controls:
            raise PortalHttpSearchError("incompatible_form")

        method = self._effective_method(form, PortalHttpSearchError)
        payload = self._build_payload(
            form,
            replacements={**dict(search.fixed_fields), search.term_field: term},
        )
        url = self._resolve_action(form, page_url, PortalHttpSearchError)
        response = self._request_with_redirects(
            method, url, payload, PortalHttpSearchError, repeatable=search.repeatable
        )
        page = self._read_page(response, PortalHttpSearchError)

        # The form may carry a new token on each page.
        updated_form = find_search_form(page.document, search)
        if updated_form is not None:
            self._search_form = updated_form
            self._search_page_url = page.url
        return page

    def fetch_page(self, base_url: str, href: str) -> PortalPage:
        url = self._same_origin_url(base_url, href)
        return self._get_page(url, PortalHttpResourceError)

    def fetch_bytes(self, base_url: str, href: str) -> bytes:
        url = self._same_origin_url(base_url, href)
        response = self._request_with_redirects(
            "GET", url, None, PortalHttpResourceError, kind="file"
        )
        self._validate_status(response, PortalHttpResourceError)
        return response.content

    def close(self) -> None:
        session = self._session
        self._session = None
        self._search_form = None
        self._search_page_url = None
        if session is not None:
            session.close()

    def _log_in(self) -> PortalPage:
        login = self._profile.login
        account = self._connection.account
        login_page = self._get_login_page()
        form = find_login_form(login_page.document, login)
        if form is None:
            raise PortalHttpAuthenticationError("unexpected_page")
        if self._effective_method(form, PortalHttpAuthenticationError) != "POST":
            raise PortalHttpAuthenticationError("unsupported_method")

        payload = self._build_payload(
            form,
            replacements={
                login.username_field: account.username,
                login.password_field: account.password,
            },
        )
        url = self._resolve_action(form, login_page.url, PortalHttpAuthenticationError)
        response = self._request_with_redirects(
            "POST", url, payload, PortalHttpAuthenticationError
        )
        if self._login_refused(response):
            raise PortalHttpAuthenticationError("refused")
        self._validate_status(response, PortalHttpAuthenticationError)
        return PortalPage(parse_html(response.text), response.url)

    def _get_login_page(self) -> PortalPage:
        response = self._request_with_redirects(
            "GET", self._connection.login_url, None, PortalHttpAuthenticationError
        )
        self._validate_status(response, PortalHttpAuthenticationError)
        return PortalPage(parse_html(response.text), response.url)

    def _login_refused(self, response: requests.Response) -> bool:
        login = self._profile.login
        url = response.url.lower()
        body = response.text.lower()
        return (
            response.status_code in {401, 403}
            or any(part in url for part in login.failure_url_fragments)
            or any(part in body for part in login.failure_text_fragments)
        )

    def _get_page(self, url: str, error_type: type[PortalHttpError]) -> PortalPage:
        response = self._request_with_redirects("GET", url, None, error_type)
        return self._read_page(response, error_type)

    def _read_page(
        self, response: requests.Response, error_type: type[PortalHttpError]
    ) -> PortalPage:
        self._validate_status(response, error_type)
        document = parse_html(response.text)
        if find_login_form(document, self._profile.login) is not None:
            raise PortalHttpSessionError("expired")
        return PortalPage(document, response.url)

    def _request_with_redirects(
        self,
        method: str,
        url: str,
        payload: Payload | None,
        error_type: type[PortalHttpError],
        repeatable: bool = False,
        kind: str = "page",
    ) -> requests.Response:
        if not is_safe_address(url):
            raise error_type("insecure_address")
        response = self._request(method, url, payload, error_type, repeatable, kind)

        for _ in range(MAX_REDIRECTS):
            if response.status_code not in REDIRECT_STATUSES:
                return response

            location = response.headers.get("Location")
            if not location:
                raise error_type()
            target_url = urljoin(response.url, location)
            origin = self._get_origin(response.url)
            target_origin = self._get_origin(target_url)
            if origin is None or target_origin is None:
                raise error_type()
            downgraded = origin[0] == "https" and target_origin[0] != "https"
            if downgraded or not is_safe_address(target_url):
                raise error_type("insecure_redirect")

            method = self._next_method(method, response.status_code)
            if method == "GET":
                # The Location already carries any query it needs.
                payload = None
            elif target_origin != origin:
                raise error_type("cross_origin")
            response = self._request(
                method, target_url, payload, error_type, repeatable, kind
            )

        if response.status_code in REDIRECT_STATUSES:
            raise error_type()
        return response

    def _request(
        self,
        method: str,
        url: str,
        payload: Payload | None,
        error_type: type[PortalHttpError],
        repeatable: bool,
        kind: str,
    ) -> requests.Response:
        """Send one request, repeating it only when that is safe."""
        repeatable = repeatable or method == "GET"
        attempts = self._limits.max_attempts
        for attempt in range(1, attempts + 1):
            self._pause(self._limiter.reserve())
            retry_after = None
            try:
                response = self._send(method, url, payload, error_type, kind)
            except requests.RequestException as exc:
                self._check_cancellation()
                if not may_repeat_error(exc, repeatable):
                    raise error_type() from exc
                if attempt == attempts:
                    raise error_type("temporary") from exc
                timeout = isinstance(exc, requests.Timeout)
                reason = text("portal.timeout" if timeout else "portal.connection")
            else:
                self._check_cancellation()
                status = response.status_code
                if not may_repeat_status(status, repeatable) or attempt == attempts:
                    return response
                reason = text("portal.response", status=status)
                retry_after = response.headers.get("Retry-After")

            delay = retry_delay(attempt, self._limits.backoff_seconds, retry_after)
            if self._on_retry is not None:
                self._on_retry(reason, attempt + 1, attempts, delay)
            self._pause(delay)
        raise error_type("temporary")

    def _send(
        self,
        method: str,
        url: str,
        payload: Payload | None,
        error_type: type[PortalHttpError],
        kind: str,
    ) -> requests.Response:
        if self._session is None:
            raise PortalHttpSessionError("not_started")
        in_address = method == "GET"
        with self._session.request(
            method,
            url,
            params=payload if in_address else None,
            data=None if in_address else payload,
            allow_redirects=False,
            timeout=HTTP_TIMEOUT,
            stream=True,
        ) as response:
            return self._read_response(response, error_type, kind)

    def _read_response(
        self, response: requests.Response, error_type: type[PortalHttpError], kind: str
    ) -> requests.Response:
        """Read the body in parts, so a huge answer never fills the memory."""
        maximum = SIZE_LIMITS[kind]
        deadline = time.monotonic() + TRANSFER_SECONDS
        body = io.BytesIO()
        for part in response.iter_content(PART_BYTES):
            self._check_cancellation()
            body.write(part)
            if body.tell() > maximum:
                raise error_type(f"{kind}_too_large")
            if time.monotonic() > deadline:
                raise requests.ReadTimeout()
        body.seek(0)
        complete = requests.Response()
        complete.status_code = response.status_code
        complete.headers = response.headers
        complete.encoding = response.encoding
        complete.url = response.url
        complete.raw = body
        return complete

    def _pause(self, seconds: float) -> None:
        """Wait without holding back an interruption."""
        if self._cancel_event is None:
            if seconds > 0:
                time.sleep(seconds)
            return
        if seconds > 0:
            self._cancel_event.wait(seconds)
        self._check_cancellation()

    def _check_cancellation(self) -> None:
        if self._cancel_event is not None and self._cancel_event.is_set():
            raise PortalHttpCancellationError("cancelled")

    @staticmethod
    def _validate_status(
        response: requests.Response, error_type: type[PortalHttpError]
    ) -> None:
        if response.status_code in TEMPORARY_STATUSES:
            raise error_type("temporary")
        if response.status_code >= 400:
            raise error_type()

    @staticmethod
    def _next_method(method: str, status: int) -> str:
        if status == 303 or (status in {301, 302} and method == "POST"):
            return "GET"
        return method

    @staticmethod
    def _get_origin(url: str) -> tuple[str, str, int] | None:
        try:
            parts = urlsplit(url)
            scheme = parts.scheme.lower()
            host = parts.hostname
            if scheme not in {"http", "https"} or not host:
                return None
            default_port = 443 if scheme == "https" else 80
            return scheme, host.lower(), parts.port or default_port
        except ValueError:
            return None

    def _same_origin_url(self, base_url: str, href: str) -> str:
        url = urljoin(base_url, href)
        origin = self._get_origin(url)
        if origin is None or origin != self._get_origin(base_url):
            raise PortalHttpResourceError("cross_origin")
        return url

    def _resolve_action(
        self, form: HtmlForm, current_url: str, error_type: type[PortalHttpError]
    ) -> str:
        action = form.action
        if form.submit is not None and form.submit.form_action is not None:
            action = form.submit.form_action
        url = urljoin(current_url, action) if action else current_url
        origin = self._get_origin(url)
        if origin is None or origin != self._get_origin(current_url):
            raise error_type("cross_origin")
        return url

    @staticmethod
    def _effective_method(form: HtmlForm, error_type: type[PortalHttpError]) -> str:
        method = form.method
        if form.submit is not None and form.submit.form_method is not None:
            method = form.submit.form_method.strip().upper()
        if method not in {"GET", "POST"}:
            raise error_type("unsupported_method")
        return method

    @staticmethod
    def _build_payload(form: HtmlForm, replacements: Mapping[str, str]) -> Payload:
        payload = [
            (name, value)
            for name, value in (*form.hidden_fields, *form.static_fields)
            if name not in replacements
        ]
        payload.extend(replacements.items())
        if form.submit is not None and form.submit.name:
            payload.append((form.submit.name, form.submit.value))
        return payload
