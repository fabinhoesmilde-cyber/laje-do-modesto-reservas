"""
Consultas do painel do administrador:

- histórico geral (reservas e cadastros), com filtros;
- indicadores do mês (receita, reservas, pendências, fins de semana);
- devoluções manuais pendentes;
- ficha do cliente (reservas e pagamentos);
- exportar reservas e pagamentos em CSV (abre no Excel).
"""
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO

from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from clientes.models import Cliente
from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from historico.models import Registro
from pagamentos.models import Pagamento

from .models import Reserva
from .painel import STATUS_ATIVOS, _periodo, _periodo_invalido

ZERO = Decimal("0.00")
LIMITE_HISTORICO = 300

# Pagamentos que contam como dinheiro recebido.
STATUS_RECEBIDOS = (
    "APROVADO", "REEMBOLSADO_PARCIAL", "REEMBOLSADO", "PAGO_POR_FORA",
)


def _dinheiro(valor):
    return str(Decimal(valor or 0).quantize(Decimal("0.01")))


def _intervalo_do_dia(inicio, fim):
    fuso = timezone.get_current_timezone()
    desde = timezone.make_aware(datetime.combine(inicio, datetime.min.time()), fuso)
    ate = timezone.make_aware(
        datetime.combine(fim + timedelta(days=1), datetime.min.time()), fuso
    )
    return desde, ate


def _liquido(pagamentos):
    return sum(
        (Decimal(p.valor_pago) - Decimal(p.valor_reembolsado) for p in pagamentos),
        ZERO,
    )


# --------------------------------------------------------------------------
# Histórico geral
# --------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def historico(request):
    periodo = _periodo(request)
    if periodo is None:
        return _periodo_invalido()

    desde, ate = _intervalo_do_dia(*periodo)
    consulta = Registro.objects.filter(criado_em__gte=desde, criado_em__lt=ate)

    origem = request.query_params.get("origem")
    if origem:
        consulta = consulta.filter(origem=origem)

    tipo = request.query_params.get("tipo")
    if tipo == "reservas":
        consulta = consulta.exclude(codigo_reserva="")
    elif tipo == "cadastros":
        consulta = consulta.filter(codigo_reserva="")

    busca = (request.query_params.get("busca") or "").strip()
    if busca:
        consulta = consulta.filter(
            Q(codigo_reserva__icontains=busca)
            | Q(objeto__icontains=busca)
            | Q(descricao__icontains=busca)
            | Q(usuario_nome__icontains=busca)
        )

    total = consulta.count()
    itens = consulta.order_by("-criado_em", "-id")[:LIMITE_HISTORICO]

    return Response({
        "total": total,
        "limite": LIMITE_HISTORICO,
        "itens": [
            {
                "quando": r.criado_em,
                "acao": r.acao,
                "titulo": r.get_acao_display(),
                "origem": r.origem,
                "quem": r.usuario_nome or r.get_origem_display(),
                "codigo_reserva": r.codigo_reserva,
                "objeto": r.objeto,
                "descricao": r.descricao,
            }
            for r in itens
        ],
    })


