"""Passwords: where they come from and the places they never reach."""

import logging
import os
import shutil
import zipfile
from dataclasses import replace
from unittest.mock import patch

import keyring
from keyring.backends.fail import Keyring as MissingKeyring

from config import vault
from config.profile import PROFILES_DIRECTORY
from config.settings import ApplicationSettings, DemoSettings
from core.activity_log import export_log
from demo import spreadsheets
from demo.dataset import SUPPLIER_A
from operations.access import check_access
from operations.context import OperationContext
from operations.lookup import BatchRequest, run_batch
from tests.support import PortalTestCase, use_fake_vault

SECRET = "Senha-Sintetica-7391"
SAMPLE = spreadsheets.SAMPLES_DIRECTORY / spreadsheets.REPLENISHMENT


class VaultTestCase(PortalTestCase):
    """One real profile, outside the demo mode, over a simulated portal."""

    def setUp(self):
        super().setUp()
        self.vault = use_fake_vault(self)
        self.data = self.directory / "dados"
        site = self.portals[SUPPLIER_A].site
        site.account = replace(site.account, password=SECRET)
        profiles = self.directory / "perfis"
        profiles.mkdir()
        shutil.copy(
            PROFILES_DIRECTORY / f"{SUPPLIER_A}.json", profiles / "atacado.json"
        )
        environment = {
            "COTEJO_ATACADO_URL": self.portals[SUPPLIER_A].base_url,
            "COTEJO_ATACADO_USERNAME": site.account.username,
            "COTEJO_ATACADO_PASSWORD": "senha-do-env",
            "COTEJO_DATA_DIR": str(self.data),
        }
        change = patch.dict(os.environ, environment)
        change.start()
        self.addCleanup(change.stop)
        self.settings = ApplicationSettings()
        self.settings.profiles_directory = profiles

    def password(self):
        return self.settings.connection("atacado").account.password


class PasswordOrderTests(VaultTestCase):
    def test_typed_password_then_the_vault_then_the_env_file(self):
        self.assertEqual(self.password(), "senha-do-env")
        self.settings.remember_password("atacado", "do-cofre")
        self.assertEqual(self.vault.passwords, {("Cotejo", "atacado"): "do-cofre"})
        self.assertEqual(self.password(), "do-cofre")
        self.settings.set_credentials("atacado", "", "digitada")
        self.assertEqual(self.password(), "digitada")
        self.settings.forget_password("atacado")
        self.assertEqual(self.password(), "senha-do-env")
        self.assertEqual(self.vault.passwords, {})
        self.settings.forget_password("atacado")  # nothing left to remove

    def test_everything_else_works_without_a_vault(self):
        self.settings.remember_password("atacado", "do-cofre")
        keyring.set_keyring(MissingKeyring())
        self.assertFalse(self.settings.can_remember_passwords)
        self.assertFalse(self.settings.remembers_password("atacado"))
        self.assertEqual(self.password(), "senha-do-env")
        self.settings.remember_password("atacado", "outra")
        self.settings.forget_password("atacado")

    def test_vault_that_writes_plain_text_is_not_used(self):
        with patch.object(type(self.vault), "priority", 0.5):
            self.assertFalse(vault.is_available())

    def test_demo_mode_ignores_the_vault(self):
        self.vault.passwords["Cotejo", SUPPLIER_A] = "do-cofre"
        self.settings.profiles_directory = PROFILES_DIRECTORY
        self.settings.demo = DemoSettings(
            self.portals.accounts, self.directory, self.directory
        )
        self.settings.remember_password("atacado", SECRET)
        self.assertNotIn(("Cotejo", "atacado"), self.vault.passwords)
        account = self.settings.connection(SUPPLIER_A).account
        self.assertEqual(account.password, SECRET)

    def test_vault_errors_never_carry_the_password(self):
        self.vault.failure = OSError(f"could not write {SECRET}")
        for change in (
            lambda: vault.save_password("atacado", SECRET),
            lambda: vault.forget_password("atacado"),
        ):
            with self.assertRaises(vault.VaultError) as caught:
                change()
            self.assertNotIn(SECRET, str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)
            self.assertTrue(caught.exception.__suppress_context__)


class PasswordLeakTests(VaultTestCase):
    def run_everything(self):
        """Use the password as the program does and return the technical log."""
        entries = []

        def receive(event, payload):
            if event == "log":
                entries.append(payload)

        self.settings.remember_password("atacado", SECRET)
        self.settings.preferences.profiles = ["atacado"]
        self.settings.save_preferences()
        with self.assertLogs(level=logging.DEBUG) as technical:
            logging.getLogger("tests").debug("start")
            connection = self.settings.connection("atacado")
            context = OperationContext(receive)
            self.assertEqual(check_access(context, connection).status, "completed")
            # A refused login has its own messages.
            self.settings.set_credentials("atacado", "", f"{SECRET}-errada")
            refused = check_access(context, self.settings.connection("atacado"))
            self.assertEqual(refused.status, "error")
            self.settings.set_credentials("atacado", "", SECRET)
            outcome = run_batch(
                context,
                BatchRequest(
                    input_file=SAMPLE,
                    output_path=self.data / "resultado.xlsx",
                    connections=self.settings.ready_connections(["atacado"]),
                    data_directory=self.settings.data_directory,
                ),
            )
        self.assertEqual(outcome.status, "completed", outcome.error)
        for name in ("registro.csv", "registro.txt"):
            export_log(entries, self.data / name)
        return "\n".join([*technical.output, refused.error, repr(connection)])

    def test_password_is_in_no_file_and_in_no_message(self):
        messages = self.run_everything()
        self.assertNotIn(SECRET, messages)

        files = [path for path in self.data.rglob("*") if path.is_file()]
        names = {path.name.split("-")[0] for path in files}
        self.assertEqual(
            names,
            {
                "preferences.json",
                "registro.csv",
                "registro.txt",
                "resultado.xlsx",
                "run",
            },
        )
        for path in files:
            with self.subTest(file=path.name):
                content = path.read_bytes()
                if path.suffix == ".xlsx":
                    with zipfile.ZipFile(path) as workbook:
                        content = b"".join(map(workbook.read, workbook.namelist()))
                self.assertTrue(content)
                self.assertNotIn(SECRET.encode(), content)
