"""HTTP client: scripted answers for the rules, simulated portals for the flow."""

import io
import threading
import time
import unittest
from dataclasses import replace
from typing import cast
from unittest.mock import patch

import requests

from config.profile import load_profile
from config.settings import Account, Connection
from demo.dataset import PRODUCTS, SUPPLIER_A, SUPPLIER_B
from services.number_parser import parse_decimal, parse_integer
from services.portal_http_client import (
    PART_BYTES,
    SIZE_LIMITS,
    PortalHttpAuthenticationError,
    PortalHttpCancellationError,
    PortalHttpClient,
    PortalHttpError,
    PortalHttpResourceError,
    PortalHttpSearchError,
    PortalHttpSessionError,
)
from services.portal_http_parser import parse_html
from tests.support import PortalTestCase, limited

BASE_URL = "https://portal.test"
LOGIN_PAGE = (
    '<form method="post" action="/sessao"><input type="hidden" name="token" value="t1">'
    '<input name="conta"><input type="password" name="chave">'
    '<button name="acao" value="entrar">Entrar</button></form>'
)
SEARCH_PAGE = (
    '<form method="post" action="/busca"><input name="termo">'
    '<input type="hidden" name="pagina" value="1">'
    '<select name="categoria"><option value="x">x</option></select></form>'
)


def answer(text="", status=200, location=None, retry_after=None):
    response = requests.Response()
    response.raw = io.BytesIO(text.encode())
    response.encoding = "utf-8"
    response.status_code = status
    for name, value in (("Location", location), ("Retry-After", retry_after)):
        if value:
            response.headers[name] = value
    return response


