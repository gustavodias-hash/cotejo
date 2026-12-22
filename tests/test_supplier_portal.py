"""Product search, offers and supplier failures against the simulated portals."""

import threading
from unittest.mock import patch

from core.activity_log import LogLevel
from core.models import Item, MatchedBy, OfferStatus
from demo.dataset import PRODUCTS, SUPPLIER_A, SUPPLIER_B, catalog
from demo.site import Response
from services.portal_service import PortalCancelledError, PortalServiceError
from services.supplier_pool import SupplierPool, SuppliersUnavailableError
from services.supplier_portal_service import SupplierPortalService
from tests.support import PortalTestCase

GLOVE = PRODUCTS[10]
OTHER = PRODUCTS[21]


class SupplierPortalServiceTests(PortalTestCase):
    def service(self, name=SUPPLIER_A, **limits):
        service = SupplierPortalService(self.connection(name, **limits), self.log)
        self.addCleanup(service.close)
        service.start()
        return service

    def test_offer_has_every_detail_of_the_catalog_in_both_portals(self):
        for name in (SUPPLIER_A, SUPPLIER_B):
            service = self.service(name)
            for entry in catalog(name)[:12]:
                with self.subTest(supplier=name, product=entry.product.sku):
                    offer = service.find_offer(Item(ean=entry.product.ean))
                    self.assertTrue(offer.found)
                    self.assertEqual(offer.matched_by, MatchedBy.EAN)
                    self.assertEqual(offer.sku, entry.product.sku)
                    self.assertEqual(offer.price, entry.price)
                    self.assertEqual(offer.lead_time_days, entry.lead_time_days)
                    self.assertEqual(offer.warehouses, entry.warehouses)
                    self.assertTrue(offer.contact)

    def test_sku_is_used_when_there_is_no_ean(self):
        offer = self.service().find_offer(Item(sku=GLOVE.sku.lower()))
        self.assertEqual(offer.matched_by, MatchedBy.SKU)
        self.assertEqual(offer.ean, GLOVE.ean)

    def test_description_is_the_last_resort(self):
        for name in (SUPPLIER_A, SUPPLIER_B):
            with self.subTest(name=name):
                item = Item(sku="INEXISTENTE", description=OTHER.description.upper())
                offer = self.service(name).find_offer(item)
                self.assertEqual(offer.matched_by, MatchedBy.DESCRIPTION)
                self.assertEqual(offer.ean, OTHER.ean)

    def test_partial_description_needs_a_single_result(self):
        service = self.service()
        offer = service.find_offer(Item(description="disjuntor"))
        self.assertEqual(offer.ean, OTHER.ean)
        offer = service.find_offer(Item(description="caixa"))
        self.assertEqual(offer.status, OfferStatus.NOT_FOUND)

    def test_product_with_another_ean_is_refused(self):
        item = Item(ean="2990000000004", sku=GLOVE.sku, description=GLOVE.description)
        offer = self.service().find_offer(item)
        self.assertEqual(offer.status, OfferStatus.NOT_FOUND)

    def test_search_follows_the_next_pages(self):
        service = self.service()
        last = catalog(SUPPLIER_A)[-1].product
        # An empty search lists the whole catalog, like a portal that ignores it.
        page = service._client.search("")
        found: list[str] = []
        while page is not None:
            found.extend(row.sku for row in service._read_rows(page.document))
            href = service._next_page(page.document)
            page = service._client.fetch_page(page.url, href) if href else None
        self.assertEqual(len(found), len(catalog(SUPPLIER_A)))
        self.assertEqual(found[-1], last.sku)

    def test_retry_is_logged_as_a_warning(self):
        service = self.service()
        self.portals[SUPPLIER_A].fail_next("POST", "/catalogo", status=503)
        self.assertTrue(service.find_offer(Item(ean=GLOVE.ean)).found)
        (warning,) = self.log.messages(LogLevel.WARNING)
        self.assertIn("resposta 503; tentativa 2 de 4", warning)

    def test_huge_page_is_refused_with_a_clear_message(self):
        service = self.service()
        page = Response(b" " * (5 * 1024 * 1024 + 1))
        with patch("demo.site.SupplierSite._page", return_value=page):
            with self.assertRaisesRegex(PortalServiceError, "limite de 5 MB"):
                service.find_offer(Item(ean=GLOVE.ean))

    def test_errors_are_safe_to_show(self):
        service = self.service(max_attempts=1)
        self.portals[SUPPLIER_A].fail_next("POST", "/catalogo", status=503)
        with self.assertRaises(PortalServiceError) as caught:
            service.find_offer(Item(ean=GLOVE.ean))
        self.assertFalse(caught.exception.fatal)
        self.assertNotIn("127.0.0.1", str(caught.exception))
        self.assertIn("indisponível", str(caught.exception))


