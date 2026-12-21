"""Every selected supplier behind one start, one query and one close."""

from concurrent.futures import ThreadPoolExecutor, wait

from core.models import Item, Offer, OfferStatus
from services.portal_service import PortalServiceError
from services.supplier_portal_service import SupplierPortalService

MAX_CONSECUTIVE_FAILURES = 3


class SuppliersUnavailableError(Exception):
    """No selected supplier can answer anymore."""


class SupplierPool:
    """Query the suppliers at the same time, each one in its own thread.

    The thread of a supplier is the only one that uses its session, and its
    portal keeps its own request limit. A supplier that fails is set aside
    while the others keep answering.
    """

    def __init__(self, connections, log, cancel_event=None):
        self.log = log
        self.services = [
            SupplierPortalService(connection, log, cancel_event=cancel_event)
            for connection in connections
        ]
        self._threads = {}
        self._active = set()
        self._failures = {}

    def start(self):
        self._stop_threads()
        self._active = set()
        self._threads = {
            service: ThreadPoolExecutor(1, thread_name_prefix=service.profile.name)
            for service in self.services
        }
        self._run_in_all(self._open)
        self._require_active()

    def find_offers(self, item: Item) -> tuple[Offer, ...]:
        """Return one offer per supplier, always in the chosen order."""
        self._require_active()
        return tuple(self._run_in_all(self._find_offer, item))

    def close(self):
        self._stop_threads()
        for service in self.services:
            service.close()

    def _run_in_all(self, work, *arguments):
        """Wait for every supplier, even when one of them fails or is cancelled.

        So no thread is still busy when the next item starts or the pool closes.
        """
        futures = [
            thread.submit(work, service, *arguments)
            for service, thread in self._threads.items()
        ]
        wait(futures)
        return [future.result() for future in futures]

    def _stop_threads(self):
        for thread in self._threads.values():
            thread.shutdown()
        self._threads = {}

    def _open(self, service):
        try:
            service.start()
        except PortalServiceError as exc:
            self.log.error(str(exc))
            return
        self._failures[service] = 0
        self._active.add(service)
        self.log.info(f"{service.label}: acesso confirmado.")

    def _find_offer(self, service, item):
        if service not in self._active:
            return service.empty_offer(OfferStatus.ERROR)
        try:
            offer = service.find_offer(item)
        except PortalServiceError as exc:
            self.log.error(str(exc))
            self._failures[service] += 1
            if exc.fatal or self._failures[service] >= MAX_CONSECUTIVE_FAILURES:
                self._active.discard(service)
                self.log.error(f"{service.label}: fornecedor fora do restante do lote.")
            return service.empty_offer(OfferStatus.ERROR)
        self._failures[service] = 0
        return offer

    def _require_active(self):
        if not self._active:
            raise SuppliersUnavailableError(
                "Nenhum fornecedor escolhido está respondendo."
            )
