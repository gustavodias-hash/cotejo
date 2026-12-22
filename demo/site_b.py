"""Maruvira Distribuidora (demo): English field names, a GET search and cards.

The login carries a token, the search form is not on the first page and every
number is plain text in the Brazilian format. ``profiles/demo-supplier-b.json``
describes all of it, with no change in the program.
"""

import secrets
from html import escape

from config.settings import Account
from demo.dataset import CATEGORIES, SUPPLIER_B
from demo.i18n import notice, text
from demo.site import (
    SupplierSite,
    brazilian_number,
    category_icon,
    category_name,
    category_options,
)


class MaruviraSite(SupplierSite):
    name = SUPPLIER_B
    label = "Maruvira Distribuidora (demo)"
    account = Account(username="compras@demo.example", password="demo-5678")
    stylesheet = "site-b.css"
    cookie = "maruvira_sid"
    page_size = 9
    login_path = "/signin"
    logout_path = "/signout"
    home_path = "/home"
    catalog_path = "/shop"
    documents_path = "/files"
    username_field = "email"
    password_field = "pass"
    term_field = "q"
    category_field = "group"
    page_field = "p"

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._login_token = secrets.token_urlsafe(12)

    def accepts(self, form):
        return form.get("csrf") == self._login_token and super().accepts(form)

    def product_url(self, entry):
        return f"/shop/{entry.product.sku.lower()}"

    def quote_url(self, entry):
        return f"/files/{entry.product.sku.lower()}/quote.pdf"

    def datasheet_url(self, entry):
        return f"/files/{entry.product.sku.lower()}/datasheet.pdf"

    def login_page(self, rejected=False):
        alert = f'<p class="alert" role="alert">{text("b.rejected")}</p>'
        hint = text(
            "b.hint",
            username=f"<b>{self.account.username}</b>",
            password=f"<b>{self.account.password}</b>",
        )
        return self._document(
            text("b.sign_in"),
            f"""
<div class="gate">
  <div class="gate-text"><p class="logo">maruvira</p>
    <p>{text("b.slogan")}</p></div>
  <form method="post" action="{self.login_path}">
    <h1>{text("b.sign_in_title")}</h1>
    {alert if rejected else ""}
    <input type="hidden" name="csrf" value="{self._login_token}">
    <label>{text("b.email")} <input name="email" autocomplete="username" required></label>
    <label>{text("b.password")} <input type="password" name="pass"
      autocomplete="current-password" required></label>
    <button>{text("b.continue")}</button>
    <p class="hint">{hint}</p>
  </form>
</div>""",
        )

    def home_page(self):
        groups = "".join(
            f'<a class="group" href="/shop?group={category}">'
            f"{category_icon(category)}<span>{category_name(category)}</span></a>"
            for category in CATEGORIES
        )
        tip = text(
            "b.tip",
            shop=f'<a href="{self.catalog_path}">{text("b.tip_shop")}</a>',
            documents=f'<a href="{self.documents_path}">{text("b.tip_documents")}</a>',
        )
        return self._shell(
            text("b.welcome"),
            self.home_path,
            f'<div class="groups">{groups}</div><p class="tip">{tip}</p>',
        )

    def catalog_page(self, view):
        cards = "".join(self._card(entry, view.language) for entry in view.entries)
        return self._shell(
            text("b.shop"),
            self.catalog_path,
            self._search(view, self.catalog_path)
            + (f'<div class="cards">{cards}</div>' if cards else self._empty())
            + self._pagination(view),
        )

    def documents_page(self, view):
        rows = "".join(
            f"<li><div><strong>{self._name(entry, view.language)}</strong>"
            f"<small>{entry.product.sku}</small></div>"
            f"<div>{self._document_links(entry)}</div></li>"
            for entry in view.entries
        )
        return self._shell(
            text("b.documents"),
            self.documents_path,
            self._search(view, self.documents_path)
            + (f'<ul class="files">{rows}</ul>' if rows else self._empty())
            + self._pagination(view),
        )

    def product_page(self, entry):
        product = entry.product
        depots = "".join(
            f'<li class="depot"><span class="depot-name">{escape(item.name)}</span>'
            f'<b class="depot-units">'
            f"{text('b.units', count=brazilian_number(item.quantity))}</b></li>"
            for item in entry.warehouses
        )
        return self._shell(
            product.description,
            self.catalog_path,
            f"""
<article class="detail">
  <div class="art">{category_icon(product.category)}</div>
  <div>
    <p class="meta">{category_name(product.category)} ·
      {text("b.code", sku=product.sku)} · EAN {product.ean}</p>
    <p class="amount">R$ {brazilian_number(entry.price)}</p>
    <p class="delivery">{text.count("b.delivery", entry.lead_time_days)}</p>
    <h2>{text("b.where")}</h2>
    <ul class="depots">{depots}</ul>
    <h2>{text("b.files")}</h2>
    <p>{self._document_links(entry)}</p>
    <p class="meta">{text("b.contact")}
      <span class="sales-contact">(00) 90000-2002</span></p>
  </div>
</article>""",
        )

    def not_found_page(self):
        return self._shell(
            text("b.not_found"),
            "",
            f'<p><a href="{self.catalog_path}">{text("b.not_found_link")}</a></p>',
        )

    def _card(self, entry, language):
        product = entry.product
        available = "one" if entry.stock == 1 else "other"
        count = brazilian_number(entry.stock)
        stock = (
            f'<span class="pill">{text(f"b.available.{available}", count=count)}</span>'
            if entry.stock
            else f'<span class="pill off">{text("b.sold_out")}</span>'
        )
        code = text("b.code", sku=f'<span class="ref">{product.sku}</span>')
        return f"""<article class="card">
  <div class="art">{category_icon(product.category)}</div>
  <h3>{self._name(entry, language)}</h3>
  <p class="meta">{code} ·
    <span class="barcode">{product.ean}</span></p>
  <p class="amount">R$ {brazilian_number(entry.price)}</p>
  {stock}
  <a class="details" data-product href="{self.product_url(entry)}">
    {text("b.view")}</a>
</article>"""

    @staticmethod
    def _name(entry, language):
        # This supplier writes in capitals, so the names differ between the sites.
        return escape(entry.product.name(language).upper())

    def _document_links(self, entry):
        files = []
        if entry.has_quote:
            files.append((self.quote_url(entry), text("b.quote")))
        if entry.has_datasheet:
            files.append((self.datasheet_url(entry), text("b.datasheet")))
        links = (f'<a class="download" href="{url}">{name}</a>' for url, name in files)
        return " ".join(links) or text("b.no_files")

    @staticmethod
    def _search(view, action):
        return f"""
<form class="finder" action="{action}" role="search">
  <input type="search" name="q" value="{escape(view.term)}"
    aria-label="{text("b.search_name")}" placeholder="{text("b.search_hint")}">
  <select name="group" aria-label="{text("b.lines")}">
    {category_options(view.category, text("b.all_lines"))}</select>
  <button>{text("b.search")}</button>
  <span class="total">{text.count("b.results", view.total)}</span>
</form>"""

    @staticmethod
    def _empty():
        return f'<p class="empty">{text("b.empty")}</p>'

    @staticmethod
    def _pagination(view):
        links = ""
        if view.previous_url:
            url = escape(view.previous_url)
            links += f'<a rel="prev" href="{url}">{text("b.previous")}</a>'
        links += f"<span>{view.page} / {view.page_count}</span>"
        if view.next_url:
            url = escape(view.next_url)
            links += f'<a rel="next" class="more" href="{url}">{text("b.next")}</a>'
        return f'<div class="pager">{links}</div>'

    def _shell(self, title, active, body):
        links = "".join(
            f'<a href="{path}"{" aria-current=page" if path == active else ""}>'
            f"{label}</a>"
            for path, label in (
                (self.home_path, text("b.home")),
                (self.catalog_path, text("b.shop")),
                (self.documents_path, text("b.documents")),
                (self.logout_path, text("b.sign_out")),
            )
        )
        return self._document(
            title,
            f"""
<div class="frame">
  <aside><a class="logo" href="{self.home_path}">maruvira</a>
    <nav aria-label="{text("b.sections")}">{links}</nav>
    <p class="fiction">{text("b.fictional")}<br>{notice()}</p></aside>
  <main><h1>{escape(title)}</h1>{body}</main>
</div>""",
        )

    def _document(self, title, body):
        return self._html(f"{title} | {self.label}", body)