# --------------------------------------------------------------------------
# Indicadores do mês
# --------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def indicadores(request):
    hoje = timezone.localdate()
    inicio = hoje.replace(day=1)
    fim = (inicio + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    desde, ate = _intervalo_do_dia(inicio, fim)

    pagamentos = Pagamento.objects.filter(
        data_pagamento__gte=desde, data_pagamento__lt=ate,
        status_pagamento__in=STATUS_RECEBIDOS,
    ).only("valor_pago", "valor_reembolsado")

    datas_ocupadas = set(
        Reserva.objects.filter(
            status__nome__in=STATUS_ATIVOS,
            data_reserva__gte=inicio, data_reserva__lte=fim,
        ).values_list("data_reserva", flat=True)
    )

    fins_de_semana = [
        inicio + timedelta(days=n)
        for n in range((fim - inicio).days + 1)
        if (inicio + timedelta(days=n)).weekday() >= 5
    ]

    devolucoes = Reserva.objects.filter(devolucao_manual_pendente__gt=0)

    return Response({
        "mes": inicio.strftime("%m/%Y"),
        "receita": _dinheiro(_liquido(pagamentos)),
        "reservas": Reserva.objects.filter(
            status__nome__in=STATUS_ATIVOS,
            data_reserva__gte=inicio, data_reserva__lte=fim,
        ).count(),
        "proximas": Reserva.objects.filter(
            status__nome__in=STATUS_ATIVOS, data_reserva__gte=hoje,
        ).count(),
        "pendencias": {
            "alteracoes": Reserva.objects.filter(
                status__nome="ALTERACAO_SOLICITADA").count(),
            "cancelamentos": Reserva.objects.filter(
                status__nome="CANCELAMENTO_SOLICITADO").count(),
            "aguardando_pagamento": Reserva.objects.filter(
                status__nome="AGUARDANDO_PAGAMENTO").count(),
            "devolucoes_manuais": devolucoes.count(),
            "devolucoes_manuais_valor": _dinheiro(
                devolucoes.aggregate(t=Sum("devolucao_manual_pendente"))["t"]
            ),
        },
        "fins_de_semana": {
            "total": len(fins_de_semana),
            "ocupados": sum(1 for d in fins_de_semana if d in datas_ocupadas),
        },
    })


# --------------------------------------------------------------------------
# Devoluções manuais pendentes
# --------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def devolucoes_pendentes(request):
    reservas = (
        Reserva.objects.filter(devolucao_manual_pendente__gt=0)
        .select_related("cliente", "status")
        .order_by("cancelado_em", "data_reserva")
    )

    return Response([
        {
            "codigo_reserva": r.codigo_reserva,
            "cliente": r.cliente.nome,
            "telefone": r.cliente.telefone,
            "email": r.cliente.email,
            "data_reserva": r.data_reserva,
            "status": r.status.nome,
            "valor": _dinheiro(r.devolucao_manual_pendente),
            "cancelado_em": r.cancelado_em,
        }
        for r in reservas
    ])


# --------------------------------------------------------------------------
# Ficha do cliente
# --------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def ficha_cliente(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    reservas = list(
        Reserva.objects.filter(cliente=cliente)
        .select_related("status")
        .prefetch_related("pagamento_set")
        .order_by("-data_reserva")
    )

    pagamentos = [p for r in reservas for p in r.pagamento_set.all()]
    ativas = [r for r in reservas if r.status.nome in STATUS_ATIVOS]
    hoje = timezone.localdate()

    return Response({
        "id": cliente.id,
        "nome": cliente.nome,
        "cpf": cliente.cpf,
        "telefone": cliente.telefone,
        "email": cliente.email,
        "tem_conta": cliente.user_id is not None,
        "resumo": {
            "reservas": len(reservas),
            "confirmadas": len(ativas),
            "proximas": sum(1 for r in ativas if r.data_reserva >= hoje),
            "canceladas": sum(1 for r in reservas if r.status.nome == "CANCELADA"),
            "total_pago": _dinheiro(_liquido(
                p for p in pagamentos if p.status_pagamento in STATUS_RECEBIDOS
            )),
        },
        "reservas": [
            {
                "codigo_reserva": r.codigo_reserva,
                "data_reserva": r.data_reserva,
                "hora_inicio": r.hora_inicio.strftime("%H:%M"),
                "hora_fim": r.hora_fim.strftime("%H:%M"),
                "status": r.status.nome,
                "valor_total": _dinheiro(r.valor_total),
            }
            for r in reservas
        ],
        "pagamentos": [
            {
                "codigo_reserva": next(
                    r.codigo_reserva for r in reservas if r.id == p.reserva_id
                ),
                "data": p.data_pagamento,
                "forma": p.forma_pagamento,
                "status": p.status_pagamento,
                "valor_pago": _dinheiro(p.valor_pago),
                "valor_reembolsado": _dinheiro(p.valor_reembolsado),
            }
            for p in sorted(
                pagamentos, key=lambda p: p.data_pagamento, reverse=True
            )
        ],
    })


# --------------------------------------------------------------------------
# Exportar CSV
# --------------------------------------------------------------------------

