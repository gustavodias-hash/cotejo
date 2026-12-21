"""Ferrajuba Suprimentos (demo): Portuguese field names, a POST search and tables.

Prices and quantities are repeated in machine-readable attributes, which is
what ``profiles/demo-supplier-a.json`` reads.
"""

from html import escape

from config.settings import Account
from demo.dataset import CATEGORIES, NOTICE, SUPPLIER_A
from demo.site import SupplierSite, brazilian_number, category_icon, options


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
        alert = '<p class="alert" role="alert">Acesso negado: confira os dados.</p>'
        return self._document(
            "Entrar",
            f"""
<main class="login">
  <form method="post" action="{self.login_path}">
    <p class="brand">{self._logo()} Ferrajuba Suprimentos</p>
    <h1>Área do comprador</h1>
    {alert if rejected else ""}
    <input type="hidden" name="origem" value="web">
    <label for="conta">Conta</label>
    <input id="conta" name="conta" autocomplete="username" required>
    <label for="chave">Chave de acesso</label>
    <input id="chave" type="password" name="chave" autocomplete="current-password"
      required>
    <button type="submit" name="acao" value="entrar">Entrar</button>
    <p class="hint">Site de demonstração. Conta <b>{self.account.username}</b>,
      chave <b>{self.account.password}</b>.</p>
  </form>
</main>""",
        )

    def catalog_page(self, view):
        rows = "".join(self._catalog_row(entry) for entry in view.entries)
        table = f"""
<table class="products">
  <thead><tr><th>Código</th><th>Produto</th><th>EAN</th><th>Categoria</th>
    <th class="number">Preço</th><th>Disponibilidade</th></tr></thead>
  <tbody>{rows}</tbody>
</table>"""
        return self._shell(
            "Catálogo",
            self.catalog_path,
            self._search(view, self.catalog_path)
            + (table if rows else self._empty())
            + self._pagination(view),
        )

    def documents_page(self, view):
        rows = "".join(
            f"<tr><td>{entry.product.sku}</td>"
            f"<td>{escape(entry.product.description)}</td>"
            f"<td>{self._document_links(entry)}</td></tr>"
            for entry in view.entries
        )
        table = f"""
<table>
  <thead><tr><th>Código</th><th>Produto</th><th>Documentos</th></tr></thead>
  <tbody>{rows}</tbody>
</table>"""
        return self._shell(
            "Documentos",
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
            f"{brazilian_number(item.quantity)} un</data></td></tr>"
            for item in entry.warehouses
        )
        return self._shell(
            product.description,
            self.catalog_path,
            f"""
<p class="crumb"><a href="{self.catalog_path}">Catálogo</a> / {escape(product.category)}
</p>
<div class="product">
  <section class="panel">
    <div class="tile">{category_icon(product.category)}</div>
    <dl>
      <dt>Código</dt><dd>{product.sku}</dd>
      <dt>EAN</dt><dd>{product.ean}</dd>
      <dt>Categoria</dt><dd>{escape(product.category)}</dd>
      <dt>Contato</dt><dd><a class="seller" href="mailto:vendas@ferrajuba.example">
        vendas@ferrajuba.example</a></dd>
    </dl>
  </section>
  <section class="panel offer">
    <p class="price"><data class="unit-price" value="{entry.price}">
      R$ {brazilian_number(entry.price)}</data> <span>por unidade</span></p>
    <p>{self._availability(entry)} Entrega em
      <data class="lead-time" value="{entry.lead_time_days}">{entry.lead_time_days}
      dias</data></p>
    <h2>Estoque por depósito</h2>
    <table><tbody>{warehouses}</tbody></table>
    <h2>Documentos</h2>
    <p>{self._document_links(entry)}</p>
  </section>
</div>""",
        )

    def not_found_page(self):
        return self._shell(
            "Página não encontrada",
            "",
            '<p>Confira o endereço ou volte ao <a href="/catalogo">catálogo</a>.</p>',
        )

    def _catalog_row(self, entry):
        product = entry.product
        return f"""<tr class="product-row">
  <td class="sku">{product.sku}</td>
  <td><a class="open-product" href="{self.product_url(entry)}">
    {escape(product.description)}</a></td>
  <td class="ean">{product.ean}</td>
  <td>{escape(product.category)}</td>
  <td class="number">R$ {brazilian_number(entry.price)}</td>
  <td>{self._availability(entry)}</td>
</tr>"""

    @staticmethod
    def _availability(entry):
        if entry.stock:
            return '<span class="badge in">Em estoque</span>'
        return '<span class="badge out">Sem estoque</span>'

    def _document_links(self, entry):
        links = []
        if entry.has_quote:
            links.append(f'<a class="file" href="{self.quote_url(entry)}">Cotação</a>')
        if entry.has_datasheet:
            links.append(
                f'<a class="file" href="{self.datasheet_url(entry)}">Ficha técnica</a>'
            )
        return " ".join(links) or "Nenhum documento"

    def _search(self, view, action):
        return f"""
<form class="search" method="post" action="{action}" role="search">
  <label>Buscar
    <input name="termo" value="{escape(view.term)}" placeholder="EAN, código ou nome">
  </label>
  <label>Categoria
    <select name="categoria">{options(CATEGORIES, view.category, "Todas")}</select>
  </label>
  <button type="submit" name="acao" value="buscar">Buscar</button>
</form>
<p class="count">{view.total} produtos</p>"""

    @staticmethod
    def _empty():
        return '<p class="panel">Nenhum produto corresponde à busca.</p>'

    @staticmethod
    def _pagination(view):
        if view.page_count == 1:
            return ""
        previous = (
            f'<a class="previous-page" href="{escape(view.previous_url)}">Anterior</a>'
            if view.previous_url
            else "<span>Anterior</span>"
        )
        following = (
            f'<a class="next-page" href="{escape(view.next_url)}">Próxima</a>'
            if view.next_url
            else "<span>Próxima</span>"
        )
        return (
            f'<nav class="pages" aria-label="Páginas">{previous}'
            f"<b>Página {view.page} de {view.page_count}</b>{following}</nav>"
        )

    def _shell(self, title, active, body):
        links = "".join(
            f'<a href="{path}"{" aria-current=page" if path == active else ""}>'
            f"{text}</a>"
            for path, text in (
                (self.catalog_path, "Catálogo"),
                (self.documents_path, "Documentos"),
            )
        )
        return self._document(
            title,
            f"""
<header><div>
  <a class="brand" href="{self.catalog_path}">{self._logo()} Ferrajuba Suprimentos</a>
  <nav aria-label="Seções">{links}</nav>
  <span class="notice">{NOTICE}</span>
  <a href="{self.logout_path}">Sair</a>
</div></header>
<main><h1>{escape(title)}</h1>{body}</main>
<footer>Ferrajuba Suprimentos é uma empresa fictícia. {NOTICE}.</footer>""",
        )

    @staticmethod
    def _logo():
        return (
            '<svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M12 3l9 18h-6l-3-6-3 6H3z"/></svg>'
        )

    def _document(self, title, body):
        return (
            '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{escape(title)} - {self.label}</title>"
            '<link rel="icon" href="data:,">'
            f'<link rel="stylesheet" href="/style.css"></head><body>{body}</body></html>'
        )
