"""
Ações do administrador sobre uma reserva, pelo painel:

- cancelar: o administrador escolhe devolver tudo o que foi pago ou
  aplicar a regra do prazo (a mesma do cliente);
- editar: muda data e horário, só quando o valor não muda (mudanças com
  diferença de valor continuam pelo pedido do cliente);
- devolução manual feita: zera o valor que estava pendente de devolver à
  mão (pago por fora) e registra no histórico.

Todas gravam o histórico e avisam o cliente por e-mail.
"""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from historico.models import Registro
from historico.registro import data_e_hora, dinheiro, registrar
from pagamentos.models import Pagamento

from . import alteracao
from .acoes import ErroDeRegra, devolver_ao_cliente, texto_da_devolucao
from .disponibilidade import travar_agenda
from .emails import (
    agendar_reserva_alterada_pelo_admin,
    agendar_reserva_cancelada_pelo_admin,
)
from .models import Reserva, StatusReserva
from .regras import calcular_cancelamento_da_reserva

ZERO = Decimal("0.00")

STATUS_CANCELAVEIS = (
    "CONFIRMADA",
    "ALTERACAO_SOLICITADA",
    "CANCELAMENTO_SOLICITADO",
)

# Pagamentos que ainda têm valor recebido (e não devolvido).
STATUS_PAGOS = ("APROVADO", "REEMBOLSADO_PARCIAL", "PAGO_POR_FORA")

DEVOLUCAO_INTEGRAL = "INTEGRAL"
DEVOLUCAO_REGRA = "REGRA"


def _texto(valor, limite=300):
    return str(valor or "").strip()[:limite]


def _reserva_travada(codigo):
    return (
        Reserva.objects.select_for_update()
        .select_related("status", "cliente")
        .filter(codigo_reserva=codigo)
        .first()
    )


def _nao_encontrada():
    return Response(
        {"erro": "Reserva não encontrada."}, status=status.HTTP_404_NOT_FOUND
    )


def _recusa(erro):
    transaction.set_rollback(True)
    return Response({"erro": erro.mensagem}, status=erro.codigo)


def valor_pago(reserva):
    """Quanto o cliente pagou e ainda não recebeu de volta."""
    return sum(
        (
            Decimal(p.valor_pago) - Decimal(p.valor_reembolsado)
            for p in Pagamento.objects.filter(
                reserva=reserva, status_pagamento__in=STATUS_PAGOS
            )
        ),
        ZERO,
    )


