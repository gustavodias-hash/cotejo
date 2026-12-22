import re
import unittest
from datetime import datetime
from decimal import Decimal

from core import i18n
from core.i18n import Language
from demo.i18n import text as demo_text

CATALOGS = {"program": i18n.text, "demo": demo_text}
PLACEHOLDER = re.compile(r"\{(\w+)\}")
ACCENT = re.compile(r"[à-öø-ÿ]", re.IGNORECASE)


class CatalogTests(unittest.TestCase):
    def test_both_languages_have_the_same_keys_in_the_same_order(self):
        for name, catalog in CATALOGS.items():
            with self.subTest(catalog=name):
                english, portuguese = catalog.texts.values()
                self.assertEqual(list(english), list(portuguese))

    def test_both_languages_use_the_same_values(self):
        for catalog in CATALOGS.values():
            english, portuguese = catalog.texts.values()
            for key, text in english.items():
                with self.subTest(key=key):
                    self.assertEqual(
                        set(PLACEHOLDER.findall(text)),
                        set(PLACEHOLDER.findall(portuguese[key])),
                    )

    def test_singular_and_plural_come_together(self):
        for catalog in CATALOGS.values():
            keys = set(catalog.texts[Language.ENGLISH])
            forms = {tuple(key.rsplit(".", 1)) for key in keys}
            counted = {base for base, form in forms if form in ("one", "other")}
            missing = {
                f"{base}.{form}" for base in counted for form in ("one", "other")
            } - keys
            self.assertEqual(missing, set())

    def test_english_texts_have_no_portuguese_letters(self):
        for catalog in CATALOGS.values():
            for key, text in catalog.texts[Language.ENGLISH].items():
                with self.subTest(key=key):
                    self.assertNotRegex(text, ACCENT)


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.use_language, i18n.current_language())

    def test_system_language(self):
        for name in ("pt_BR", "pt-PT", "pt", "PT_br.UTF-8"):
            self.assertEqual(i18n.language_of_system(name), Language.PORTUGUESE)
        for name in ("en_US", "es_AR", "C", ""):
            self.assertEqual(i18n.language_of_system(name), Language.ENGLISH)

    def test_unknown_language_is_refused(self):
        with self.assertRaises(ValueError):
            i18n.use_language("fr")

    def test_values_may_have_braces(self):
        i18n.use_language("en")
        text = i18n.text("lookup.nobody_has_term", term="{x}")
        self.assertIn("“{x}”", text)

    def test_plurals(self):
        expected = {
            "en": ("1 item", "0 items", "5,000 items"),
            "pt-BR": ("1 item", "0 itens", "5.000 itens"),
        }
        for language, texts in expected.items():
            i18n.use_language(language)
            written = tuple(i18n.text.count("count.items", n) for n in (1, 0, 5000))
            self.assertEqual(written, texts)

    def test_numbers_and_prices(self):
        i18n.use_language("en")
        self.assertEqual(i18n.format_price(Decimal("1234.5")), "R$ 1,234.50")
        self.assertEqual(i18n.format_number(0.5, 1), "0.5")
        i18n.use_language("pt-BR")
        self.assertEqual(i18n.format_price(Decimal("1234.5")), "R$ 1.234,50")
        self.assertEqual(i18n.format_number(0.5, 1), "0,5")
        self.assertEqual(i18n.format_price(None), "-")

    def test_moments(self):
        moments = {
            datetime(2026, 12, 22, 14, 5): (
                "Dec 22, 2026, 2:05 PM",
                "22/12/2026 14:05",
            ),
            datetime(2026, 1, 2, 0, 30): ("Jan 2, 2026, 12:30 AM", "02/01/2026 00:30"),
            datetime(2026, 1, 2, 12, 0): ("Jan 2, 2026, 12:00 PM", "02/01/2026 12:00"),
        }
        for moment, (english, portuguese) in moments.items():
            i18n.use_language("en")
            self.assertEqual(i18n.format_moment(moment), english)
            i18n.use_language("pt-BR")
            self.assertEqual(i18n.format_moment(moment), portuguese)

    def test_every_language_of_one_text(self):
        names = i18n.text.in_every_language("column.daily_usage")
        self.assertEqual(names, ("DAILY USAGE", "CONSUMO DIÁRIO"))


if __name__ == "__main__":
    unittest.main()
