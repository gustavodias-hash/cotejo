"""Minimal PDF writer for the demo documents, using only the standard library."""

from demo.dataset import NOTICE

PAGE_WIDTH = 595
PAGE_HEIGHT = 842


def _text(content, x, y, size, *, font="F1", gray=0.1):
    # Each byte is written as an octal escape, so accents need no special case.
    encoded = "".join(f"\\{byte:03o}" for byte in content.encode("cp1252", "replace"))
    return f"BT {gray} g /{font} {size} Tf {x} {y} Td ({encoded}) Tj ET"


def _watermark():
    encoded = NOTICE.encode("cp1252").hex()
    return (
        f"q 0.86 g BT /F2 54 Tf 0.707 0.707 -0.707 0.707 130 190 Tm <{encoded}> Tj ET Q"
    )


def _page(company, title, lines, page_number, page_count):
    commands = [
        _watermark(),
        _text(company, 56, 780, 11, gray=0.4),
        _text(title, 56, 748, 20, font="F2"),
        f"0.7 G 56 736 m {PAGE_WIDTH - 56} 736 l S",
    ]
    for index, line in enumerate(lines):
        commands.append(_text(line, 56, 704 - index * 24, 12))
    commands.append(
        _text(f"{NOTICE} - página {page_number} de {page_count}", 56, 48, 10, gray=0.4)
    )
    return "\n".join(commands).encode("ascii")


def _serialize(objects):
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, content in enumerate(objects, 1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode("ascii") + content + b"\nendobj\n"

    xref_offset = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode("ascii")
    output += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("ascii")
    return bytes(output)


def build_quote(company, entry):
    """Return a two-page quote, so taking the first page is a visible step."""
    product = entry.product
    price = f"{entry.price:,.2f}".translate(str.maketrans(",.", ".,"))
    offer = [
        f"Produto: {product.description}",
        f"Código: {product.sku}",
        f"EAN: {product.ean}",
        f"Preço unitário: R$ {price}",
        f"Prazo de entrega: {entry.lead_time_days} dias",
        "",
        "Estoque por depósito",
        *(f"{item.name}: {item.quantity} unidades" for item in entry.warehouses),
    ]
    conditions = [
        "Pagamento: 28 dias após a entrega.",
        "Frete: incluso para pedidos de demonstração.",
        "Validade: enquanto a demo estiver aberta.",
        "Este documento não tem valor comercial.",
    ]
    return _document(company, (("Cotação", offer), ("Condições gerais", conditions)))


def build_datasheet(company, entry):
    product = entry.product
    description = [
        f"Produto: {product.description}",
        f"Categoria: {product.category}",
        f"Código: {product.sku}",
        f"EAN: {product.ean}",
        "Unidade de venda: 1 peça ou embalagem, conforme a descrição.",
    ]
    storage = [
        "Guarde em local seco, coberto e longe do sol.",
        "Confira a embalagem antes de usar.",
        "Produto fictício, criado para a demonstração.",
    ]
    return _document(
        company, (("Ficha técnica", description), ("Armazenamento", storage))
    )


def _document(company, pages):
    contents = [
        _page(company, title, lines, number, len(pages))
        for number, (title, lines) in enumerate(pages, 1)
    ]

    page_ids = [5 + index * 2 for index in range(len(contents))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    font = "<< /Type /Font /Subtype /Type1 /BaseFont /{} /Encoding /WinAnsiEncoding >>"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(contents)} >>".encode("ascii"),
        font.format("Helvetica").encode("ascii"),
        font.format("Helvetica-Bold").encode("ascii"),
    ]
    for page_id, content in zip(page_ids, contents):
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {page_id + 1} 0 R >>"
            ).encode("ascii")
        )
        objects.append(
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content
            + b"\nendstream"
        )
    return _serialize(objects)