class ScriptedSession:
    """Return the planned answers in order and record the requests."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        self.closed = False

    def request(self, method, url, params=None, data=None, **options):
        assert options["allow_redirects"] is False
        assert options["timeout"]
        assert options["stream"] is True
        self.requests.append((method, url, dict(params or data or [])))
        planned = self.answers.pop(0)
        if isinstance(planned, Exception):
            raise planned
        planned.url = url
        return planned

    def close(self):
        self.closed = True


class ScriptedClientTests(unittest.TestCase):
    def client(self, *answers, started=True, repeatable=True, cancel_event=None):
        profile = load_profile(SUPPLIER_A)
        search = replace(profile.search, repeatable=repeatable)
        connection = limited(
            Connection(
                replace(profile, search=search), Account(BASE_URL, "demo", "senha")
            ),
            requests_per_second=100000,
            backoff_seconds=0.001,
            max_attempts=3,
        )
        opening = (answer(LOGIN_PAGE), answer(SEARCH_PAGE)) if started else ()
        self.session = ScriptedSession(*opening, *answers)
        self.retries: list[tuple[str, int, int, float]] = []
        client = PortalHttpClient(
            connection,
            cancel_event=cancel_event,
            on_retry=lambda *details: self.retries.append(details),
            # The client uses only request() and close(), and the double has both.
            session_factory=lambda: cast(requests.Session, self.session),
        )
        if started:
            client.start()
            self.session.requests.clear()
        return client

    def methods(self):
        return [request[0] for request in self.session.requests]

    def test_login_sends_hidden_fields_and_the_button(self):
        client = self.client(answer(LOGIN_PAGE), answer(SEARCH_PAGE), started=False)
        client.start()
        fields = {"token": "t1", "conta": "demo", "chave": "senha", "acao": "entrar"}
        self.assertEqual(
            self.session.requests[1], ("POST", f"{BASE_URL}/sessao", fields)
        )

    def test_search_sends_the_term_and_the_fixed_fields(self):
        self.client(answer(SEARCH_PAGE)).search("abc")
        fields = {"pagina": "1", "categoria": "", "termo": "abc"}
        self.assertEqual(self.session.requests, [("POST", f"{BASE_URL}/busca", fields)])

    def test_temporary_answers_are_repeated_with_a_growing_wait(self):
        client = self.client(answer(status=503), answer(status=500), answer("ok"))
        self.assertEqual(client.fetch_bytes(BASE_URL, "/a.pdf"), b"ok")
        self.assertEqual(self.methods(), ["GET"] * 3)
        self.assertEqual(
            self.retries, [("resposta 503", 2, 3, 0.001), ("resposta 500", 3, 3, 0.002)]
        )

    def test_timeouts_are_repeated_up_to_the_limit(self):
        client = self.client(*[requests.ReadTimeout()] * 3)
        with self.assertRaises(PortalHttpResourceError) as caught:
            client.fetch_bytes(BASE_URL, "/a.pdf")
        self.assertEqual(caught.exception.code, "temporary")
        self.assertEqual(self.methods(), ["GET"] * 3)

    def test_permanent_errors_are_not_repeated(self):
        client = self.client(answer(status=404))
        with self.assertRaises(PortalHttpResourceError):
            client.fetch_bytes(BASE_URL, "/a.pdf")
        self.assertEqual(self.methods(), ["GET"])

    def test_login_post_that_may_have_worked_is_never_repeated(self):
        for failure in (answer(status=503), requests.ReadTimeout()):
            with self.subTest(failure=failure):
                client = self.client(answer(LOGIN_PAGE), failure, started=False)
                with self.assertRaises(PortalHttpAuthenticationError):
                    client.start()
                self.assertEqual(self.methods(), ["GET", "POST"])
                self.assertTrue(self.session.closed)

    def test_login_post_that_never_arrived_is_repeated(self):
        for failure in (answer(status=429), requests.ConnectTimeout()):
            with self.subTest(failure=failure):
                client = self.client(
                    answer(LOGIN_PAGE), failure, answer(SEARCH_PAGE), started=False
                )
                client.start()
                self.assertEqual(self.methods(), ["GET", "POST", "POST"])

    def test_search_post_repeats_only_when_the_profile_allows(self):
        self.client(answer(status=503), answer(SEARCH_PAGE)).search("abc")
        self.assertEqual(self.methods(), ["POST", "POST"])

        client = self.client(answer(status=503), repeatable=False)
        with self.assertRaises(PortalHttpSearchError):
            client.search("abc")
        self.assertEqual(self.methods(), ["POST"])

    def test_failure_after_a_post_redirect_repeats_only_the_get(self):
        client = self.client(
            answer(status=303, location="/resultado"),
            answer(status=502),
            answer(SEARCH_PAGE),
            repeatable=False,
        )
        client.search("abc")
        self.assertEqual(self.methods(), ["POST", "GET", "GET"])

    def test_redirect_rules(self):
        cases = ((301, "GET"), (302, "GET"), (303, "GET"), (307, "POST"), (308, "POST"))
        for status, method in cases:
            with self.subTest(status=status):
                self.client(
                    answer(status=status, location="/novo"), answer(SEARCH_PAGE)
                ).search("abc")
                self.assertEqual(self.methods(), ["POST", method])
                self.assertEqual(bool(self.session.requests[1][2]), method == "POST")

    def test_redirects_cannot_leak_the_form_or_loop(self):
        client = self.client(answer(status=307, location="https://outro.test/"))
        with self.assertRaises(PortalHttpSearchError) as caught:
            client.search("abc")
        self.assertEqual(caught.exception.code, "cross_origin")

        client = self.client(*[answer(status=302, location="/a") for _ in range(11)])
        with self.assertRaises(PortalHttpResourceError):
            client.fetch_bytes(BASE_URL, "/a")

    def test_redirect_from_https_to_http_is_refused(self):
        for location in ("http://portal.test/a", "http://127.0.0.1/a"):
            with self.subTest(location=location):
                client = self.client(answer(status=302, location=location))
                with self.assertRaises(PortalHttpResourceError) as caught:
                    client.fetch_bytes(BASE_URL, "/a.pdf")
                self.assertEqual(caught.exception.code, "insecure_redirect")
                self.assertEqual(self.methods(), ["GET"])

        client = self.client(answer(status=303, location="http://portal.test/a"))
        with self.assertRaises(PortalHttpSearchError) as refused:
            client.search("abc")
        self.assertEqual(refused.exception.code, "insecure_redirect")
        self.assertEqual(self.methods(), ["POST"])

    def test_http_address_receives_no_request(self):
        client = self.client(started=False)
        account = Account("http://portal.test", "demo", "senha")
        client._connection = replace(client._connection, account=account)
        with self.assertRaises(PortalHttpAuthenticationError) as caught:
            client.start()
        self.assertEqual(caught.exception.code, "insecure_address")
        self.assertEqual(self.session.requests, [])

    def test_body_is_read_only_up_to_the_limit(self):
        limits = {"page": 2 * PART_BYTES, "file": 4 * PART_BYTES}
        with patch.dict(SIZE_LIMITS, limits):
            exact = answer("x" * limits["file"])
            content = self.client(exact).fetch_bytes(BASE_URL, "/a.pdf")
            self.assertEqual(len(content), limits["file"])

            endless = answer("x" * 100 * PART_BYTES)
            client = self.client(endless)
            with self.assertRaises(PortalHttpResourceError) as caught:
                client.fetch_bytes(BASE_URL, "/a.pdf")
            self.assertEqual(caught.exception.code, "file_too_large")
            self.assertEqual(self.methods(), ["GET"])

            client = self.client(answer("x" * (limits["page"] + 1)))
            with self.assertRaises(PortalHttpResourceError) as caught:
                client.fetch_page(BASE_URL, "/a")
            self.assertEqual(caught.exception.code, "page_too_large")

    def test_answer_that_never_ends_counts_as_a_timeout(self):
        client = self.client(*[answer("lento") for _ in range(3)])
        with patch("services.portal_http_client.TRANSFER_SECONDS", -1):
            with self.assertRaises(PortalHttpResourceError) as caught:
                client.fetch_bytes(BASE_URL, "/a.pdf")
        self.assertEqual(caught.exception.code, "temporary")
        self.assertEqual(self.retries[0][0], "tempo esgotado")

    def test_links_to_other_sites_are_refused(self):
        client = self.client()
        for href in ("https://outro.test/a", "//outro.test/a", "file:///a"):
            with self.subTest(href=href):
                with self.assertRaises(PortalHttpResourceError):
                    client.fetch_page(BASE_URL, href)
        self.assertEqual(self.session.requests, [])

    def test_expired_session_is_recognized(self):
        client = self.client(answer(LOGIN_PAGE))
        with self.assertRaises(PortalHttpSessionError) as caught:
            client.search("abc")
        self.assertEqual(caught.exception.code, "expired")

    def test_search_page_without_the_expected_form_is_refused(self):
        other_form = SEARCH_PAGE.replace('name="termo"', 'name="q"')
        client = self.client(answer(LOGIN_PAGE), answer(other_form), started=False)
        with self.assertRaises(PortalHttpAuthenticationError) as caught:
            client.start()
        self.assertEqual(caught.exception.code, "unexpected_page")

    def test_missing_configuration_and_closed_client(self):
        client = PortalHttpClient(
            Connection(load_profile(SUPPLIER_A), Account(BASE_URL))
        )
        with self.assertRaises(PortalHttpAuthenticationError) as caught:
            client.start()
        self.assertEqual(caught.exception.code, "not_configured")
        with self.assertRaises(PortalHttpSessionError):
            client.search("abc")

    def test_cancellation_interrupts_the_wait_between_attempts(self):
        cancel = threading.Event()
        client = self.client(answer(status=429, retry_after="30"), cancel_event=cancel)
        timer = threading.Timer(0.05, cancel.set)
        timer.start()
        self.addCleanup(timer.join)
        started = time.monotonic()
        with self.assertRaises(PortalHttpCancellationError):
            client.fetch_bytes(BASE_URL, "/a.pdf")
        self.assertLess(time.monotonic() - started, 5)


class SimulatedPortalClientTests(PortalTestCase):
    def start(self, name=SUPPLIER_A, **limits):
        client = PortalHttpClient(self.connection(name, **limits))
        self.addCleanup(client.close)
        client.start()
        return client

    def test_both_portals_accept_the_login_of_their_profile(self):
        for name in (SUPPLIER_A, SUPPLIER_B):
            with self.subTest(name=name):
                page = self.start(name).search(PRODUCTS[0].ean)
                rows = page.document.select_all(load_profile(name).search.result)
                self.assertEqual(len(rows), 1)

    def test_wrong_password(self):
        for name in (SUPPLIER_A, SUPPLIER_B):
            connection = self.connection(name)
            account = replace(connection.account, password="errada")
            client = PortalHttpClient(replace(connection, account=account))
            with self.subTest(name=name):
                with self.assertRaises(PortalHttpAuthenticationError) as caught:
                    client.start()
                self.assertEqual(caught.exception.code, "refused")

    def test_profile_of_another_supplier_does_not_work(self):
        connection = replace(
            self.connection(SUPPLIER_A), account=self.portals[SUPPLIER_B].account
        )
        with self.assertRaises(PortalHttpError):
            PortalHttpClient(connection).start()

    def test_retry_after_real_failures(self):
        client = self.start()
        self.portals[SUPPLIER_A].fail_next("POST", "/catalogo", status=503, times=2)
        client.search("chave")
        self.assertEqual(len(self.requests_to(SUPPLIER_A, "POST", "/catalogo")), 3)

    def test_login_with_effect_is_not_sent_twice(self):
        portal = self.portals[SUPPLIER_A]
        portal.fail_next("POST", "/entrar", status=500, after_processing=True)
        with self.assertRaises(PortalHttpAuthenticationError):
            self.start()
        self.assertEqual(len(self.requests_to(SUPPLIER_A, "POST", "/entrar")), 1)
        self.assertEqual(len(portal.site.sessions), 1)

    def test_requests_respect_the_limit_of_the_profile(self):
        client = self.start(requests_per_second=20)
        for _ in range(4):
            client.search("chave")
        times = [request.time for request in self.portals[SUPPLIER_A].received]
        self.assertGreaterEqual(len(times), 7)
        # One request may arrive late, but the total time cannot shrink.
        minimum = (len(times) - 1) / 20
        self.assertGreaterEqual(times[-1] - times[0], minimum - 0.04)


class ParserTests(unittest.TestCase):
    def test_selectors_read_nested_text_and_attributes(self):
        document = parse_html(
            '<table><tr class="r"><td class="n"> A <b>B</b>\n C</td>'
            '<td><data class="q" value="7">sete</data></td></tr><tr class="r"></table>'
        )
        details = load_profile(SUPPLIER_A).details
        quantity = replace(details.warehouse_quantity, css_class="q")
        name = replace(details.warehouse_name, css_class="n")
        self.assertEqual(document.value(quantity), "7")
        self.assertEqual(document.value(name), "A B C")
        self.assertEqual(document.value(replace(name, css_class="ausente")), "")

    def test_numbers_follow_the_separator_of_the_profile(self):
        self.assertEqual(str(parse_decimal("R$ 1.234,50", ",")), "1234.50")
        self.assertEqual(str(parse_decimal("1,234.50", ".")), "1234.50")
        self.assertEqual(parse_integer("1.250 un", ","), 1250)
        for text in ("", "sob consulta"):
            self.assertIsNone(parse_decimal(text, ","))


if __name__ == "__main__":
    unittest.main()
