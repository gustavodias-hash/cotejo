"""Settings read from the environment, with runtime overrides for the demo."""

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

from dotenv import load_dotenv

from config import vault
from config.address import is_safe_address
from config.language import choose_language
from config.paths import APPLICATION_DIRECTORY
from config.preferences import PortalLimits, Preferences
from config.profile import (
    PROFILES_DIRECTORY,
    PortalProfile,
    ProfileError,
    list_profiles,
    load_profile,
)
from core.i18n import current_language, text, use_language

load_dotenv(APPLICATION_DIRECTORY / ".env")


@dataclass(frozen=True)
class Account:
    base_url: str = ""
    username: str = ""
    password: str = field(default="", repr=False)


@dataclass(frozen=True)
class Connection:
    """A profile with the address and the credentials to use it."""

    profile: PortalProfile
    account: Account

    @property
    def login_url(self):
        base_url = self.account.base_url
        return urljoin(base_url, self.profile.login.path) if base_url else ""

    @property
    def ready(self):
        account = self.account
        return bool(account.base_url and account.username and account.password)


@dataclass(frozen=True)
class DemoSettings:
    """Values that exist only while the simulated portals are running."""

    accounts: dict[str, Account]
    samples_root: Path
    output_directory: Path

    @property
    def samples_directory(self):
        return self.samples_root / current_language()

    @property
    def print_directory(self):
        return self.output_directory / "demo-prints"


def is_enabled(value):
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def default_output_directory():
    """Return the desktop, the home folder or, as a last resort, the current one."""
    try:
        home = Path.home()
    except RuntimeError:
        return Path.cwd()
    desktop = home / "Desktop"
    return desktop if desktop.is_dir() else home


def default_data_directory():
    """Return the folder of the run history and of the saved choices."""
    try:
        home = Path.home()
    except RuntimeError:
        return Path.cwd() / "cotejo-data"
    if sys.platform.startswith("win"):
        root = os.getenv("LOCALAPPDATA")
        return Path(root) / "Cotejo" if root else home / "Cotejo"
    return home / ".local" / "share" / "cotejo"


def account_variable(profile_name, suffix):
    """Name of an environment variable, such as COTEJO_ATACADO_PASSWORD."""
    return f"COTEJO_{re.sub(r'[^A-Z0-9]', '_', profile_name.upper())}_{suffix}"


def account_from_environment(profile_name):
    return Account(
        *(
            os.getenv(account_variable(profile_name, suffix), "").strip()
            for suffix in ("URL", "USERNAME", "PASSWORD")
        )
    )


class ApplicationSettings:
    def __init__(self):
        self.demo_requested = is_enabled(os.getenv("COTEJO_DEMO"))
        self.sumatra_path = os.getenv("SUMATRA_PATH")
        self.profiles_directory = PROFILES_DIRECTORY
        self.demo = None
        self.output_directory = default_output_directory()
        self.use_data_directory(
            os.getenv("COTEJO_DATA_DIR") or default_data_directory()
        )
        self._typed_accounts = {}

    def use_data_directory(self, directory):
        self.data_directory = Path(directory)
        self.preferences = Preferences.load(self.data_directory)

    @property
    def notice(self):
        """Mark every file created from the simulated portals."""
        return text("app.notice") if self.demo is not None else ""

    @property
    def result_file_path(self):
        return str(self.output_directory / text("file.results"))

    def apply_language(self, argument=None):
        """Follow the argument of this run, the saved choice or the system."""
        use_language(choose_language(argument, self.preferences.language))

    def available_profiles(self):
        return list_profiles(self.profiles_directory, demo=self.demo is not None)

    def selected_profiles(self):
        """Return the saved choice, or every profile when nothing was saved."""
        available = self.available_profiles()
        chosen = self.preferences.profiles
        if chosen is None:
            return available
        return [name for name in available if name in chosen]

    def save_preferences(self):
        self.preferences.save(self.data_directory)

    def set_credentials(self, profile_name, username, password):
        """Keep typed credentials in memory until the program closes."""
        self._typed_accounts[profile_name] = (username, password)

    @property
    def can_remember_passwords(self):
        """The demo mode never touches the vault of the person who tries it."""
        return self.demo is None and vault.is_available()

    def remembers_password(self, profile_name):
        return self.can_remember_passwords and bool(vault.read_password(profile_name))

    def remember_password(self, profile_name, password):
        if self.can_remember_passwords:
            vault.save_password(profile_name, password)

    def forget_password(self, profile_name):
        """Drop the password from the vault and from the memory of this session."""
        if self.can_remember_passwords:
            vault.forget_password(profile_name)
        username, _password = self._typed_accounts.get(profile_name, ("", ""))
        self._typed_accounts[profile_name] = (username, "")

    def profile(self, profile_name):
        """Load a profile with the limits chosen in the settings screen."""
        limits = self.preferences.limits.get(profile_name, PortalLimits())
        return load_profile(profile_name, self.profiles_directory).with_limits(
            limits.requests_per_second, limits.max_attempts
        )

    def connection(self, profile_name):
        return Connection(self.profile(profile_name), self._account(profile_name))

    def ready_connections(self, profile_names):
        """Build the connections or explain what is missing in the first one."""
        connections = []
        for name in dict.fromkeys(profile_names):
            connection = self.connection(name)
            variable = account_variable(name, "URL")
            if not connection.account.base_url:
                raise ProfileError(
                    text("account.no_address", name=name, variable=variable)
                )
            if not is_safe_address(connection.account.base_url):
                raise ProfileError(
                    text("account.needs_https", name=name, variable=variable)
                )
            if not connection.ready:
                raise ProfileError(text("account.no_login", name=name))
            connections.append(connection)
        if not connections:
            raise ProfileError(text("account.no_supplier"))
        return connections

    def _account(self, profile_name):
        """What was typed comes first, then the vault and, at last, the .env file."""
        if self.demo is not None:
            account = self.demo.accounts.get(profile_name, Account())
        else:
            account = account_from_environment(profile_name)
        username, password = self._typed_accounts.get(profile_name, ("", ""))
        if not password and self.demo is None:
            password = vault.read_password(profile_name)
        return Account(
            account.base_url,
            username or account.username,
            password or account.password,
        )
