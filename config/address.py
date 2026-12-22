"""Which addresses a portal may have: https, or http only on this computer."""

import re
from urllib.parse import urlsplit

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})


def is_safe_address(url: str) -> bool:
    """Accept https anywhere and http only for the simulated portals."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return False
    # Libraries disagree about the host of an address such as "a.test\@127.0.0.1".
    if not host or re.search(r"[\s\\]", parts.netloc):
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)
