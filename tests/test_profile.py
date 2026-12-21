import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config.address import is_safe_address
from config.preferences import PortalLimits, Preferences
from config.profile import (
    PROFILES_DIRECTORY,
    DocumentKind,
    ElementSelector,
    ProfileError,
    list_profiles,
    load_profile,
    parse_profile,
)
from config.settings import (
    ApplicationSettings,
    account_variable,
    default_data_directory,
    default_output_directory,
)
from demo.dataset import SUPPLIER_A, SUPPLIER_B

DEMO_FILE = PROFILES_DIRECTORY / f"{SUPPLIER_A}.json"
DEMO_DATA = json.loads(DEMO_FILE.read_text(encoding="utf-8"))


def demo_data(section, **changes):
    data = copy.deepcopy(DEMO_DATA)
    data[section].update(changes)
    return data


class ProfileTests(unittest.TestCase):
    def test_demo_profiles_describe_different_portals(self):
        first, second = load_profile(SUPPLIER_A), load_profile(SUPPLIER_B)
        self.assertEqual(first.login.username_field, "conta")
        self.assertEqual(first.search.fixed_field_names, {"categoria"})
        self.assertNotEqual(first.login, second.login)
        self.assertNotEqual(first.search, second.search)
        self.assertNotEqual(first.details, second.details)
        self.assertNotEqual(first.documents, second.documents)

    def test_missing_and_malformed_files_are_explained(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ProfileError, "não encontrado"):
                load_profile("other", directory)
            Path(directory, "broken.json").write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ProfileError, "ler o perfil"):
                load_profile("broken", directory)

    def test_profile_name_cannot_be_a_path(self):
        for name in ("../demo", "a/b", "a\\b", "", None, "demo.json"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ProfileError, "nome de um perfil"):
                    load_profile(name)

    def test_invalid_values_name_the_wrong_key(self):
        cases = (
            (demo_data("login", path=""), "login.path"),
            (demo_data("login", path="http://portal.test/entrar"), "login.path"),
            (demo_data("search", path="http://portal.test/busca"), "search.path"),
            (demo_data("login", failure_url_fragments=[]), "failure_url_fragments"),
            (demo_data("search", fixed_fields=["categoria"]), "fixed_fields"),
            (demo_data("search", repeatable="yes"), "search.repeatable"),
            (demo_data("search", link={"tag": "a"}), "search.link.value_attribute"),
            (demo_data("details", price=None), "details.price"),
            (demo_data("details", decimal_separator=";"), "decimal_separator"),
            (demo_data("documents", quote=["cotacao"]), "documents.quote"),
            (demo_data("limits", requests_per_second=0), "requests_per_second"),
            (demo_data("limits", requests_per_second=51), "requests_per_second"),
            (demo_data("limits", max_attempts=1.5), "max_attempts"),
            (demo_data("limits", backoff_seconds=True), "backoff_seconds"),
        )
        for data, key in cases:
            with self.subTest(key=key):
                with self.assertRaisesRegex(ProfileError, key):
                    parse_profile(data, "test")

    def test_search_is_not_repeatable_unless_the_profile_says_so(self):
        data = demo_data("search")
        del data["search"]["repeatable"]
        self.assertFalse(parse_profile(data, "test").search.repeatable)

    def test_selector_combines_tag_class_and_attribute(self):
        selector = ElementSelector("input", "value", "price", "data-ready")
        self.assertTrue(
            selector.matches("input", {"class": "big price", "data-ready": None})
        )
        self.assertFalse(selector.matches("a", {"class": "price", "data-ready": ""}))
        self.assertFalse(selector.matches("input", {"class": "price"}))
        self.assertFalse(selector.matches("input", {"data-ready": ""}))

    def test_document_link_needs_all_fragments_of_one_pattern(self):
        documents = parse_profile(
            demo_data("documents", quote=[["/Files/"], ["export", "pdf"]]), "test"
        ).documents
        kind = DocumentKind.QUOTE
        self.assertTrue(documents.matches(kind, "/files/1"))
        self.assertTrue(documents.matches(kind, "/export/1.pdf"))
        self.assertFalse(documents.matches(kind, "/export/1"))

    def test_demo_profiles_are_listed_only_in_the_demo_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ("demo-b", "atacado", "demo-a"):
                Path(directory, f"{name}.json").write_text("{}", encoding="utf-8")
            self.assertEqual(list_profiles(directory, demo=True), ["demo-a", "demo-b"])
            self.assertEqual(list_profiles(directory), ["atacado"])


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def write(self, text):
        (self.directory / "preferences.json").write_text(text, encoding="utf-8")

    def test_choices_are_read_back(self):
        saved = Preferences(
            ["atacado"], "Escritório", {"atacado": PortalLimits(2.5, 3)}
        )
        saved.save(self.directory / "nova")
        self.assertEqual(Preferences.load(self.directory / "nova"), saved)

    def test_missing_or_damaged_file_gives_the_defaults(self):
        self.assertEqual(Preferences.load(self.directory), Preferences())
        for text in ("{", "[]"):
            self.write(text)
            self.assertEqual(Preferences.load(self.directory), Preferences())

    def test_values_out_of_range_are_ignored(self):
        limits = {"atacado": {"requests_per_second": -1, "max_attempts": 99}, "b": 3}
        data = {"profiles": ["atacado", 7], "printer": 5, "limits": limits}
        self.write(json.dumps(data))
        loaded = Preferences.load(self.directory)
        self.assertEqual(loaded.profiles, ["atacado"])
        self.assertEqual(loaded.printer, "")
        self.assertEqual(loaded.limits, {"atacado": PortalLimits()})


class SettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        environment = {
            "COTEJO_ATACADO_URL": "https://portal.test",
            "COTEJO_ATACADO_USERNAME": "compras",
            "COTEJO_ATACADO_PASSWORD": "senha-sintetica",
            "COTEJO_DATA_DIR": str(self.directory / "dados"),
        }
        changes = patch.dict(os.environ, environment)
        changes.start()
        self.addCleanup(changes.stop)
        self.settings = ApplicationSettings()
        self.settings.profiles_directory = self.directory
        for name in ("atacado", "outro"):
            path = self.directory / f"{name}.json"
            path.write_text(json.dumps(DEMO_DATA), encoding="utf-8")

    def test_environment_gives_the_account_of_each_profile(self):
        (connection,) = self.settings.ready_connections(["atacado", "atacado"])
        self.assertEqual(connection.login_url, "https://portal.test/entrar")
        self.assertEqual(connection.account.username, "compras")
        self.assertNotIn("senha-sintetica", repr(connection))
        self.assertEqual(
            account_variable("atacado-2", "PASSWORD"), "COTEJO_ATACADO_2_PASSWORD"
        )

    def test_missing_values_are_explained(self):
        with self.assertRaisesRegex(ProfileError, "COTEJO_OUTRO_URL"):
            self.settings.ready_connections(["outro"])
        with patch.dict(os.environ, {"COTEJO_ATACADO_PASSWORD": ""}):
            with self.assertRaisesRegex(ProfileError, "senha do perfil atacado"):
                self.settings.ready_connections(["atacado"])
        with self.assertRaisesRegex(ProfileError, "Nenhum perfil"):
            self.settings.ready_connections([])

    def test_portal_address_must_be_https(self):
        for url in (
            "http://portal.test",
            "http://127.0.0.1.portal.test",
            "http://127.0.0.1@portal.test",
            "http://portal.test\\@127.0.0.1",
            "ftp://portal.test",
            "portal.test",
        ):
            with self.subTest(url=url):
                self.assertFalse(is_safe_address(url))
                with patch.dict(os.environ, {"COTEJO_ATACADO_URL": url}):
                    with self.assertRaisesRegex(
                        ProfileError, r"https://.*COTEJO_ATACADO_URL"
                    ):
                        self.settings.ready_connections(["atacado"])
        for url in ("https://portal.test", "http://127.0.0.1:8080", "http://localhost"):
            with self.subTest(url=url):
                with patch.dict(os.environ, {"COTEJO_ATACADO_URL": url}):
                    self.settings.ready_connections(["atacado"])

    def test_typed_credentials_stay_in_memory(self):
        self.settings.set_credentials("atacado", "outra", "outra-senha")
        self.settings.save_preferences()
        account = self.settings.connection("atacado").account
        self.assertEqual(account.password, "outra-senha")
        saved = list((self.directory / "dados").iterdir())
        self.assertEqual(len(saved), 1)
        self.assertNotIn("outra", saved[0].read_text(encoding="utf-8"))

    def test_saved_limits_replace_the_ones_of_the_profile(self):
        self.settings.preferences.limits["atacado"] = PortalLimits(1.5, None)
        limits = self.settings.connection("atacado").profile.limits
        self.assertEqual(limits.requests_per_second, 1.5)
        self.assertEqual(limits.max_attempts, DEMO_DATA["limits"]["max_attempts"])

    def test_every_profile_is_selected_until_a_choice_is_saved(self):
        self.assertEqual(self.settings.selected_profiles(), ["atacado", "outro"])
        self.settings.preferences.profiles = ["outro", "removido"]
        self.assertEqual(self.settings.selected_profiles(), ["outro"])

    def test_demo_flag(self):
        for value, expected in (("1", True), ("TRUE", True), ("0", False), ("", False)):
            with patch.dict(os.environ, {"COTEJO_DEMO": value}):
                self.assertEqual(ApplicationSettings().demo_requested, expected)

    def test_output_directory_falls_back_when_there_is_no_desktop_or_home(self):
        with patch("config.settings.Path.home", return_value=self.directory):
            self.assertEqual(default_output_directory(), self.directory)
            (self.directory / "Desktop").mkdir()
            self.assertEqual(default_output_directory(), self.directory / "Desktop")
        with patch("config.settings.Path.home", side_effect=RuntimeError):
            self.assertEqual(default_output_directory(), Path.cwd())
            self.assertEqual(default_data_directory().parent, Path.cwd())


if __name__ == "__main__":
    unittest.main()
