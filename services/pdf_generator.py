from io import BytesIO
from flask import render_template
from xhtml2pdf import pisa


def gerar_pdf_orcamento(orcamento: dict, itens: list[dict]) -> bytes:
    """Renderiza o template HTML do orçamento e converte para bytes de PDF."""
    html = render_template(
        "pdf_orcamento.html",
        orcamento=orcamento,
        itens=itens,
    )
    buffer = BytesIO()
    status = pisa.CreatePDF(src=html, dest=buffer, encoding="utf-8")
    if status.err:
        raise RuntimeError("Erro ao gerar o PDF do orçamento.")
    buffer.seek(0)
    return buffer.getvalue()
