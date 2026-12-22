"""Lenient HTML tree, with the forms and the values that a profile selects."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser

from config.profile import ElementSelector, LoginProfile, SearchProfile

type Attributes = dict[str, str | None]

_VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)

# A start tag closes these open elements, whose end tag is optional in HTML.
_CLOSED_BY = {
    "li": {"li"},
    "option": {"option"},
    "p": {"p"},
    "dt": {"dt", "dd"},
    "dd": {"dt", "dd"},
    "td": {"td", "th"},
    "th": {"td", "th"},
    "tr": {"td", "th", "tr"},
}


@dataclass
class SubmitControl:
    name: str | None
    value: str
    form_action: str | None
    form_method: str | None


@dataclass
class HtmlForm:
    method: str
    action: str | None
    controls: set[str] = field(default_factory=set)
    inputs: set[str] = field(default_factory=set)
    hidden_fields: list[tuple[str, str]] = field(default_factory=list)
    static_fields: list[tuple[str, str]] = field(default_factory=list)
    submit: SubmitControl | None = None


class HtmlNode:
    def __init__(self, tag: str, attributes: Attributes | None = None) -> None:
        self.tag = tag
        self.attributes = attributes or {}
        self.children: list[HtmlNode | str] = []

    def descendants(self) -> Iterator[HtmlNode | str]:
        """Yield nodes and texts in document order, without recursion."""
        pending = list(reversed(self.children))
        while pending:
            child = pending.pop()
            yield child
            if isinstance(child, HtmlNode):
                pending.extend(reversed(child.children))

    def text(self) -> str:
        parts = (part for part in self.descendants() if isinstance(part, str))
        return " ".join("".join(parts).split())

    def select_all(self, selector: ElementSelector) -> list[HtmlNode]:
        return [
            node
            for node in self.descendants()
            if isinstance(node, HtmlNode)
            and selector.matches(node.tag, node.attributes)
        ]

    def value(self, selector: ElementSelector) -> str:
        """Return the value of the first match, or an empty string."""
        for node in self.select_all(selector):
            if selector.value_attribute is None:
                return node.text()
            return (node.attributes.get(selector.value_attribute) or "").strip()
        return ""


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = HtmlNode("")
        self._open = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        closed_here = _CLOSED_BY.get(tag, ())
        while self._open[-1].tag in closed_here:
            self._open.pop()
        node = HtmlNode(tag, {name: value for name, value in attrs})
        self._open[-1].children.append(node)
        if tag not in _VOID_TAGS:
            self._open.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self._open.pop()

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._open) - 1, 0, -1):
            if self._open[index].tag == tag:
                del self._open[index:]
                break

    def handle_data(self, data: str) -> None:
        if self._open[-1].tag not in {"script", "style"}:
            self._open[-1].children.append(data)


def parse_html(html: str | None) -> HtmlNode:
    builder = _TreeBuilder()
    builder.feed(html or "")
    builder.close()
    return builder.root


def find_login_form(document: HtmlNode, login: LoginProfile) -> HtmlForm | None:
    for form in read_forms(document):
        if {login.username_field, login.password_field}.issubset(form.inputs):
            return form
    return None


def find_search_form(document: HtmlNode, search: SearchProfile) -> HtmlForm | None:
    for form in read_forms(document):
        if search.term_field in form.controls:
            return form
    return None


def read_forms(document: HtmlNode) -> list[HtmlForm]:
    return [
        _read_form(node)
        for node in document.descendants()
        if isinstance(node, HtmlNode) and node.tag == "form"
    ]


def _read_form(node: HtmlNode) -> HtmlForm:
    form = HtmlForm(
        method=(node.attributes.get("method") or "GET").strip().upper(),
        action=node.attributes.get("action"),
    )
    for control in node.descendants():
        if (
            not isinstance(control, HtmlNode)
            or control.tag not in {"input", "select", "button"}
            or "disabled" in control.attributes
        ):
            continue
        name = control.attributes.get("name")
        if name:
            form.controls.add(name)
        if control.tag == "input":
            if name:
                form.inputs.add(name)
            _read_input(form, name, control.attributes)
        elif control.tag == "button":
            if (control.attributes.get("type") or "submit").lower() == "submit":
                _read_submit(form, name, control.attributes)
        elif name:
            _read_select(form, name, control)
    return form


def _read_input(form: HtmlForm, name: str | None, attributes: Attributes) -> None:
    input_type = (attributes.get("type") or "text").strip().lower()
    value = attributes.get("value")

    if input_type == "submit":
        _read_submit(form, name, attributes)
    elif not name or input_type in {"image", "button", "reset", "file"}:
        return
    elif input_type == "hidden":
        form.hidden_fields.append((name, value or ""))
    elif input_type in {"checkbox", "radio"}:
        if "checked" in attributes:
            form.static_fields.append((name, value or "on"))
    else:
        form.static_fields.append((name, value or ""))


def _read_submit(form: HtmlForm, name: str | None, attributes: Attributes) -> None:
    if form.submit is None:
        form.submit = SubmitControl(
            name=name,
            value=attributes.get("value") or "",
            form_action=attributes.get("formaction"),
            form_method=attributes.get("formmethod"),
        )


def _read_select(form: HtmlForm, name: str, select: HtmlNode) -> None:
    options = [
        node
        for node in select.descendants()
        if isinstance(node, HtmlNode)
        and node.tag == "option"
        and "disabled" not in node.attributes
    ]
    chosen = [option for option in options if "selected" in option.attributes]
    if not chosen and "multiple" not in select.attributes:
        chosen = options[:1]
    for option in chosen:
        value = option.attributes.get("value")
        form.static_fields.append((name, option.text() if value is None else value))
