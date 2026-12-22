"""Documents portal: quotes and datasheets in PDF."""

from urllib.parse import unquote

from config.profile import DocumentKind, ElementSelector
from core.i18n import text
from core.models import Item
from services.portal_http_parser import HtmlNode
from services.portal_service import PortalService, PortalServiceError

_LINK = ElementSelector(tag="a", value_attribute="href", attribute="href")


class DocumentsPortalService(PortalService):
    def fetch_document(self, item: Item, kind: DocumentKind) -> bytes | None:
        """Return the PDF, or None when the product or the document is missing."""
        match = self.find_product(item)
        if match is None:
            return None

        page = self.open_product(match)
        href = self._find_link(page.document, kind)
        if href is None:
            return None

        with self._translated_errors():
            content = self._client.fetch_bytes(page.url, href)
        if not content.startswith(b"%PDF-"):
            raise PortalServiceError(text("documents.not_a_pdf", supplier=self.label))
        return content

    def _find_link(self, document: HtmlNode, kind: DocumentKind) -> str | None:
        for node in document.select_all(_LINK):
            href = node.attributes.get("href") or ""
            if self.profile.documents.matches(kind, unquote(href).lower()):
                return href
        return None