class SupplierPoolTests(PortalTestCase):
    def pool(self, cancel_event=None, **limits):
        connections = [
            self.connection(SUPPLIER_A, **limits),
            self.connection(SUPPLIER_B, **limits),
        ]
        pool = SupplierPool(connections, self.log, cancel_event)
        self.addCleanup(pool.close)
        return pool

    def test_one_offer_per_supplier_in_the_chosen_order(self):
        pool = self.pool()
        pool.start()
        offers = pool.find_offers(Item(ean=GLOVE.ean))
        self.assertEqual([offer.supplier for offer in offers], [SUPPLIER_A, SUPPLIER_B])
        # The second supplier does not sell this product.
        self.assertEqual(
            [offer.status for offer in offers],
            [OfferStatus.FOUND, OfferStatus.NOT_FOUND],
        )

    def test_suppliers_are_queried_at_the_same_time_each_in_one_thread(self):
        pool = self.pool()
        # Every call waits for the other supplier, so taking turns would time out.
        together = threading.Barrier(2, timeout=10)
        threads: dict[str, set[int]] = {s.label: set() for s in pool.services}
        for service in pool.services:
            for name in ("start", "find_offer"):
                original = getattr(service, name)

                def meet(*arguments, service=service, original=original):
                    together.wait()
                    threads[service.label].add(threading.get_ident())
                    return original(*arguments)

                setattr(service, name, meet)
        pool.start()
        for product in PRODUCTS[21:24]:
            offers = pool.find_offers(Item(ean=product.ean))
            self.assertEqual([o.supplier for o in offers], [SUPPLIER_A, SUPPLIER_B])
        first, second = threads.values()
        self.assertEqual((len(first), len(second)), (1, 1))
        self.assertNotEqual(first, second)

    def test_each_supplier_keeps_its_own_request_limit(self):
        connections = [
            self.connection(SUPPLIER_A, requests_per_second=20),
            self.connection(SUPPLIER_B, requests_per_second=40),
        ]
        pool = SupplierPool(connections, self.log)
        self.addCleanup(pool.close)
        pool.start()
        for product in PRODUCTS[21:24]:
            pool.find_offers(Item(ean=product.ean))
        for name, rate in ((SUPPLIER_A, 20), (SUPPLIER_B, 40)):
            times = [request.time for request in self.portals[name].received]
            minimum = (len(times) - 1) / rate
            self.assertGreaterEqual(times[-1] - times[0], minimum - 0.04, name)

    def test_slow_supplier_does_not_change_the_order(self):
        pool = self.pool()
        pool.start()
        self.portals[SUPPLIER_A].fail_next(
            "POST", "/catalogo", status=503, delay=0.2, times=2
        )
        offers = pool.find_offers(Item(ean=OTHER.ean))
        self.assertEqual([o.supplier for o in offers], [SUPPLIER_A, SUPPLIER_B])
        self.assertTrue(all(offer.found for offer in offers))

    def test_supplier_that_refuses_the_login_is_left_out(self):
        self.portals[SUPPLIER_B].fail_next("POST", "/signin", status=500)
        pool = self.pool()
        pool.start()
        offers = pool.find_offers(Item(ean=OTHER.ean))
        self.assertEqual(
            [offer.status for offer in offers], [OfferStatus.FOUND, OfferStatus.ERROR]
        )

    def test_supplier_leaves_after_three_failures_in_a_row(self):
        pool = self.pool(max_attempts=1)
        pool.start()
        self.portals[SUPPLIER_B].fail_next("GET", "/shop", status=503, times=3)
        item = Item(ean=OTHER.ean)
        for _ in range(4):
            self.assertEqual(pool.find_offers(item)[1].status, OfferStatus.ERROR)
        self.assertIn("fora do restante do lote", self.log.text)
        self.assertTrue(pool.find_offers(item)[0].found)

    def test_a_good_answer_resets_the_count(self):
        pool = self.pool(max_attempts=1)
        pool.start()
        item = Item(ean=OTHER.ean)
        for _ in range(2):
            self.portals[SUPPLIER_B].fail_next("GET", "/shop", status=503, times=2)
            for _ in range(2):
                self.assertFalse(pool.find_offers(item)[1].found)
            self.assertTrue(pool.find_offers(item)[1].found)

    def test_no_supplier_left(self):
        self.portals[SUPPLIER_A].fail_next("POST", "/entrar", status=500)
        self.portals[SUPPLIER_B].fail_next("POST", "/signin", status=500)
        with self.assertRaises(SuppliersUnavailableError):
            self.pool().start()

    def test_cancellation_stops_every_supplier_before_the_next_step(self):
        cancel = threading.Event()
        pool = self.pool(cancel)
        pool.start()
        for service in pool.services:
            # The stop arrives between the search and the page of the product.
            original = service.find_product

            def stop_after(item, original=original):
                match = original(item)
                cancel.set()
                return match

            service.find_product = stop_after
        with self.assertRaises(PortalCancelledError):
            pool.find_offers(Item(ean=OTHER.ean))
        paths = {
            request.path
            for name in (SUPPLIER_A, SUPPLIER_B)
            for request in self.portals[name].received
        }
        pages = {f"/catalogo/{OTHER.number}", f"/shop/{OTHER.sku.lower()}"}
        self.assertEqual(paths & pages, set())

        pool.close()
        running = {thread.name for thread in threading.enumerate()}
        self.assertEqual(running & {f"{SUPPLIER_A}_0", f"{SUPPLIER_B}_0"}, set())

    def test_cancellation_passes_through(self):
        cancel = threading.Event()
        pool = self.pool(cancel)
        pool.start()
        cancel.set()
        with self.assertRaises(PortalCancelledError):
            pool.find_offers(Item(ean=GLOVE.ean))
