"""Texts live only in the catalogs, and the catalogs have only what is used."""

import ast
import re
import unittest
from functools import cache
from pathlib import Path

from core import i18n
from core.activity_log import LogLevel
from core.changes import Highlight
from core.i18n import Language
from core.models import MatchedBy
from core.results import Situation
from demo.dataset import CATEGORIES, PRODUCTS, SUPPLIER_A, SUPPLIER_B, catalog
from demo.i18n import text as demo_text
from demo.site_a import FerrajubaSite
from demo.spreadsheets import REPLENISHMENT_COLUMNS, SAMPLES
from services.item_reader import _OTHER_NAMES

PROJECT = Path(__file__).resolve().parents[1]
PACKAGES = "cotejo config core operations services portals ui demo".split()
ACCENT = re.compile(r"[à-öø-ÿ]", re.IGNORECASE)
WORD = re.compile(r"[a-zà-öø-ÿ]{4,}", re.IGNORECASE)
KEY = re.compile(r"[a-z]+\.[a-z0-9_.]+")

# Files with Portuguese words that are not texts of the interface.
ALLOWED = {
    # Values of the saved runs since version 1.0.0; the label is another text.
    "core/changes.py": {"Preço", "Estoque"},
    # The name of a language is always written in that language.
    "ui/widgets/navigation_bar.py": {"Português (Brasil)"},
    # Names of columns that a spreadsheet may have, in any language.
    "services/item_reader.py": {
        name for names in _OTHER_NAMES[Language.PORTUGUESE].values() for name in names
    },
}
# Addresses, fields and contact of the simulated site A, read by its profile.
SITE_A = "demo/site_a.py"
SITE_A_WORDS = set(
    "acao buscar cadastro catalogo categoria chave conta cotacao documentos entrar "
    "ficha origem pagina sair tecnica termo vendas".split()
)
# English words that the Portuguese texts also use, and the name of the author.
SHARED_WORDS = {"local", "manual", "dias"}
# Keys written with a value inside, and the values that exist.
COMPOSED = {
    "log.{}": LogLevel,
    "change.{}": Highlight,
    "matched_by.{}": MatchedBy,
    "situation.{}": Situation,
    "documents.{}": ("quote", "datasheet"),
    "documents.{}_missing": ("quote", "datasheet"),
    "workbook.{}": ("no_changes", "no_previous"),
    "column.{}": REPLENISHMENT_COLUMNS,
    "category.{}": CATEGORIES,
    "sample.{}": SAMPLES,
    "product.{}": [f"{number:02d}" for number in range(1, len(PRODUCTS) + 1)],
    "warehouse.{}": {
        key
        for supplier in (SUPPLIER_A, SUPPLIER_B)
        for entry in catalog(supplier)
        for key, _quantity in entry.quantities
    },
    "b.available.{}": ("one", "other"),
}


@cache
def sources():
    """Return the tree of each file, except the catalogs."""
    return {
        path.relative_to(PROJECT).as_posix(): ast.parse(path.read_text("utf-8"))
        for package in PACKAGES
        for path in sorted((PROJECT / package).rglob("*.py"))
        if path.parent.name != "messages"
    }


def strings(tree):
    """List the texts of a file, without the documentation."""
    documentation = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node not in documentation
    ]


def words(value):
    return {word.casefold() for word in WORD.findall(value)}


def portuguese_words():
    """List the words of the Portuguese texts that no English text has."""
    found: dict[Language, set[str]] = {language: set() for language in Language}
    for texts in (i18n.text, demo_text):
        for language, values in texts.texts.items():
            for value in values.values():
                # Words inside a file name or a placeholder are not of a language.
                found[language] |= words(re.sub(r"\{\w+\}|\S+\.\w+", " ", value))
    return found[Language.PORTUGUESE] - found[Language.ENGLISH] - SHARED_WORDS


def composed_keys(tree):
    """List the keys written as f"log.{level}", with {} in place of the values."""
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr) and isinstance(node.values[0], ast.Constant):
            template = "".join(
                str(part.value) if isinstance(part, ast.Constant) else "{}"
                for part in node.values
            )
            if re.fullmatch(r"[a-z_]+\.[a-z_.]*\{\}[a-z_]*", template):
                yield template


class CatalogUseTests(unittest.TestCase):
    def test_no_portuguese_text_outside_the_catalogs(self):
        portuguese = portuguese_words()
        self.assertLess({"planilha", "fornecedor", "lote"}, portuguese)
        for path, tree in sources().items():
            allowed = ALLOWED.get(path, set())
            for node in strings(tree):
                if node.value in allowed:
                    continue
                found = words(node.value) & portuguese
                if path == SITE_A:
                    found -= SITE_A_WORDS
                with self.subTest(file=path, line=node.lineno, text=node.value):
                    self.assertEqual(found, set())
                    self.assertNotRegex(node.value, ACCENT)

    def test_exceptions_are_still_needed(self):
        for path, allowed in ALLOWED.items():
            written = {node.value for node in strings(sources()[path])}
            self.assertLessEqual(allowed, written, path)
        paths = FerrajubaSite.catalog_path, FerrajubaSite.login_path
        self.assertLessEqual({path.strip("/") for path in paths}, SITE_A_WORDS)

    def test_every_key_exists_and_is_used(self):
        for name, texts, inside in (
            ("program", i18n.text, lambda path: True),
            ("demo", demo_text, lambda path: path.startswith("demo/")),
        ):
            keys = set(texts.texts[Language.ENGLISH])
            # A counted text is used by the name that its two forms share.
            bases = {re.sub(r"\.(one|other)$", "", key) for key in keys}
            groups = {key.split(".")[0] for key in keys}
            used = set()
            for path, tree in sources().items():
                if not inside(path):
                    continue
                for node in strings(tree):
                    if node.value in keys | bases:
                        used.add(re.sub(r"\.(one|other)$", "", node.value))
                for template in composed_keys(tree):
                    if template.split(".")[0] not in groups:
                        continue
                    self.assertIn(template, COMPOSED, path)
                    for value in COMPOSED[template]:
                        key = template.format(value)
                        self.assertIn(key, keys, path)
                        used.add(re.sub(r"\.(one|other)$", "", key))
            with self.subTest(catalog=name):
                self.assertEqual(bases - used, set(), "Keys that nothing uses")

    def test_every_requested_key_exists(self):
        """Look at the calls: text("key"), text.count("key"), phrase("key")."""
        known = set()
        for texts in (i18n.text, demo_text):
            keys = texts.texts[Language.ENGLISH]
            known |= {re.sub(r"\.(one|other)$", "", key) for key in keys} | set(keys)
        for path, tree in sources().items():
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                called = ast.unparse(node.func)
                first = node.args[0]
                if called in {"text", "phrase", "text.count", "program_text"}:
                    for part in ast.walk(first):
                        if isinstance(part, ast.Constant) and KEY.fullmatch(
                            str(part.value)
                        ):
                            with self.subTest(file=path, line=node.lineno):
                                if not isinstance(first, ast.JoinedStr):
                                    self.assertIn(part.value, known)


if __name__ == "__main__":
    unittest.main()
