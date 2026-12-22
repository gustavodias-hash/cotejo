"""Portal profiles: every detail that depends on one portal's pages.

A profile is a JSON file in ``profiles/``. It names the form fields, paths and
elements of a portal, so the services never hard-code them.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Literal, NoReturn, overload
from urllib.parse import urlsplit

from config.address import is_safe_address
from config.paths import APPLICATION_DIRECTORY
from core.i18n import text

PROFILES_DIRECTORY = APPLICATION_DIRECTORY / "profiles"
DEMO_PREFIX = "demo-"

MAXIMUM_REQUESTS_PER_SECOND = 50
MAXIMUM_ATTEMPTS = 10


class ProfileError(Exception):
    """The selected profile is missing or does not follow the expected format."""


class DocumentKind(StrEnum):
    QUOTE = "quote"
    DATASHEET = "datasheet"


@dataclass(frozen=True)
class ElementSelector:
    """Match an HTML element by tag plus an optional class and attribute.

    The value comes from ``value_attribute`` or, without it, from the text.
    """

    tag: str
    value_attribute: str | None = None
    css_class: str | None = None
    attribute: str | None = None

    def matches(self, tag: str, attributes: Mapping[str, str | None]) -> bool:
        if tag != self.tag:
            return False
        if self.attribute is not None and self.attribute not in attributes:
            return False
        classes = (attributes.get("class") or "").split()
        return self.css_class is None or self.css_class in classes


@dataclass(frozen=True)
class LimitsProfile:
    requests_per_second: float
    max_attempts: int
    backoff_seconds: float


@dataclass(frozen=True)
class LoginProfile:
    path: str
    username_field: str
    password_field: str
    failure_url_fragments: tuple[str, ...]
    failure_text_fragments: tuple[str, ...]


@dataclass(frozen=True)
class SearchProfile:
    """The search form and the elements of one result inside the list."""

    path: str | None
    term_field: str
    fixed_fields: tuple[tuple[str, str], ...]
    repeatable: bool
    result: ElementSelector
    link: ElementSelector
    ean: ElementSelector
    sku: ElementSelector
    description: ElementSelector
    next_page: ElementSelector | None

    @property
    def fixed_field_names(self) -> set[str]:
        return {name for name, _value in self.fixed_fields}


@dataclass(frozen=True)
class DetailsProfile:
    price: ElementSelector
    lead_time: ElementSelector
    contact: ElementSelector
    warehouse: ElementSelector
    warehouse_name: ElementSelector
    warehouse_quantity: ElementSelector
    decimal_separator: str


@dataclass(frozen=True)
class DocumentsProfile:
    """A link matches when all fragments of at least one pattern are in it."""

    link_patterns: dict[DocumentKind, tuple[tuple[str, ...], ...]]

    def matches(self, kind: DocumentKind, link: str) -> bool:
        return any(
            all(fragment in link for fragment in pattern)
            for pattern in self.link_patterns[kind]
        )


@dataclass(frozen=True)
class PortalProfile:
    name: str
    label: str
    limits: LimitsProfile
    login: LoginProfile
    search: SearchProfile
    details: DetailsProfile
    documents: DocumentsProfile

    def with_limits(
        self,
        requests_per_second: float | None = None,
        max_attempts: int | None = None,
    ) -> PortalProfile:
        """Apply the limits chosen in the settings screen."""
        limits = self.limits
        if requests_per_second is not None:
            limits = replace(limits, requests_per_second=requests_per_second)
        if max_attempts is not None:
            limits = replace(limits, max_attempts=max_attempts)
        return replace(self, limits=limits)


class _Section:
    """Read typed values from a JSON object and name the key that is wrong."""

    def __init__(self, data: object, location: str) -> None:
        if not isinstance(data, dict):
            raise ProfileError(text("profile.must_be_object", key=location))
        self.data: dict[str, object] = data
        self.location = location

    def _fail(self, key: str, expected: str) -> NoReturn:
        raise ProfileError(
            text("profile.must_be", key=f"{self.location}.{key}", expected=expected)
        )

    def section(self, key: str) -> _Section:
        return _Section(self.data.get(key), f"{self.location}.{key}")

    def text(self, key: str) -> str:
        value = self.data.get(key)
        if not isinstance(value, str) or not value.strip():
            self._fail(key, text("profile.text"))
        return value

    def optional_text(self, key: str) -> str | None:
        return self.text(key) if self.data.get(key) is not None else None

    def path(self, key: str) -> str:
        """Read a path of the portal, or a complete address that is safe."""
        value = self.text(key)
        if urlsplit(value).scheme and not is_safe_address(value):
            self._fail(key, text("profile.path"))
        return value

    def optional_path(self, key: str) -> str | None:
        return self.path(key) if self.data.get(key) is not None else None

    def choice(self, key: str, options: tuple[str, ...]) -> str:
        value = self.data.get(key)
        if not isinstance(value, str) or value not in options:
            self._fail(key, text("profile.choice", values=" ".join(options)))
        return value

    def flag(self, key: str) -> bool:
        value = self.data.get(key, False)
        if not isinstance(value, bool):
            self._fail(key, text("profile.flag"))
        return value

    @overload
    def number(self, key: str, maximum: float, *, integer: Literal[True]) -> int: ...

    @overload
    def number(self, key: str, maximum: float) -> float: ...

    def number(self, key: str, maximum: float, *, integer: bool = False) -> float:
        value = self.data.get(key)
        accepted = int if integer else (int, float)
        if (
            isinstance(value, bool)
            or not isinstance(value, accepted)
            or not 0 < value <= maximum
        ):
            kind = "profile.integer" if integer else "profile.number"
            self._fail(key, text(kind, maximum=maximum))
        return value

    def fragments(self, key: str) -> tuple[str, ...]:
        return self._fragments(key, self.data.get(key))

    def patterns(self, key: str) -> tuple[tuple[str, ...], ...]:
        value = self.data.get(key)
        if not isinstance(value, list) or not value:
            self._fail(key, text("profile.text_lists"))
        return tuple(self._fragments(key, pattern) for pattern in value)

    def fields(self, key: str) -> tuple[tuple[str, str], ...]:
        value = self.data.get(key)
        if not isinstance(value, dict) or not all(
            name and isinstance(content, str) for name, content in value.items()
        ):
            self._fail(key, text("profile.text_values"))
        return tuple(value.items())

    def selector(self, key: str, *, link: bool = False) -> ElementSelector:
        section = self.section(key)
        attribute = section.text if link else section.optional_text
        value_attribute = attribute("value_attribute")
        return ElementSelector(
            tag=section.text("tag").lower(),
            value_attribute=value_attribute.lower() if value_attribute else None,
            css_class=section.optional_text("class"),
            attribute=section.optional_text("attribute"),
        )

    def optional_link(self, key: str) -> ElementSelector | None:
        return self.selector(key, link=True) if self.data.get(key) else None

    def _fragments(self, key: str, value: object) -> tuple[str, ...]:
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(item, str) and item for item in value)
        ):
            self._fail(key, text("profile.texts"))
        return tuple(item.lower() for item in value)


def parse_profile(data: object, name: str) -> PortalProfile:
    root = _Section(data, name)
    limits = root.section("limits")
    login = root.section("login")
    search = root.section("search")
    details = root.section("details")
    documents = root.section("documents")

    return PortalProfile(
        name=name,
        label=root.text("label"),
        limits=LimitsProfile(
            requests_per_second=limits.number(
                "requests_per_second", MAXIMUM_REQUESTS_PER_SECOND
            ),
            max_attempts=limits.number("max_attempts", MAXIMUM_ATTEMPTS, integer=True),
            backoff_seconds=limits.number("backoff_seconds", 60),
        ),
        login=LoginProfile(
            path=login.path("path"),
            username_field=login.text("username_field"),
            password_field=login.text("password_field"),
            failure_url_fragments=login.fragments("failure_url_fragments"),
            failure_text_fragments=login.fragments("failure_text_fragments"),
        ),
        search=SearchProfile(
            path=search.optional_path("path"),
            term_field=search.text("term_field"),
            fixed_fields=search.fields("fixed_fields"),
            repeatable=search.flag("repeatable"),
            result=search.selector("result"),
            link=search.selector("link", link=True),
            ean=search.selector("ean"),
            sku=search.selector("sku"),
            description=search.selector("description"),
            next_page=search.optional_link("next_page"),
        ),
        details=DetailsProfile(
            price=details.selector("price"),
            lead_time=details.selector("lead_time"),
            contact=details.selector("contact"),
            warehouse=details.selector("warehouse"),
            warehouse_name=details.selector("warehouse_name"),
            warehouse_quantity=details.selector("warehouse_quantity"),
            decimal_separator=details.choice("decimal_separator", (",", ".")),
        ),
        documents=DocumentsProfile(
            link_patterns={kind: documents.patterns(kind) for kind in DocumentKind}
        ),
    )


def load_profile(
    name: str | None, directory: str | Path = PROFILES_DIRECTORY
) -> PortalProfile:
    """Load ``<directory>/<name>.json``; the name can never contain a path."""
    if name is None or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ProfileError(text("profile.name"))

    path = Path(directory) / f"{name}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ProfileError(text("profile.not_found", name=name)) from exc
    except (OSError, ValueError) as exc:
        raise ProfileError(text("profile.unreadable", name=name)) from exc
    return parse_profile(data, name)


def list_profiles(
    directory: str | Path = PROFILES_DIRECTORY, *, demo: bool = False
) -> list[str]:
    """List the demo profiles or, outside the demo, only the others."""
    names = sorted(path.stem for path in Path(directory).glob("*.json"))
    return [name for name in names if name.startswith(DEMO_PREFIX) == demo]
