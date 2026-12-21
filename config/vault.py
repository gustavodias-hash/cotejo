"""Passwords in the vault of the system: on Windows, the Credential Manager."""

import logging
import sys

import keyring
import keyring.errors

SERVICE = "Cotejo"
VAULT_NAME = (
    "Gerenciador de Credenciais do Windows"
    if sys.platform == "win32"
    else "cofre de senhas do sistema"
)

logger = logging.getLogger(__name__)


class VaultError(Exception):
    """The vault refused the change; the message never has the password."""


def is_available():
    """Say if there is a real vault; one that writes plain text does not count."""
    try:
        return keyring.get_keyring().priority >= 1
    except Exception:
        logger.debug("No vault", exc_info=True)
        return False


def read_password(profile_name):
    """Return the saved password, or an empty text."""
    if not is_available():
        return ""
    try:
        return keyring.get_password(SERVICE, profile_name) or ""
    except Exception:
        # Each backend has its own exceptions, also from the operating system.
        logger.debug("Vault not read", exc_info=True)
        return ""


def save_password(profile_name, password):
    try:
        backend = keyring.get_keyring()
        if hasattr(type(backend), "persist"):
            # Windows would copy it to the other computers of a domain account.
            backend.persist = "local machine"
        backend.set_password(SERVICE, profile_name, password)
    except Exception as exc:
        # The original error could carry the password in its arguments.
        raise VaultError(f"Password not saved ({type(exc).__name__}).") from None


def forget_password(profile_name):
    try:
        keyring.delete_password(SERVICE, profile_name)
    except keyring.errors.PasswordDeleteError:
        pass  # it was not there
    except Exception as exc:
        raise VaultError(f"Password not removed ({type(exc).__name__}).") from None
