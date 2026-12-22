"""Texts of the simulated portals and of the sample data, in the active language."""

from core.i18n import Catalog
from core.i18n import text as program_text
from demo.messages import en, pt_br

text = Catalog(en.TEXTS, pt_br.TEXTS)


def notice() -> str:
    """Return the warning of every page, document and spreadsheet of the demo."""
    return program_text("app.notice")
