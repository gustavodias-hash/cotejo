"""Steps shared by the supplier and the documents portals."""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import requests

from config.settings import Connection
from core.activity_log import ActivityLog
from core.gtin import normalize_ean
from core.i18n import format_number, text
from core.models import Item, MatchedBy
from core.text import comparable
from services.portal_http_client import (
    SIZE_LIMITS,
    PortalHttpAuthenticationError,
    PortalHttpCancellationError,
    PortalHttpClient,
    PortalHttpError,
    PortalHttpSessionError,
    PortalPage,
)
from services.portal_http_parser import HtmlNode

logger = logging.getLogger(__name__)

MAX_RESULT_PAGES = 10


# Code of the client error and key of its text.
_LOGIN_ERRORS = {
    "not_configured": "portal.missing_account",
    "refused": "portal.refused_login",
    "unexpected_page": "portal.login_page",
    "unsupported_method": "portal.login_form",
    "temporary": "portal.unavailable",
    "insecure_address": "portal.needs_https",
    "insecure_redirect": "portal.insecure_redirect",
    "page_too_large": "portal.page_too_large",
}
# These problems affect every item, so there is no reason to go on.
_FATAL_ERRORS = {
    "incompatible_form": "portal.search_form",
    "unsupported_method": "portal.search_method",
    "cross_origin": "portal.outside_link",
    "insecure_redirect": "portal.insecure_redirect",
}
_ITEM_ERRORS = {
    "temporary": "portal.unavailable",
    "page_too_large": "portal.page_too_large",
    "file_too_large": "portal.pdf_too_large",
}
_SIZES = {"portal.page_too_large": "page", "portal.pdf_too_large": "file"}


class PortalServiceError(Exception):
    """A message ready for the log; ``fatal`` ends the use of the portal."""

    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


class PortalCancelledError(Exception):
    pass


@dataclass(frozen=True)
class ProductMatch:
    ean: str
    sku: str
    description: str
    href: str
    page_url: str
    matched_by: MatchedBy


@dataclass(frozen=True)
class _Row:
    ean: str
    sku: str
    description: str
    href: str


class PortalService:
    def __init__(
        self,
        connection: Connection,
        log: ActivityLog,
        cancel_event: threading.Event | None = None,
        session_factory: Callable[[], requests.Session] = requests.Session,
    ) -> None:
        self.profile = connection.profile
        self.label = connection.profile.label
        self.log = log
        self._client = PortalHttpClient(
            connection,
            cancel_event=cancel_event,
            on_retry=self._log_retry,
            session_factory=session_factory,
        )

    def start(self) -> None:
        with self._translated_errors():
            self._client.start()

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            logger.debug("Session of %s not closed", self.profile.name, exc_info=True)

    def find_product(self, item: Item) -> ProductMatch | None:
        """Search by EAN, then by SKU and, as a last resort, by description."""
        searches = (
            (MatchedBy.EAN, item.ean),
            (MatchedBy.SKU, item.sku),
            (MatchedBy.DESCRIPTION, item.description),
        )
        for matched_by, term in searches:
            if not term.strip():
                continue
            match = self._find_by(matched_by, term.strip(), item)
            if match is not None:
                return match
        return None

    def open_product(self, match: ProductMatch) -> PortalPage:
        with self._translated_errors():
            return self._client.fetch_page(match.page_url, match.href)

    def _find_by(
        self, matched_by: MatchedBy, term: str, item: Item
    ) -> ProductMatch | None:
        with self._translated_errors():
            page = self._client.search(term)
            for number in range(MAX_RESULT_PAGES):
                rows = self._read_rows(page.document)
                next_href = self._next_page(page.document)
                exact = [
                    row for row in rows if self._is_exact(row, matched_by, term, item)
                ]
                if not exact and matched_by == MatchedBy.DESCRIPTION and number == 0:
                    # A partial description is safe only when nothing else matches.
                    if len(rows) == 1 and next_href is None:
                        exact = [row for row in rows if self._same_ean(row, item)]
                if len(exact) == 1:
                    return ProductMatch(
                        **vars(exact[0]), page_url=page.url, matched_by=matched_by
                    )
                if exact:
                    self.log.warning(
                        text("portal.ambiguous", supplier=self.label, term=term)
                    )
                    return None
                if not rows or next_href is None:
                    return None
                page = self._client.fetch_page(page.url, next_href)
        return None

    def _read_rows(self, document: HtmlNode) -> list[_Row]:
        search = self.profile.search
        rows = []
        for node in document.select_all(search.result):
            href = node.value(search.link)
            if href:
                rows.append(
                    _Row(
                        ean=normalize_ean(node.value(search.ean)),
                        sku=node.value(search.sku),
                        description=node.value(search.description),
                        href=href,
                    )
                )
        return rows

    def _next_page(self, document: HtmlNode) -> str | None:
        selector = self.profile.search.next_page
        return (document.value(selector) or None) if selector is not None else None

    @classmethod
    def _is_exact(cls, row: _Row, matched_by: MatchedBy, term: str, item: Item) -> bool:
        if matched_by == MatchedBy.EAN:
            return row.ean == term
        found = row.sku if matched_by == MatchedBy.SKU else row.description
        return comparable(found) == comparable(term) and cls._same_ean(row, item)

    @staticmethod
    def _same_ean(row: _Row, item: Item) -> bool:
        """Refuse a product whose EAN contradicts the one in the spreadsheet."""
        return not item.ean or not row.ean or row.ean == item.ean

    def _log_retry(
        self, reason: str, attempt: int, attempts: int, delay: float
    ) -> None:
        self.log.warning(
            text(
                "portal.retry",
                supplier=self.label,
                reason=reason,
                attempt=attempt,
                attempts=attempts,
                seconds=format_number(delay, 1),
            )
        )

    def _error(self, key: str, fatal: bool = False) -> PortalServiceError:
        size = SIZE_LIMITS[_SIZES[key]] // (1024 * 1024) if key in _SIZES else None
        reason = text(key, limit=size)
        message = text("portal.message", supplier=self.label, reason=reason)
        return PortalServiceError(message, fatal=fatal)

    @contextmanager
    def _translated_errors(self) -> Iterator[None]:
        """Turn client errors into messages that are safe to show."""
        try:
            yield
        except PortalHttpCancellationError as exc:
            raise PortalCancelledError() from exc
        except PortalHttpAuthenticationError as exc:
            key = _LOGIN_ERRORS.get(exc.code, "portal.login_failed")
            raise self._error(key, fatal=True) from exc
        except PortalHttpSessionError as exc:
            raise self._error("portal.session", fatal=True) from exc
        except PortalHttpError as exc:
            if exc.code in _FATAL_ERRORS:
                raise self._error(_FATAL_ERRORS[exc.code], fatal=True) from exc
            raise self._error(_ITEM_ERRORS.get(exc.code, "portal.failed")) from exc
