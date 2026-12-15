"""
Comprovante de reserva em PDF, anexado ao e-mail de confirmação.

É um comprovante de CONTRATAÇÃO, não um documento fiscal (não é nota
fiscal nem NFS-e); o próprio PDF diz isso no rodapé.

Por privacidade (LGPD, art. 6º, III), leva só o necessário: nome do
cliente, sem CPF, telefone ou e-mail.

Duas partes:
- dados_do_comprovante(reserva): reúne os dados de uma reserva do banco;
- gerar_pdf(dados): desenha o PDF e devolve os bytes.
Separadas para o comando testar_emails montar um exemplo sem banco.
"""
import io
import logging
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

# Logotipo redondo, o mesmo do aplicativo (fundo transparente fora do círculo).
LOGO = Path(settings.BASE_DIR).parent / "frontend" / "assets" / "img" / "logo-laje-v2.png"

# Situações de pagamento que contam como dinheiro recebido.
PAGAMENTOS_RECEBIDOS = ("APROVADO", "PAGO_POR_FORA")

FORMAS_LEGIVEIS = {
    "PIX": "Pix",
    "CARTAO_CREDITO": "Cartão de crédito",
    "CARTAO_DEBITO": "Cartão de débito",
    "CARTAO_PRE_PAGO": "Cartão pré-pago",
    "SALDO_MERCADO_PAGO": "Saldo Mercado Pago",
    "BOLETO": "Boleto",
    "MERCADO_PAGO": "Mercado Pago",
}

SITUACOES_LEGIVEIS = {
    "CONFIRMADA": "Confirmada",
    "FINALIZADA": "Realizada",
    "CANCELADA": "Cancelada",
    "CANCELAMENTO_SOLICITADO": "Cancelamento solicitado",
    "ALTERACAO_SOLICITADA": "Alteração solicitada",
    "AGUARDANDO_PAGAMENTO": "Aguardando pagamento",
    "EXPIRADA": "Expirada",
}

DOURADO = "#B8860B"
ESCURO = "#1F2937"
CINZA = "#6B7280"
LINHA = "#E5E7EB"


def reais(valor):
    texto = f"{Decimal(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def valor_recebido(reserva):
    """Quanto o cliente pagou pela reserva (pelo site e por fora)."""
    return sum(
        (Decimal(p.valor_pago or 0) for p in reserva.pagamento_set.all()
         if p.status_pagamento in PAGAMENTOS_RECEBIDOS),
        Decimal("0"),
    )


def _forma_legivel(forma):
    return FORMAS_LEGIVEIS.get(forma, forma or "")


def situacao_do_pagamento(reserva):
    """Texto curto sobre o pagamento, sem prometer o que não aconteceu."""
    total = Decimal(reserva.valor_total or 0)
    if total <= 0:
        return "Sem valor a pagar"

    recebido = valor_recebido(reserva)
    formas = []
    for p in reserva.pagamento_set.all():
        if p.status_pagamento in PAGAMENTOS_RECEBIDOS:
            nome = _forma_legivel(p.forma_pagamento)
            if nome and nome not in formas:
                formas.append(nome)
    como = f" ({', '.join(formas)})" if formas else ""

    if recebido >= total:
        return f"Pago{como}"
    if recebido > 0:
        return f"Pago parcialmente: {reais(recebido)} de {reais(total)}{como}"
    return "Pagamento a combinar com a Laje do Modesto"


def _contato():
    from configuracao_laje.models import ConfiguracaoReserva

    config = ConfiguracaoReserva.objects.filter(pk=1).first()
    return {
        "nome": (config.nome_laje if config else "") or "Laje do Modesto",
        "telefone": config.telefone if config else "",
        "email": config.email_contato if config else "",
        "endereco": config.endereco if config else "",
    }


def dados_do_comprovante(reserva):
    """Tudo o que o PDF mostra, a partir de uma reserva do banco."""
    from .regras import DURACAO_BASE_HORAS

    base = Decimal(reserva.valor_base or 0)
    adicionais_total = Decimal(reserva.valor_adicionais or 0)
    desconto = Decimal(reserva.valor_desconto or 0)
    taxa = Decimal(reserva.valor_taxa_servico or 0)
    total = Decimal(reserva.valor_total or 0)

    materiais = Decimal(getattr(reserva, "valor_materiais", 0) or 0)
    itens = [(f"Locação do espaço ({DURACAO_BASE_HORAS} horas)", base - materiais)]
    if materiais > 0:
        itens.append(("Materiais de limpeza e higiene", materiais))

    # As horas extras não têm campo próprio: são o que sobra do total.
    extras = total - taxa + desconto - base - adicionais_total
    horas = reserva.horas_extras or 0
    if horas and extras > 0:
        rotulo = "1 hora extra" if horas == 1 else f"{horas} horas extras"
        itens.append((rotulo, extras))

    for item in reserva.reservaadicional_set.select_related("adicional"):
        qtd = f" ({item.quantidade}x)" if item.quantidade and item.quantidade > 1 else ""
        itens.append((f"{item.adicional.nome}{qtd}", Decimal(item.valor_total or 0)))

    if desconto > 0:
        cupom = f" ({reserva.cupom.codigo})" if reserva.cupom_id else ""
        itens.append((f"Desconto do cupom{cupom}", -desconto))

    if taxa > 0:
        itens.append(("Taxa de serviço", taxa))

    return {
        "cliente": reserva.cliente.nome or "",
        "codigo": reserva.codigo_reserva,
        "data": reserva.data_reserva,
        "inicio": reserva.hora_inicio,
        "fim": reserva.hora_fim,
        "situacao": SITUACOES_LEGIVEIS.get(reserva.status.nome, reserva.status.nome),
        "pagamento": situacao_do_pagamento(reserva),
        "itens": itens,
        "total": total,
        "contato": _contato(),
        "emitido_em": timezone.localtime(),
    }


