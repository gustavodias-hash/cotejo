"""Maruvira Distribuidora (demo): English field names, a GET search and cards.

The login carries a token, the search form is not on the first page and every
number is plain text in the Brazilian format. ``profiles/demo-supplier-b.json``
describes all of it, with no change in the program.
"""

import secrets
from html import escape

from config.settings import Account
from demo.dataset import CATEGORIES, NOTICE, SUPPLIER_B
from demo.site import SupplierSite, brazilian_number, category_icon, options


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
        alert = '<p class="alert" role="alert">E-mail ou senha incorretos.</p>'
        return self._document(
            "Acesso",
            f"""
<div class="gate">
  <div class="gate-text"><p class="logo">maruvira</p>
    <p>Suprimentos para a sua operação, com entrega programada.</p></div>
  <form method="post" action="{self.login_path}">
    <h1>Acesse sua conta</h1>
    {alert if rejected else ""}
    <input type="hidden" name="csrf" value="{self._login_token}">
    <label>E-mail <input name="email" autocomplete="username" required></label>
    <label>Senha <input type="password" name="pass" autocomplete="current-password"
      required></label>
    <button>Continuar</button>
    <p class="hint">Site de demonstração: <b>{self.account.username}</b> e
      <b>{self.account.password}</b>.</p>
  </form>
</div>""",
        )

    def home_page(self):
        groups = "".join(
            f'<a class="group" href="/shop?group={escape(category)}">'
            f"{category_icon(category)}<span>{escape(category)}</span></a>"
            for category in CATEGORIES
        )
        return self._shell(
            "Olá! O que você precisa repor hoje?",
            self.home_path,
            f'<div class="groups">{groups}</div>'
            '<p class="tip">Você também pode ir direto para a '
            '<a href="/shop">loja completa</a> ou para os '
            '<a href="/files">documentos</a>.</p>',
        )

    def catalog_page(self, view):
        cards = "".join(self._card(entry) for entry in view.entries)
        return self._shell(
            "Loja",
            self.catalog_path,
            self._search(view, self.catalog_path)
            + (f'<div class="cards">{cards}</div>' if cards else self._empty())
            + self._pagination(view),
        )

    def documents_page(self, view):
        rows = "".join(
            f"<li><div><strong>{self._name(entry)}</strong>"
            f"<small>{entry.product.sku}</small></div>"
            f"<div>{self._document_links(entry)}</div></li>"
            for entry in view.entries
        )
        return self._shell(
            "Documentos",
            self.documents_path,
            self._search(view, self.documents_path)
            + (f'<ul class="files">{rows}</ul>' if rows else self._empty())
            + self._pagination(view),
        )

    def product_page(self, entry):
        product = entry.product
        depots = "".join(
            f'<li class="depot"><span class="depot-name">{escape(item.name)}</span>'
            f'<b class="depot-units">{brazilian_number(item.quantity)} un</b></li>'
            for item in entry.warehouses
        )
        return self._shell(
            product.description,
            self.catalog_path,
            f"""
<article class="detail">
  <div class="art">{category_icon(product.category)}</div>
  <div>
    <p class="meta">{escape(product.category)} · Ref. {product.sku} ·
      EAN {product.ean}</p>
    <p class="amount">R$ {brazilian_number(entry.price)}</p>
    <p class="delivery">Chega em {entry.lead_time_days} dias</p>
    <h2>Onde tem</h2>
    <ul class="depots">{depots}</ul>
    <h2>Arquivos</h2>
    <p>{self._document_links(entry)}</p>
    <p class="meta">Fale com a gente: <span class="sales-contact">(00) 90000-2002</span>
    </p>
  </div>
</article>""",
        )

    def not_found_page(self):
        return self._shell(
            "Não encontramos esta página",
            "",
            '<p><a href="/shop">Ir para a loja</a></p>',
        )

    def _card(self, entry):
        product = entry.product
        stock = (
            f'<span class="pill">{brazilian_number(entry.stock)} disponíveis</span>'
            if entry.stock
            else '<span class="pill off">Esgotado</span>'
        )
        return f"""<article class="card">
  <div class="art">{category_icon(product.category)}</div>
  <h3>{self._name(entry)}</h3>
  <p class="meta">Ref. <span class="ref">{product.sku}</span> ·
    <span class="barcode">{product.ean}</span></p>
  <p class="amount">R$ {brazilian_number(entry.price)}</p>
  {stock}
  <a class="details" data-product href="{self.product_url(entry)}">Ver produto</a>
</article>"""

    @staticmethod
    def _name(entry):
        # This supplier writes in capitals, so the names differ between the sites.
        return escape(entry.product.description.upper())

    def _document_links(self, entry):
        links = []
        if entry.has_quote:
            links.append(
                f'<a class="download" href="{self.quote_url(entry)}">Cotação PDF</a>'
            )
        if entry.has_datasheet:
            links.append(
                f'<a class="download" href="{self.datasheet_url(entry)}">'
                "Ficha técnica PDF</a>"
            )
        return " ".join(links) or "Sem arquivos"

    @staticmethod
    def _search(view, action):
        return f"""
<form class="finder" action="{action}" role="search">
  <input type="search" name="q" value="{escape(view.term)}" aria-label="Buscar produto"
    placeholder="O que você procura?">
  <select name="group" aria-label="Linha de produtos">
    {options(CATEGORIES, view.category, "Todas as linhas")}</select>
  <button>Buscar</button>
  <span class="total">{view.total} resultados</span>
</form>"""

    @staticmethod
    def _empty():
        return '<p class="empty">Nada por aqui. Tente outra busca.</p>'

    @staticmethod
    def _pagination(view):
        links = ""
        if view.previous_url:
            links += f'<a rel="prev" href="{escape(view.previous_url)}">← Voltar</a>'
        links += f"<span>{view.page} / {view.page_count}</span>"
        if view.next_url:
            links += (
                f'<a rel="next" class="more" href="{escape(view.next_url)}">Mais →</a>'
            )
        return f'<div class="pager">{links}</div>'

    def _shell(self, title, active, body):
        links = "".join(
            f'<a href="{path}"{" aria-current=page" if path == active else ""}>'
            f"{text}</a>"
            for path, text in (
                (self.home_path, "Início"),
                (self.catalog_path, "Loja"),
                (self.documents_path, "Documentos"),
                (self.logout_path, "Sair"),
            )
        )
        return self._document(
            title,
            f"""
<div class="frame">
  <aside><a class="logo" href="{self.home_path}">maruvira</a>
    <nav aria-label="Seções">{links}</nav>
    <p class="fiction">Empresa fictícia.<br>{NOTICE}</p></aside>
  <main><h1>{escape(title)}</h1>{body}</main>
</div>""",
        )

    def _document(self, title, body):
        return (
            '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{escape(title)} | {self.label}</title>"
            '<link rel="icon" href="data:,">'
            f'<link rel="stylesheet" href="/style.css"></head><body>{body}</body></html>'
        )
