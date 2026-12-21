"""Every selected supplier behind one start, one query and one close."""

from core.models import Item, Offer, OfferStatus
from services.portal_service import PortalServiceError
from services.supplier_portal_service import SupplierPortalService

MAX_CONSECUTIVE_FAILURES = 3


class SuppliersUnavailableError(Exception):
    """No selected supplier can answer anymore."""


class SupplierPool:
    """A supplier that fails is set aside while the others keep answering."""

    def __init__(self, connections, log, cancel_event=None):
        self.log = log
        self.services = [
            SupplierPortalService(connection, log, cancel_event=cancel_event)
            for connection in connections
        ]
        self._active = []
        self._failures = {}

    def start(self):
        self._active = []
        for service in self.services:
            try:
                service.start()
            except PortalServiceError as exc:
                self.log.error(str(exc))
                continue
            self._active.append(service)
            self._failures[service] = 0
            self.log.info(f"{service.label}: acesso confirmado.")
        self._require_active()

    def find_offers(self, item: Item) -> tuple[Offer, ...]:
        self._require_active()
        return tuple(self._find_offer(service, item) for service in self.services)

    def close(self):
        for service in self.services:
            service.close()

    def _find_offer(self, service, item):
        if service not in self._active:
            return service.empty_offer(OfferStatus.ERROR)
        try:
            offer = service.find_offer(item)
        except PortalServiceError as exc:
            self.log.error(str(exc))
            self._failures[service] += 1
            if exc.fatal or self._failures[service] >= MAX_CONSECUTIVE_FAILURES:
                self._active.remove(service)
                self.log.error(f"{service.label}: fornecedor fora do restante do lote.")
            return service.empty_offer(OfferStatus.ERROR)
        self._failures[service] = 0
        return offer

    def _require_active(self):
        if not self._active:
            raise SuppliersUnavailableError(
                "Nenhum fornecedor escolhido está respondendo."
            )
