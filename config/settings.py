"""Settings read from the environment, with runtime overrides for the demo."""

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

from dotenv import load_dotenv

from config.address import is_safe_address
from config.paths import APPLICATION_DIRECTORY
from config.preferences import PortalLimits, Preferences
from config.profile import (
    PROFILES_DIRECTORY,
    PortalProfile,
    ProfileError,
    list_profiles,
    load_profile,
)

load_dotenv(APPLICATION_DIRECTORY / ".env")

RESULT_FILE_NAME = "resultado-consulta.xlsx"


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
    samples_directory: Path
    output_directory: Path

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
        return "DADOS FICTÍCIOS" if self.demo is not None else ""

    @property
    def result_file_path(self):
        return str(self.output_directory / RESULT_FILE_NAME)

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

    def connection(self, profile_name):
        profile = load_profile(profile_name, self.profiles_directory)
        limits = self.preferences.limits.get(profile_name, PortalLimits())
        return Connection(
            profile=profile.with_limits(
                limits.requests_per_second, limits.max_attempts
            ),
            account=self._account(profile_name),
        )

    def ready_connections(self, profile_names):
        """Build the connections or explain what is missing in the first one."""
        connections = []
        for name in dict.fromkeys(profile_names):
            connection = self.connection(name)
            variable = account_variable(name, "URL")
            if not connection.account.base_url:
                raise ProfileError(f"Falta o endereço do perfil {name} ({variable}).")
            if not is_safe_address(connection.account.base_url):
                raise ProfileError(
                    f"O endereço do perfil {name} precisa começar com https:// "
                    f"({variable}). O http só vale para 127.0.0.1 e localhost."
                )
            if not connection.ready:
                raise ProfileError(f"Faltam o usuário e a senha do perfil {name}.")
            connections.append(connection)
        if not connections:
            raise ProfileError("Nenhum perfil de fornecedor foi escolhido.")
        return connections

    def _account(self, profile_name):
        if self.demo is not None:
            account = self.demo.accounts.get(profile_name, Account())
        else:
            account = account_from_environment(profile_name)
        username, password = self._typed_accounts.get(
            profile_name, (account.username, account.password)
        )
        return Account(account.base_url, username, password)
