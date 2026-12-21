"""Text comparison shared by the spreadsheets, the portals and the demo."""

import unicodedata


def comparable(text: object) -> str:
    """Ignore case, accents and repeated spaces."""
    decomposed = unicodedata.normalize("NFKD", str(text or "").casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.split())