def nome_do_arquivo(codigo):
    return f"comprovante-{codigo}.pdf"


def _logo(tamanho_cm):
    """Logotipo reduzido (o original é grande demais para um e-mail)."""
    from PIL import Image as PilImage
    from reportlab.lib.units import cm
    from reportlab.platypus import Image

    if not LOGO.exists():
        return None
    try:
        with PilImage.open(LOGO) as original:
            imagem = original.convert("RGBA")
            imagem.thumbnail((360, 360))
            fundo = PilImage.new("RGB", imagem.size, "white")
            fundo.paste(imagem, mask=imagem.split()[3])
            buffer = io.BytesIO()
            fundo.save(buffer, format="JPEG", quality=88)
        buffer.seek(0)
        return Image(buffer, width=tamanho_cm * cm, height=tamanho_cm * cm)
    except Exception:
        logger.exception("Não foi possível usar o logotipo no comprovante.")
        return None


def gerar_pdf(dados):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )
    from xml.sax.saxutils import escape

    def t(valor):
        return escape(str(valor or ""))

    normal = ParagraphStyle("normal", fontName="Helvetica", fontSize=10,
                            leading=14, textColor=colors.HexColor(ESCURO))
    pequeno = ParagraphStyle("pequeno", parent=normal, fontSize=8.5,
                             leading=12, textColor=colors.HexColor(CINZA))
    rotulo = ParagraphStyle("rotulo", parent=pequeno, fontName="Helvetica-Bold")
    titulo = ParagraphStyle("titulo", parent=normal, fontName="Helvetica-Bold",
                            fontSize=17, leading=21)
    secao = ParagraphStyle("secao", parent=normal, fontName="Helvetica-Bold",
                           fontSize=11, textColor=colors.HexColor(DOURADO),
                           spaceBefore=10, spaceAfter=4)
    direita = ParagraphStyle("direita", parent=normal, alignment=TA_RIGHT)
    total_estilo = ParagraphStyle("total", parent=normal, fontName="Helvetica-Bold",
                                  fontSize=12)
    total_valor = ParagraphStyle("total_valor", parent=total_estilo, alignment=TA_RIGHT)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
        title=f"Comprovante de reserva {dados['codigo']}",
        author=dados["contato"]["nome"],
    )
    largura = A4[0] - 4 * cm - 12  # 6 pt de respiro de cada lado da página
    partes = []

    # Cabeçalho: logotipo + título
    logo = _logo(3.2)
    cabecalho = [
        Paragraph("Comprovante de reserva", titulo),
        Paragraph(t(dados["contato"]["nome"]), normal),
        Paragraph(f"Código <b>{t(dados['codigo'])}</b>", normal),
    ]
    tabela = Table([[logo or "", cabecalho]], colWidths=[3.8 * cm, largura - 3.8 * cm])
    tabela.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, colors.HexColor(DOURADO)),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    partes += [tabela, Spacer(1, 10)]

    # Dados da reserva
    partes.append(Paragraph("Reserva", secao))
    linhas = [
        ("Cliente", dados["cliente"]),
        ("Data do evento", dados["data"].strftime("%d/%m/%Y")),
        ("Horário", f"{dados['inicio'].strftime('%H:%M')} às {dados['fim'].strftime('%H:%M')}"),
        ("Situação da reserva", dados["situacao"]),
        ("Pagamento", dados["pagamento"]),
    ]
    tabela = Table(
        [[Paragraph(r, rotulo), Paragraph(t(v), normal)] for r, v in linhas],
        colWidths=[4.2 * cm, largura - 4.2 * cm],
    )
    tabela.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    partes.append(tabela)

    # Serviços e valores
    partes.append(Paragraph("Serviços e valores", secao))
    linhas = [[Paragraph(t(nome), normal), Paragraph(reais(valor), direita)]
              for nome, valor in dados["itens"]]
    linhas.append([Paragraph("Total", total_estilo),
                   Paragraph(reais(dados["total"]), total_valor)])
    tabela = Table(linhas, colWidths=[largura - 4 * cm, 4 * cm])
    tabela.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.HexColor(LINHA)),
        ("LINEABOVE", (0, -1), (-1, -1), 1.2, colors.HexColor(ESCURO)),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    partes.append(tabela)

    # Contato
    contato = dados["contato"]
    linhas = [v for v in (
        contato["nome"],
        f"Telefone / WhatsApp: {contato['telefone']}" if contato["telefone"] else "",
        f"E-mail: {contato['email']}" if contato["email"] else "",
        f"Endereço: {contato['endereco']}" if contato["endereco"] else "",
    ) if v]
    partes.append(Paragraph("Contato", secao))
    for linha in linhas:
        partes.append(Paragraph(t(linha), normal))

    emitido = dados["emitido_em"].strftime("%d/%m/%Y às %H:%M")
    partes += [
        Spacer(1, 18),
        Paragraph(
            "Este documento comprova a contratação da reserva acima. "
            "<b>Não é documento fiscal.</b> As regras de alteração e "
            "cancelamento estão em Minha conta, no site.",
            pequeno,
        ),
        Paragraph(f"Emitido em {emitido}.", pequeno),
    ]

    doc.build(partes)
    return buffer.getvalue()


def comprovante_da_reserva(reserva):
    """(nome do arquivo, bytes do PDF) de uma reserva do banco."""
    return nome_do_arquivo(reserva.codigo_reserva), gerar_pdf(dados_do_comprovante(reserva))
