"""Steps shared by the supplier and the documents portals."""

import logging
from contextlib import contextmanager
from dataclasses import dataclass

import requests

from core.gtin import normalize_ean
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

logger = logging.getLogger(__name__)

MAX_RESULT_PAGES = 10


def _megabytes(kind):
    return SIZE_LIMITS[kind] // (1024 * 1024)


_INSECURE_REDIRECT = (
    "o portal redirecionou para um endereço sem https; a conexão foi recusada."
)
_PAGE_TOO_LARGE = f"a página passou do limite de {_megabytes('page')} MB."
_LOGIN_ERRORS = {
    "not_configured": "faltam o endereço, o usuário ou a senha.",
    "refused": "usuário ou senha não aceitos.",
    "unexpected_page": "a página de acesso não corresponde ao perfil.",
    "unsupported_method": "o formulário de acesso não corresponde ao perfil.",
    "temporary": "o portal está indisponível no momento.",
    "insecure_address": "o endereço precisa começar com https://.",
    "insecure_redirect": _INSECURE_REDIRECT,
    "page_too_large": _PAGE_TOO_LARGE,
}
# These problems affect every item, so there is no reason to go on.
_FATAL_ERRORS = {
    "incompatible_form": "o formulário de busca não corresponde ao perfil.",
    "unsupported_method": "o formulário de busca usa um método desconhecido.",
    "cross_origin": "um link do portal aponta para outro endereço.",
    "insecure_redirect": _INSECURE_REDIRECT,
}
_ITEM_ERRORS = {
    "temporary": "o portal está indisponível no momento.",
    "page_too_large": _PAGE_TOO_LARGE,
    "file_too_large": f"o PDF passou do limite de {_megabytes('file')} MB.",
}


class PortalServiceError(Exception):
    """A message ready for the log; ``fatal`` ends the use of the portal."""

    def __init__(self, message, fatal=False):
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
        self, connection, log, cancel_event=None, session_factory=requests.Session
    ):
        self.profile = connection.profile
        self.label = connection.profile.label
        self.log = log
        self._client = PortalHttpClient(
            connection,
            cancel_event=cancel_event,
            on_retry=self._log_retry,
            session_factory=session_factory,
        )

    def start(self):
        with self._translated_errors():
            self._client.start()

    def close(self):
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

    def _find_by(self, matched_by, term, item):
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
                        f"{self.label}: mais de um produto para {term}; "
                        "o item ficou sem resultado."
                    )
                    return None
                if not rows or next_href is None:
                    return None
                page = self._client.fetch_page(page.url, next_href)
        return None

    def _read_rows(self, document):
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

    def _next_page(self, document):
        selector = self.profile.search.next_page
        return (document.value(selector) or None) if selector is not None else None

    @classmethod
    def _is_exact(cls, row, matched_by, term, item):
        if matched_by == MatchedBy.EAN:
            return row.ean == term
        found = row.sku if matched_by == MatchedBy.SKU else row.description
        return comparable(found) == comparable(term) and cls._same_ean(row, item)

    @staticmethod
    def _same_ean(row, item):
        """Refuse a product whose EAN contradicts the one in the spreadsheet."""
        return not item.ean or not row.ean or row.ean == item.ean

    def _log_retry(self, reason, attempt, attempts, delay):
        seconds = f"{delay:.1f}".replace(".", ",")
        self.log.warning(
            f"{self.label}: {reason}; tentativa {attempt} de {attempts} em {seconds} s."
        )

    @contextmanager
    def _translated_errors(self):
        """Turn client errors into messages that are safe to show."""
        try:
            yield
        except PortalHttpCancellationError as exc:
            raise PortalCancelledError() from exc
        except PortalHttpAuthenticationError as exc:
            text = _LOGIN_ERRORS.get(exc.code, "não foi possível entrar no portal.")
            raise PortalServiceError(f"{self.label}: {text}", fatal=True) from exc
        except PortalHttpSessionError as exc:
            raise PortalServiceError(
                f"{self.label}: a sessão expirou ou não foi aberta.", fatal=True
            ) from exc
        except PortalHttpError as exc:
            if exc.code in _FATAL_ERRORS:
                text = _FATAL_ERRORS[exc.code]
                raise PortalServiceError(f"{self.label}: {text}", fatal=True) from exc
            text = _ITEM_ERRORS.get(exc.code, "a consulta falhou.")
            raise PortalServiceError(f"{self.label}: {text}") from exc
