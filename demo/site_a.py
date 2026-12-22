"""Ferrajuba Suprimentos (demo): Portuguese field names, a POST search and tables.

Prices and quantities are repeated in machine-readable attributes, which is
what ``profiles/demo-supplier-a.json`` reads.
"""

from html import escape

from config.settings import Account
from demo.dataset import SUPPLIER_A
from demo.i18n import notice, text
from demo.site import (
    SupplierSite,
    brazilian_number,
    category_icon,
    category_name,
    category_options,
)


class FerrajubaSite(SupplierSite):
    name = SUPPLIER_A
    label = "Ferrajuba Suprimentos (demo)"
    account = Account(username="demo", password="demo-1234")
    stylesheet = "site-a.css"
    cookie = "ferrajuba_session"
    page_size = 12
    login_path = "/entrar"
    logout_path = "/sair"
    home_path = "/catalogo"
    catalog_path = "/catalogo"
    documents_path = "/documentos"
    username_field = "conta"
    password_field = "chave"
    term_field = "termo"
    category_field = "categoria"
    page_field = "pagina"

    def product_url(self, entry):
        return f"/catalogo/{entry.product.number}"

    def quote_url(self, entry):
        return f"/documentos/cotacao-{entry.product.number}.pdf"

    def datasheet_url(self, entry):
        return f"/documentos/ficha-tecnica-{entry.product.number}.pdf"

    def login_page(self, rejected=False):
        alert = f'<p class="alert" role="alert">{text("a.rejected")}</p>'
        hint = text(
            "a.hint",
            username=f"<b>{self.account.username}</b>",
            password=f"<b>{self.account.password}</b>",
        )
        return self._document(
            text("a.sign_in"),
            f"""
<main class="login">
  <form method="post" action="{self.login_path}">
    <p class="brand">{self._logo()} Ferrajuba Suprimentos</p>
    <h1>{text("a.buyer_area")}</h1>
    {alert if rejected else ""}
    <input type="hidden" name="origem" value="web">
    <label for="conta">{text("a.account")}</label>
    <input id="conta" name="conta" autocomplete="username" required>
    <label for="chave">{text("a.key")}</label>
    <input id="chave" type="password" name="chave" autocomplete="current-password"
      required>
    <button type="submit" name="acao" value="entrar">{text("a.sign_in")}</button>
    <p class="hint">{hint}</p>
  </form>
</main>""",
        )

    def catalog_page(self, view):
        rows = "".join(
            self._catalog_row(entry, view.language) for entry in view.entries
        )
        table = f"""
<table class="products">
  <thead><tr><th>{text("a.code")}</th><th>{text("a.product")}</th><th>EAN</th>
    <th>{text("a.category")}</th><th class="number">{text("a.price")}</th>
    <th>{text("a.availability")}</th></tr></thead>
  <tbody>{rows}</tbody>
</table>"""
        return self._shell(
            text("a.catalog"),
            self.catalog_path,
            self._search(view, self.catalog_path)
            + (table if rows else self._empty())
            + self._pagination(view),
        )

    def documents_page(self, view):
        rows = "".join(
            f"<tr><td>{entry.product.sku}</td>"
            f"<td>{escape(entry.product.name(view.language))}</td>"
            f"<td>{self._document_links(entry)}</td></tr>"
            for entry in view.entries
        )
        table = f"""
<table>
  <thead><tr><th>{text("a.code")}</th><th>{text("a.product")}</th>
    <th>{text("a.documents")}</th></tr></thead>
  <tbody>{rows}</tbody>
</table>"""
        return self._shell(
            text("a.documents"),
            self.documents_path,
            self._search(view, self.documents_path)
            + (table if rows else self._empty())
            + self._pagination(view),
        )

    def product_page(self, entry):
        product = entry.product
        warehouses = "".join(
            f'<tr class="warehouse"><td class="warehouse-name">{escape(item.name)}</td>'
            f'<td class="number"><data class="warehouse-stock" value="{item.quantity}">'
            f"{text('a.units', count=brazilian_number(item.quantity))}</data></td></tr>"
            for item in entry.warehouses
        )
        return self._shell(
            product.description,
            self.catalog_path,
            f"""
<p class="crumb"><a href="{self.catalog_path}">{text("a.catalog")}</a> /
  {category_name(product.category)}</p>
<div class="product">
  <section class="panel">
    <div class="tile">{category_icon(product.category)}</div>
    <dl>
      <dt>{text("a.code")}</dt><dd>{product.sku}</dd>
      <dt>EAN</dt><dd>{product.ean}</dd>
      <dt>{text("a.category")}</dt><dd>{category_name(product.category)}</dd>
      <dt>{text("a.contact")}</dt><dd><a class="seller" href="mailto:vendas@ferrajuba.example">
        vendas@ferrajuba.example</a></dd>
    </dl>
  </section>
  <section class="panel offer">
    <p class="price"><data class="unit-price" value="{entry.price}">
      R$ {brazilian_number(entry.price)}</data> <span>{text("a.per_unit")}</span></p>
    <p>{self._availability(entry)} {text("a.delivery")}
      <data class="lead-time" value="{entry.lead_time_days}">
      {text.count("a.days", entry.lead_time_days)}</data></p>
    <h2>{text("a.stock_by_warehouse")}</h2>
    <table><tbody>{warehouses}</tbody></table>
    <h2>{text("a.documents")}</h2>
    <p>{self._document_links(entry)}</p>
  </section>
</div>""",
        )

    def not_found_page(self):
        link = f'<a href="{self.catalog_path}">{text("a.not_found_link")}</a>'
        hint = text("a.not_found_hint", link=link)
        return self._shell(text("a.not_found"), "", f"<p>{hint}</p>")

    def _catalog_row(self, entry, language):
        product = entry.product
        return f"""<tr class="product-row">
  <td class="sku">{product.sku}</td>
  <td><a class="open-product" href="{self.product_url(entry)}">
    {escape(product.name(language))}</a></td>
  <td class="ean">{product.ean}</td>
  <td>{category_name(product.category)}</td>
  <td class="number">R$ {brazilian_number(entry.price)}</td>
  <td>{self._availability(entry)}</td>
</tr>"""

    @staticmethod
    def _availability(entry):
        if entry.stock:
            return f'<span class="badge in">{text("a.in_stock")}</span>'
        return f'<span class="badge out">{text("a.out_of_stock")}</span>'

    def _document_links(self, entry):
        files = []
        if entry.has_quote:
            files.append((self.quote_url(entry), text("a.quote")))
        if entry.has_datasheet:
            files.append((self.datasheet_url(entry), text("a.datasheet")))
        links = (f'<a class="file" href="{url}">{name}</a>' for url, name in files)
        return " ".join(links) or text("a.no_documents")

    def _search(self, view, action):
        return f"""
<form class="search" method="post" action="{action}" role="search">
  <label>{text("a.search")}
    <input name="termo" value="{escape(view.term)}"
      placeholder="{text("a.search_hint")}">
  </label>
  <label>{text("a.category")}
    <select name="categoria">
      {category_options(view.category, text("a.all"))}</select>
  </label>
  <button type="submit" name="acao" value="buscar">{text("a.search")}</button>
</form>
<p class="count">{text.count("a.count", view.total)}</p>"""

    @staticmethod
    def _empty():
        return f'<p class="panel">{text("a.empty")}</p>'

    @staticmethod
    def _pagination(view):
        if view.page_count == 1:
            return ""
        links = [
            f'<a class="{css}" href="{escape(url)}">{label}</a>'
            if url
            else f"<span>{label}</span>"
            for css, url, label in (
                ("previous-page", view.previous_url, text("a.previous")),
                ("next-page", view.next_url, text("a.next")),
            )
        ]
        page = text("a.page", page=view.page, count=view.page_count)
        return (
            f'<nav class="pages" aria-label="{text("a.pages")}">'
            f"{links[0]}<b>{page}</b>{links[1]}</nav>"
        )

    def _shell(self, title, active, body):
        links = "".join(
            f'<a href="{path}"{" aria-current=page" if path == active else ""}>'
            f"{label}</a>"
            for path, label in (
                (self.catalog_path, text("a.catalog")),
                (self.documents_path, text("a.documents")),
            )
        )
        return self._document(
            title,
            f"""
<header><div>
  <a class="brand" href="{self.catalog_path}">{self._logo()} Ferrajuba Suprimentos</a>
  <nav aria-label="{text("a.sections")}">{links}</nav>
  <span class="notice">{notice()}</span>
  <a href="{self.logout_path}">{text("a.sign_out")}</a>
</div></header>
<main><h1>{escape(title)}</h1>{body}</main>
<footer>{text("a.footer", notice=notice())}</footer>""",
        )

    @staticmethod
    def _logo():
        return (
            '<svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M12 3l9 18h-6l-3-6-3 6H3z"/></svg>'
        )

    def _document(self, title, body):
        return self._html(f"{title} - {self.label}", body)
