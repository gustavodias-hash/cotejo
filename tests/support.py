"""Builders and simulated portals shared by the tests."""

import socket
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import keyring
import keyring.errors
from keyring.backend import KeyringBackend

from config.profile import load_profile
from config.settings import Connection
from core.activity_log import ActivityLog, LogEntry
from core.models import Offer, OfferStatus, Warehouse
from demo.dataset import SUPPLIER_A, SUPPLIER_B
from demo.portal import DemoPortals

LABELS = {
    SUPPLIER_A: "Ferrajuba Suprimentos (demo)",
    SUPPLIER_B: "Maruvira Distribuidora (demo)",
}


class RecordedLog(ActivityLog):
    """Keep the entries so a test can read them."""

    def __init__(self):
        self.entries: list[LogEntry] = []
        super().__init__(self.entries.append)

    @property
    def text(self):
        return "\n".join(entry.message for entry in self.entries)

    def messages(self, level):
        return [entry.message for entry in self.entries if entry.level == level]


def make_offer(price="10.00", days=3, stock=5, supplier=SUPPLIER_A, **changes):
    values = {
        "supplier": supplier,
        "supplier_label": LABELS.get(supplier, supplier),
        "status": OfferStatus.FOUND,
        "warehouses": () if stock is None else (Warehouse("Central", stock),),
        "price": None if price is None else Decimal(price),
        "lead_time_days": days,
    }
    return Offer(**{**values, **changes})


def missing_offer(status=OfferStatus.NOT_FOUND, supplier=SUPPLIER_A):
    return Offer(supplier, LABELS.get(supplier, supplier), status)


def limited(connection, **limits):
    """Change the request limits of a connection."""
    profile = connection.profile
    return replace(
        connection,
        profile=replace(profile, limits=replace(profile.limits, **limits)),
    )


class FakeKeyring(KeyringBackend):
    """A vault in memory; ``failure`` is raised by every change."""

    priority = 5

    def __init__(self):
        super().__init__()
        self.passwords = {}
        self.failure = None

    def get_password(self, service, username):
        return self.passwords.get((service, username))

    def set_password(self, service, username, password):
        if self.failure is not None:
            raise self.failure
        self.passwords[service, username] = password

    def delete_password(self, service, username):
        if self.failure is not None:
            raise self.failure
        if self.passwords.pop((service, username), None) is None:
            raise keyring.errors.PasswordDeleteError(service)


def use_fake_vault(test):
    """Replace the vault until the end of one test."""
    fake = FakeKeyring()
    test.addCleanup(keyring.set_keyring, keyring.get_keyring())
    keyring.set_keyring(fake)
    return fake


class NetworkGuardMixin(unittest.TestCase):
    """Fail any connection that would leave this computer."""

    def setUp(self):
        super().setUp()
        connect = socket.socket.connect

        def guarded(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                self.assertEqual(address[0], "127.0.0.1")
            return connect(sock, address)

        guard = patch.object(socket.socket, "connect", guarded)
        guard.start()
        self.addCleanup(guard.stop)


class PortalTestCase(NetworkGuardMixin):
    """Give each test its own simulated portals and a temporary folder."""

    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.portals = DemoPortals().start()
        self.addCleanup(self.portals.stop)
        self.log = RecordedLog()

    def connection(self, name=SUPPLIER_A, **limits):
        """Connect with short waits; ``limits`` replaces the ones of the test."""
        connection = Connection(load_profile(name), self.portals[name].account)
        fast = {"requests_per_second": 1000, "backoff_seconds": 0.01}
        return limited(connection, **{**fast, **limits})

    def connections(self):
        return [self.connection(SUPPLIER_A), self.connection(SUPPLIER_B)]

    def requests_to(self, name, method, path):
        return [
            request
            for request in self.portals[name].received
            if (request.method, request.path) == (method, path)
        ]