def calcular_cancelamento_do_admin(reserva, modo):
    if reserva.status.nome not in STATUS_CANCELAVEIS:
        raise ErroDeRegra(
            "Só reservas confirmadas ou com pedido em análise podem ser "
            "canceladas pelo painel. Reserva aguardando pagamento expira "
            "sozinha."
        )

    if reserva.data_reserva < timezone.localdate():
        raise ErroDeRegra("Não é possível cancelar uma reserva de data passada.")

    if modo not in (DEVOLUCAO_INTEGRAL, DEVOLUCAO_REGRA):
        raise ErroDeRegra("Escolha a devolução: integral ou pela regra do prazo.")

    pago = valor_pago(reserva)

    percentual = 0

    if modo == DEVOLUCAO_INTEGRAL:
        taxa = ZERO
    elif (
        reserva.status.nome == "CANCELAMENTO_SOLICITADO"
        and reserva.taxa_cancelamento is not None
    ):
        # O cliente já pediu: vale o que ele viu no dia do pedido, mesmo que
        # a multa tenha subido de faixa enquanto esperava a resposta.
        taxa = min(Decimal(reserva.taxa_cancelamento), pago)
        percentual = reserva.percentual_multa
    else:
        regra = calcular_cancelamento_da_reserva(reserva)
        taxa = min(Decimal(regra["taxa"]), pago)
        percentual = regra["percentual"]

    return {
        "pago": pago,
        "taxa": taxa,
        "devolver": max(pago - taxa, ZERO),
        "percentual": percentual,
    }


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def cancelar(request, codigo):
    reserva = _reserva_travada(codigo)
    if reserva is None:
        return _nao_encontrada()

    modo = _texto(request.data.get("devolucao"), 20).upper()
    motivo = _texto(request.data.get("motivo"))

    try:
        calculo = calcular_cancelamento_do_admin(reserva, modo)

        if request.data.get("simular"):
            return Response({
                "pago": str(calculo["pago"]),
                "taxa": str(calculo["taxa"]),
                "devolver": str(calculo["devolver"]),
                "percentual": calculo["percentual"],
                "politica": reserva.politica_cancelamento,
            })

        devolucao = devolver_ao_cliente(
            reserva, calculo["devolver"], f"cancelamento-admin:{reserva.id}"
        )
    except ErroDeRegra as erro:
        return _recusa(erro)

    alteracao.cancelar_pedidos_da_reserva(reserva)

    reserva.status = StatusReserva.objects.get(nome="CANCELADA")
    reserva.cancelado_em = timezone.now()
    reserva.taxa_cancelamento = calculo["taxa"]
    reserva.valor_reembolso = calculo["devolver"]
    reserva.percentual_multa = calculo["percentual"]
    if motivo:
        nota = f"Cancelada pelo administrador: {motivo}"
        reserva.observacao = (
            f"{reserva.observacao}\n{nota}" if reserva.observacao else nota
        )
    reserva.save()

    texto = (
        "Reserva cancelada pelo administrador "
        + ("com devolução integral. " if modo == DEVOLUCAO_INTEGRAL
           else f"pela regra do prazo (taxa de {dinheiro(calculo['taxa'])}). ")
        + texto_da_devolucao(devolucao)
    )
    if motivo:
        texto += f" Motivo: {motivo}"
    registrar(Registro.RESERVA_CANCELADA, texto, reserva=reserva,
              usuario=request.user)

    agendar_reserva_cancelada_pelo_admin(
        reserva, devolucao["automatico"], devolucao["manual"]
    )

    mensagem = "Reserva cancelada."
    if devolucao["manual"] > 0:
        mensagem += (
            f" Devolva manualmente {dinheiro(devolucao['manual'])} ao cliente "
            "(aparece em Devoluções pendentes)."
        )

    return Response({
        "mensagem": mensagem,
        "codigo_reserva": reserva.codigo_reserva,
        "status": reserva.status.nome,
        "taxa": str(calculo["taxa"]),
        "devolvido_automaticamente": str(devolucao["automatico"]),
        "devolver_manualmente": str(devolucao["manual"]),
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def editar(request, codigo):
    reserva = _reserva_travada(codigo)
    if reserva is None:
        return _nao_encontrada()

    dados = request.data if isinstance(request.data, dict) else {}
    motivo = _texto(dados.get("motivo"))

    try:
        if alteracao.pedido_ativo(reserva) is not None:
            raise ErroDeRegra(
                "O cliente tem um pedido de alteração em andamento. "
                "Decida esse pedido antes de editar a reserva."
            )

        # Só data e horário: horas extras e adicionais mudam o valor e
        # continuam pelo pedido do cliente.
        calculo = alteracao.calcular(reserva, {
            "nova_data": dados.get("nova_data"),
            "novo_horario_inicio": dados.get("novo_horario_inicio"),
        })

        if calculo["diferenca"] != 0:  # proteção: não deve acontecer
            raise ErroDeRegra("Esta mudança altera o valor da reserva.")

        travar_agenda()
        alteracao._conferir_agenda(
            reserva, calculo["inicio_dt"], calculo["fim_dt"]
        )
    except ErroDeRegra as erro:
        return _recusa(erro)

    if dados.get("simular"):
        return Response(alteracao.resumo_do_calculo(calculo))

    antes = data_e_hora(reserva.data_reserva, reserva.hora_inicio)
    reserva.data_reserva = calculo["nova_data"]
    reserva.hora_inicio = calculo["novo_inicio"]
    reserva.hora_fim = calculo["novo_fim"]
    reserva.save(update_fields=["data_reserva", "hora_inicio", "hora_fim"])

    texto = (
        f"Data: {antes} → {data_e_hora(reserva.data_reserva, reserva.hora_inicio)}."
        " O valor não mudou."
    )
    if motivo:
        texto += f" Motivo: {motivo}"
    registrar(Registro.RESERVA_EDITADA, texto, reserva=reserva,
              usuario=request.user)

    agendar_reserva_alterada_pelo_admin(reserva)

    return Response({
        "mensagem": "Reserva alterada. O cliente foi avisado por e-mail.",
        "codigo_reserva": reserva.codigo_reserva,
        "data_reserva": reserva.data_reserva,
        "hora_inicio": reserva.hora_inicio.strftime("%H:%M"),
        "hora_fim": reserva.hora_fim.strftime("%H:%M"),
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def devolucao_manual_feita(request, codigo):
    reserva = _reserva_travada(codigo)
    if reserva is None:
        return _nao_encontrada()

    pendente = Decimal(reserva.devolucao_manual_pendente or 0)
    if pendente <= 0:
        return Response(
            {"erro": "Esta reserva não tem devolução manual pendente."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    como = _texto(request.data.get("como"), 100)

    # O valor sai dos pagamentos feitos por fora, para os totais de
    # "devolvido" do painel ficarem certos.
    restante = pendente
    for pagamento in Pagamento.objects.select_for_update().filter(
        reserva=reserva, status_pagamento="PAGO_POR_FORA"
    ).order_by("-data_pagamento", "-id"):
        if restante <= 0:
            break
        disponivel = Decimal(pagamento.valor_pago) - Decimal(pagamento.valor_reembolsado)
        parte = min(disponivel, restante)
        if parte <= 0:
            continue
        pagamento.valor_reembolsado = Decimal(pagamento.valor_reembolsado) + parte
        pagamento.save(update_fields=["valor_reembolsado"])
        restante -= parte

    reserva.devolucao_manual_pendente = ZERO
    reserva.save(update_fields=["devolucao_manual_pendente"])

    texto = f"Devolução manual de {dinheiro(pendente)} feita."
    if como:
        texto += f" Como: {como}."
    registrar(Registro.DEVOLUCAO_MANUAL_FEITA, texto, reserva=reserva,
              usuario=request.user)

    return Response({
        "mensagem": f"Devolução de {dinheiro(pendente)} registrada.",
        "codigo_reserva": reserva.codigo_reserva,
    })
