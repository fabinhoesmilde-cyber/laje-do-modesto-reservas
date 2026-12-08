"""
O que fazer com uma reserva quando o Mercado Pago avisa que algo mudou.

Regras:
- a situação do pagamento é SEMPRE consultada no Mercado Pago; o conteúdo
  do aviso nunca é usado para decidir nada;
- a reserva só é confirmada se a order for dela (external_reference igual
  ao código da reserva) e se o valor pago cobrir o valor_total do banco;
- um aviso repetido não confirma duas vezes nem conta o cupom duas vezes;
- se o cliente pagar depois do prazo e o dia já tiver sido reservado por
  outra pessoa, o dinheiro é devolvido inteiro e a reserva é cancelada;
- se a order for cancelada ou expirar no Mercado Pago, a reserva que ainda
  aguardava pagamento passa para EXPIRADA e libera o dia.
"""
import logging
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from cupons.models import Cupom
from historico.models import Registro
from historico.registro import dinheiro, registrar
from reservas.disponibilidade import existe_conflito, travar_agenda
from reservas.emails import (
    agendar_pagamento_devolvido,
    agendar_aviso_admins_nova_reserva,
    agendar_reserva_confirmada,
)
from reservas import alteracao
from reservas.models import PedidoAlteracao, Reserva, StatusReserva
from reservas.regras import STATUS_AGUARDANDO_PAGAMENTO, STATUS_EXPIRADA

from . import mercadopago
from .models import Pagamento

logger = logging.getLogger(__name__)

STATUS_CONFIRMADA = "CONFIRMADA"
STATUS_CANCELADA = "CANCELADA"

# Resultados possíveis (usados nos logs e nos testes)
CONFIRMADA = "confirmada"
REEMBOLSADA = "reembolsada"
EXPIRADA = "expirada"
JA_PROCESSADA = "ja_processada"
SEM_MUDANCA = "sem_mudanca"
DESCONHECIDA = "desconhecida"
DIVERGENTE = "divergente"

FORMAS_DE_PAGAMENTO = {
    "bank_transfer": "PIX",
    "credit_card": "CARTAO_CREDITO",
    "debit_card": "CARTAO_DEBITO",
    "prepaid_card": "CARTAO_PRE_PAGO",
    "account_money": "SALDO_MERCADO_PAGO",
    "ticket": "BOLETO",
}

# Situações do Mercado Pago em que a order não pode mais ser paga.
ORDER_ENCERRADA = ("canceled", "expired")


def _forma_de_pagamento(tipo):
    if not tipo:
        return "MERCADO_PAGO"

    return FORMAS_DE_PAGAMENTO.get(tipo, str(tipo).upper()[:50])


def _status(nome):
    return StatusReserva.objects.get(nome=nome)


def _registrar_pagamento(reserva, info, situacao, valor, reembolsado=0):
    Pagamento.objects.create(
        reserva=reserva,
        forma_pagamento=_forma_de_pagamento(info.get("forma_pagamento")),
        status_pagamento=situacao,
        valor_pago=valor,
        valor_reembolsado=reembolsado,
        data_pagamento=timezone.now(),
        codigo_transacao=info.get("order_id") or reserva.pagamento_order_id,
        mp_payment_id=info.get("payment_id") or "",
    )


def _dia_ocupado_por_outra(reserva):
    inicio = datetime.combine(reserva.data_reserva, reserva.hora_inicio)
    return existe_conflito(inicio, inicio, excluir_id=reserva.id)


def _confirmar(reserva, info):
    reserva.status = _status(STATUS_CONFIRMADA)
    reserva.expira_em = None
    reserva.save(update_fields=["status", "expira_em"])

    # O uso do cupom só conta agora, com o pagamento aprovado. O cliente já
    # pagou com o desconto, então o uso é contado mesmo que o limite tenha
    # sido atingido por outra reserva nesse meio-tempo.
    if reserva.cupom_id:
        Cupom.objects.filter(pk=reserva.cupom_id).update(
            uso_atual=F("uso_atual") + 1
        )

    _registrar_pagamento(reserva, info, "APROVADO", info["valor_pago"])
    registrar(
        Registro.PAGAMENTO_APROVADO,
        f"Pagamento de {dinheiro(info['valor_pago'])} aprovado pelo Mercado "
        "Pago. Reserva confirmada.",
        reserva=reserva, origem=Registro.MERCADO_PAGO,
    )
    agendar_reserva_confirmada(reserva)
    agendar_aviso_admins_nova_reserva(reserva)

    return CONFIRMADA