def _br(valor):
    """Decimal em formato do Excel brasileiro: 1234,50"""
    return _dinheiro(valor).replace(".", ",")


def _celula(valor):
    """
    Texto que começa com = + - @ (ou tabulação e quebra de linha) vira
    fórmula no Excel: um cliente com o nome "=HYPERLINK(...)" faria a
    planilha do administrador abrir links ou enviar dados. O apóstrofo na
    frente faz a planilha mostrar o texto como texto.
    """
    if valor is None:
        return ""

    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valor

    return valor


def _csv(nome, cabecalho, linhas):
    saida = StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow([_celula(c) for c in cabecalho])
    escritor.writerows([_celula(c) for c in linha] for linha in linhas)

    # O BOM faz o Excel abrir com os acentos certos.
    resposta = HttpResponse(
        "﻿" + saida.getvalue(), content_type="text/csv; charset=utf-8"
    )
    resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resposta


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def exportar(request, tipo):
    periodo = _periodo(request)
    if periodo is None:
        return _periodo_invalido()
    inicio, fim = periodo
    sufixo = f"{inicio:%Y-%m-%d}_a_{fim:%Y-%m-%d}.csv"

    if tipo == "reservas":
        reservas = (
            Reserva.objects.filter(data_reserva__gte=inicio, data_reserva__lte=fim)
            .select_related("cliente", "status", "cupom")
            .order_by("data_reserva", "hora_inicio")
        )
        return _csv(
            f"reservas_{sufixo}",
            ["Código", "Data", "Início", "Fim", "Status", "Cliente", "CPF",
             "Telefone", "E-mail", "Convidados", "Horas extras", "Base",
             "Adicionais", "Desconto", "Cupom", "Taxa de serviço", "Total", "Taxa cancelamento",
             "Devolvido", "Materiais (incluídos na base)", "Regra de cancelamento",
             "Multa (%)"],
            (
                [
                    r.codigo_reserva, r.data_reserva.strftime("%d/%m/%Y"),
                    r.hora_inicio.strftime("%H:%M"), r.hora_fim.strftime("%H:%M"),
                    r.status.nome, r.cliente.nome, r.cliente.cpf,
                    r.cliente.telefone, r.cliente.email,
                    r.quantidade_convidados or "", r.horas_extras or 0,
                    _br(r.valor_base), _br(r.valor_adicionais),
                    _br(r.valor_desconto), r.cupom.codigo if r.cupom else "",
                    _br(r.valor_taxa_servico), _br(r.valor_total),
                    _br(r.taxa_cancelamento) if r.taxa_cancelamento is not None else "",
                    _br(r.valor_reembolso) if r.valor_reembolso is not None else "",
                    _br(r.valor_materiais), r.politica_cancelamento,
                    r.percentual_multa if r.percentual_multa is not None else "",
                ]
                for r in reservas
            ),
        )

    if tipo == "pagamentos":
        desde, ate = _intervalo_do_dia(inicio, fim)
        pagamentos = (
            Pagamento.objects.filter(data_pagamento__gte=desde, data_pagamento__lt=ate)
            .select_related("reserva", "reserva__cliente")
            .order_by("data_pagamento", "id")
        )
        fuso = timezone.get_current_timezone()
        return _csv(
            f"pagamentos_{sufixo}",
            ["Data", "Reserva", "Cliente", "Forma", "Situação", "Pago",
             "Devolvido", "Líquido", "Código Mercado Pago"],
            (
                [
                    timezone.localtime(p.data_pagamento, fuso).strftime("%d/%m/%Y %H:%M"),
                    p.reserva.codigo_reserva, p.reserva.cliente.nome,
                    p.forma_pagamento, p.status_pagamento,
                    _br(p.valor_pago), _br(p.valor_reembolsado),
                    _br(Decimal(p.valor_pago) - Decimal(p.valor_reembolsado)),
                    p.codigo_transacao or "",
                ]
                for p in pagamentos
            ),
        )

    return Response(
        {"erro": "Escolha reservas ou pagamentos."},
        status=status.HTTP_404_NOT_FOUND,
    )
