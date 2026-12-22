"""Supplier portal: stock by warehouse, price, lead time and contact."""

from core.i18n import text
from core.models import Item, Offer, OfferStatus, Warehouse
from services.number_parser import parse_decimal, parse_integer
from services.portal_http_parser import HtmlNode
from services.portal_service import PortalService


class SupplierPortalService(PortalService):
    def find_offer(self, item: Item) -> Offer:
        match = self.find_product(item)
        if match is None:
            return self.empty_offer(OfferStatus.NOT_FOUND)

        document = self.open_product(match).document
        details = self.profile.details
        separator = details.decimal_separator
        price = parse_decimal(document.value(details.price), separator)
        if price is None or price <= 0:
            price = None
            self.log.warning(
                text(
                    "portal.unreadable_price",
                    supplier=self.label,
                    description=match.description,
                )
            )
        return Offer(
            supplier=self.profile.name,
            supplier_label=self.label,
            status=OfferStatus.FOUND,
            matched_by=match.matched_by,
            ean=match.ean,
            sku=match.sku,
            description=match.description,
            warehouses=self._read_warehouses(document),
            price=price,
            lead_time_days=parse_integer(document.value(details.lead_time), separator),
            contact=document.value(details.contact),
        )

    def empty_offer(self, status: OfferStatus) -> Offer:
        return Offer(self.profile.name, self.label, status)

    def _read_warehouses(self, document: HtmlNode) -> tuple[Warehouse, ...]:
        details = self.profile.details
        warehouses = []
        for node in document.select_all(details.warehouse):
            quantity = parse_integer(
                node.value(details.warehouse_quantity), details.decimal_separator
            )
            if quantity is not None:
                warehouses.append(
                    Warehouse(node.value(details.warehouse_name), quantity)
                )
        return tuple(warehouses)