def _devolver_pagamento(reserva, info):
    # Se o reembolso falhar, a exceção desfaz tudo e o Mercado Pago manda
    # o aviso de novo mais tarde (a chave de idempotência evita devolver
    # duas vezes).
    mercadopago.reembolsar_order(reserva.pagamento_order_id)

    valor = info["valor_pago"]

    reserva.status = _status(STATUS_CANCELADA)
    reserva.expira_em = None
    reserva.cancelado_em = timezone.now()
    reserva.taxa_cancelamento = Decimal("0.00")
    reserva.valor_reembolso = valor
    texto = (
        "Pagamento recebido depois do prazo, com a data já ocupada por "
        "outra reserva. Valor devolvido integralmente pelo Mercado Pago."
    )
    reserva.observacao = (
        f"{reserva.observacao}\n{texto}" if reserva.observacao else texto
    )
    reserva.save(
        update_fields=[
            "status",
            "expira_em",
            "cancelado_em",
            "taxa_cancelamento",
            "valor_reembolso",
            "observacao",
        ]
    )

    _registrar_pagamento(reserva, info, "REEMBOLSADO", valor, valor)
    registrar(
        Registro.PAGAMENTO_DEVOLVIDO,
        f"Pagamento de {dinheiro(valor)} recebido depois do prazo, com a "
        "data já ocupada. Valor devolvido pelo Mercado Pago e reserva "
        "cancelada.",
        reserva=reserva, origem=Registro.MERCADO_PAGO,
    )
    agendar_pagamento_devolvido(reserva)

    return REEMBOLSADA


def processar_order(order_id):
    """
    Consulta a order no Mercado Pago e atualiza a reserva dela.

    Pode lançar mercadopago.MercadoPagoErro (Mercado Pago fora do ar, por
    exemplo); nesse caso nada é alterado e quem chamou deve responder com
    erro para o Mercado Pago tentar de novo.
    """
    info = mercadopago.consultar_order(order_id)

    with transaction.atomic():
        # Mesma trava usada na criação da reserva: ninguém pega o dia
        # enquanto este pagamento é conferido.
        travar_agenda()

        reserva = (
            Reserva.objects.select_for_update()
            .select_related("status")
            .filter(pagamento_order_id=order_id)
            .first()
        )

        if reserva is None:
            # Pode ser a cobrança da diferença de uma alteração.
            pedido = (
                PedidoAlteracao.objects.select_for_update()
                .select_related("reserva", "reserva__status")
                .filter(pagamento_order_id=order_id)
                .first()
            )

            if pedido is not None:
                return alteracao.processar_pagamento_do_pedido(
                    pedido, info, _registrar_pagamento
                )

            logger.warning("Aviso do Mercado Pago para order desconhecida.")
            return DESCONHECIDA

        if info["external_reference"] != reserva.codigo_reserva:
            logger.error(
                "Order %s não pertence à reserva %s.",
                order_id,
                reserva.codigo_reserva,
            )
            return DIVERGENTE

        nome_status = reserva.status.nome

        if info["pago"]:
            if nome_status not in (STATUS_AGUARDANDO_PAGAMENTO, STATUS_EXPIRADA):
                # Já confirmada (aviso repetido) ou mexida pelo administrador.
                return JA_PROCESSADA

            if info["valor_pago"] < Decimal(reserva.valor_total):
                logger.error(
                    "Valor pago menor que o da reserva %s.",
                    reserva.codigo_reserva,
                )
                return DIVERGENTE

            if _dia_ocupado_por_outra(reserva):
                return _devolver_pagamento(reserva, info)

            return _confirmar(reserva, info)

        if (
            info["status"] in ORDER_ENCERRADA
            and nome_status == STATUS_AGUARDANDO_PAGAMENTO
        ):
            reserva.status = _status(STATUS_EXPIRADA)
            reserva.save(update_fields=["status"])
            registrar(
                Registro.RESERVA_EXPIRADA,
                "Pagamento não concluído no Mercado Pago. Reserva expirada.",
                reserva=reserva, origem=Registro.MERCADO_PAGO,
            )
            return EXPIRADA

        # Pagamento em análise, recusado (o cliente pode tentar de novo
        # dentro do prazo) ou situação que não muda a reserva.
        return SEM_MUDANCA
