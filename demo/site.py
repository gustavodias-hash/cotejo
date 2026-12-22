"""Behavior shared by the simulated supplier sites; each one has its own HTML."""

import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from config.settings import Account
from core.i18n import Language, current_language
from demo.dataset import (
    CATEGORIES,
    CURRENT_REVISION,
    CatalogEntry,
    catalog,
    search_entries,
)
from demo.i18n import text
from demo.pdf import build_datasheet, build_quote

ASSETS_DIRECTORY = Path(__file__).resolve().parent / "assets"
HTML = "text/html; charset=utf-8"

# Simple line icons, one per category.
CATEGORY_ICONS = {
    "tools": (
        '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1'
        "-8 8L6.6 20.4a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 8-8z"
        '"/>'
    ),
    "protection": (
        '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>'
    ),
    "electrical": '<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>',
    "packaging": (
        '<path d="M4 8l8-4 8 4v8l-8 4-8-4z"/><path d="M4 8l8 4 8-4M12 12v8"/>'
    ),
    "cleaning": (
        '<path d="M12 3c3 4 6 7 6 11a6 6 0 0 1-12 0c0-4 3-7 6-11z"/>'
        '<path d="M9 14a3 3 0 0 0 3 3"/>'
    ),
    "office": '<path d="M4 20l1-5L16 4l4 4L9 19z"/><path d="M14 6l4 4"/>',
}


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    query: dict[str, str]
    form: dict[str, str]
    session: str | None


@dataclass(frozen=True)
class Response:
    body: bytes = b""
    status: int = 200
    content_type: str = HTML
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CatalogView:
    """One page of a list, with links that keep the search."""

    entries: list[CatalogEntry]
    # Of the names, which is the one of the search.
    language: Language
    term: str
    category: str
    page: int
    page_count: int
    total: int
    previous_url: str | None
    next_url: str | None


class SupplierSite(ABC):
    """Routes, sessions and pagination. Subclasses choose names and markup."""

    name: str
    label: str
    account: Account
    stylesheet: str
    cookie: str
    page_size: int
    login_path: str
    logout_path: str
    home_path: str
    catalog_path: str
    documents_path: str
    username_field: str
    password_field: str
    term_field: str
    category_field: str
    page_field: str

    def __init__(self, revision=CURRENT_REVISION):
        self.entries = catalog(self.name, revision)
        self.sessions = set()

    def handle(self, request):
        if request.path == "/style.css":
            content = (ASSETS_DIRECTORY / self.stylesheet).read_bytes()
            return Response(content, content_type="text/css; charset=utf-8")
        if request.path == self.login_path and request.method == "POST":
            return self._log_in(request)
        if request.path in {"/", self.login_path}:
            return self._page(self.login_page())
        if request.session not in self.sessions:
            return self._redirect(self.login_path)

        if request.path == self.logout_path:
            self.sessions.discard(request.session)
            return self._redirect(self.login_path)
        if request.path == self.catalog_path:
            return self._page(self.catalog_page(self._view(request)))
        if request.path == self.home_path:
            return self._page(self.home_page())
        if request.path == self.documents_path:
            return self._page(self.documents_page(self._view(request)))
        return self._find_resource(request.path)

    @abstractmethod
    def login_page(self, rejected=False) -> str: ...

    def home_page(self) -> str:
        """Only for sites whose first page is not the catalog."""
        raise NotImplementedError

    @abstractmethod
    def catalog_page(self, view: CatalogView) -> str: ...

    @abstractmethod
    def product_page(self, entry) -> str: ...

    @abstractmethod
    def documents_page(self, view: CatalogView) -> str: ...

    @abstractmethod
    def not_found_page(self) -> str: ...

    @abstractmethod
    def product_url(self, entry) -> str: ...

    @abstractmethod
    def quote_url(self, entry) -> str: ...

    @abstractmethod
    def datasheet_url(self, entry) -> str: ...

    def accepts(self, form):
        """Check the login form; a site may also require its own token."""
        return (
            form.get(self.username_field),
            form.get(self.password_field),
        ) == (self.account.username, self.account.password)

    def _log_in(self, request):
        if not self.accepts(request.form):
            return self._page(self.login_page(rejected=True))
        token = secrets.token_urlsafe(16)
        self.sessions.add(token)
        cookie = f"{self.cookie}={token}; Path=/; HttpOnly; SameSite=Strict"
        return self._redirect(self.home_path, {"Set-Cookie": cookie})

    def _view(self, request):
        fields = {**request.query, **request.form}
        term = fields.get(self.term_field, "").strip()
        category = fields.get(self.category_field, "")
        found, language = search_entries(self.entries, term)
        if any(entry.product.category == category for entry in self.entries):
            found = [entry for entry in found if entry.product.category == category]
        else:
            category = ""

        page_count = max(1, -(-len(found) // self.page_size))
        try:
            page = min(max(1, int(fields.get(self.page_field, "1"))), page_count)
        except ValueError:
            page = 1

        def url(number):
            if not 1 <= number <= page_count:
                return None
            query = {self.page_field: number}
            if term:
                query[self.term_field] = term
            if category:
                query[self.category_field] = category
            return f"{request.path}?{urlencode(query)}"

        start = (page - 1) * self.page_size
        return CatalogView(
            entries=found[start : start + self.page_size],
            language=language,
            term=term,
            category=category,
            page=page,
            page_count=page_count,
            total=len(found),
            previous_url=url(page - 1),
            next_url=url(page + 1),
        )

    def _find_resource(self, path):
        for entry in self.entries:
            if path == self.product_url(entry):
                return self._page(self.product_page(entry))
            if entry.has_quote and path == self.quote_url(entry):
                return self._pdf(build_quote(self.label, entry))
            if entry.has_datasheet and path == self.datasheet_url(entry):
                return self._pdf(build_datasheet(self.label, entry))
        return self._page(self.not_found_page(), status=404)

    def _html(self, title, body):
        return (
            f'<!doctype html><html lang="{current_language()}"><head>'
            '<meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{escape(title)}</title>"
            '<link rel="icon" href="data:,">'
            f'<link rel="stylesheet" href="/style.css"></head><body>{body}</body></html>'
        )

    @staticmethod
    def _page(html, status=200):
        return Response(html.encode("utf-8"), status)

    @staticmethod
    def _pdf(content):
        return Response(content, content_type="application/pdf")

    @staticmethod
    def _redirect(location, headers=None):
        return Response(
            status=303,
            content_type="text/plain",
            headers={"Location": location, **(headers or {})},
        )


def category_icon(category):
    return (
        '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">'
        f"{CATEGORY_ICONS[category]}</svg>"
    )


def category_name(category):
    return escape(text(f"category.{category}"))


def category_options(chosen, empty_label):
    """Render select options, starting with one that filters nothing."""
    rendered = [f'<option value="">{escape(empty_label)}</option>']
    for category in CATEGORIES:
        selected = " selected" if category == chosen else ""
        name = category_name(category)
        rendered.append(f'<option value="{category}"{selected}>{name}</option>')
    return "".join(rendered)


def brazilian_number(value):
    """Write 1234.5 as 1.234,50 and 1234 as 1.234, whatever the language is.

    The profiles say how each supplier writes its numbers.
    """
    number = f"{value:,}" if isinstance(value, int) else f"{value:,.2f}"
    return number.translate(str.maketrans(",.", ".,"))
