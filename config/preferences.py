"""Choices made in the interface, also read by the headless mode.

They live in a JSON file next to the run history. Passwords never go to it.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from config.language import saved_language
from config.profile import MAXIMUM_ATTEMPTS, MAXIMUM_REQUESTS_PER_SECOND
from core.i18n import Language

FILE_NAME = "preferences.json"


def _number_within[T: float](
    value: object, maximum: float, accepted: type[T] | tuple[type[T], ...]
) -> T | None:
    if not isinstance(value, accepted) or isinstance(value, bool):
        return None
    return value if 0 < value <= maximum else None


@dataclass
class PortalLimits:
    """Limits that replace the ones of the profile; None keeps the profile."""

    requests_per_second: float | None = None
    max_attempts: int | None = None


@dataclass
class Preferences:
    profiles: list[str] | None = None
    printer: str = ""
    limits: dict[str, PortalLimits] = field(default_factory=dict)
    # None follows the system.
    language: Language | None = None

    @classmethod
    def load(cls, directory: str | Path) -> Preferences:
        """Read the saved choices; a missing or broken file gives the defaults."""
        try:
            path = Path(directory) / FILE_NAME
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError, ValueError:
            return cls()
        if not isinstance(data, dict):
            return cls()

        profiles = data.get("profiles")
        printer = data.get("printer")
        limits = data.get("limits")
        return cls(
            profiles=[name for name in profiles if isinstance(name, str)]
            if isinstance(profiles, list)
            else None,
            printer=printer if isinstance(printer, str) else "",
            limits={
                name: PortalLimits(
                    requests_per_second=_number_within(
                        values.get("requests_per_second"),
                        MAXIMUM_REQUESTS_PER_SECOND,
                        (int, float),
                    ),
                    max_attempts=_number_within(
                        values.get("max_attempts"), MAXIMUM_ATTEMPTS, int
                    ),
                )
                for name, values in limits.items()
                if isinstance(values, dict)
            }
            if isinstance(limits, dict)
            else {},
            language=saved_language(data.get("language")),
        )

    def save(self, directory: str | Path) -> None:
        data = {
            "profiles": self.profiles,
            "printer": self.printer,
            "limits": {name: vars(limits) for name, limits in self.limits.items()},
            "language": self.language,
        }
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        text = json.dumps(data, ensure_ascii=False, indent=2)
        (directory / FILE_NAME).write_text(text + "\n", encoding="utf-8")
