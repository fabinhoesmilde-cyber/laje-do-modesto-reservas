"""
Devolução de dinheiro ao cliente pelo Mercado Pago.

Uma reserva pode ter mais de um pagamento (o da reserva e, depois, o da
diferença de uma alteração). devolver() reparte o valor entre eles, do mais
recente para o mais antigo, sem nunca devolver mais do que foi pago em cada
um.

Se parte do valor não tiver sido paga pelo Mercado Pago (reserva criada
pelo administrador, por exemplo), essa parte volta em "manual": o
administrador precisa devolver por fora.
"""
from decimal import Decimal

from . import mercadopago
from .models import Pagamento

CENTAVOS = Decimal("0.01")

STATUS_APROVADO = "APROVADO"
STATUS_REEMBOLSADO = "REEMBOLSADO"
STATUS_REEMBOLSADO_PARCIAL = "REEMBOLSADO_PARCIAL"

# Pagamentos do Mercado Pago que ainda podem ter valor devolvido.
_PODEM_DEVOLVER = (STATUS_APROVADO, STATUS_REEMBOLSADO_PARCIAL)


def _disponivel(pagamento):
    return Decimal(pagamento.valor_pago) - Decimal(pagamento.valor_reembolsado)


def valor_pago_online(reserva):
    """Quanto ainda pode ser devolvido pelo Mercado Pago nesta reserva."""
    return sum(
        (
            _disponivel(p)
            for p in Pagamento.objects.filter(
                reserva=reserva, status_pagamento__in=_PODEM_DEVOLVER
            )
        ),
        Decimal("0.00"),
    )


def _payment_id(pagamento):
    if pagamento.mp_payment_id:
        return pagamento.mp_payment_id

    info = mercadopago.consultar_order(pagamento.codigo_transacao)
    pagamento.mp_payment_id = info.get("payment_id") or ""
    return pagamento.mp_payment_id


def devolver(reserva, valor, referencia):
    """
    Devolve `valor` ao cliente. `referencia` identifica o motivo (ex.:
    "cancelamento:12") e garante que repetir a operação não devolve duas
    vezes no Mercado Pago.

    Retorna {"automatico": Decimal, "manual": Decimal}.
    Lança mercadopago.MercadoPagoErro se o Mercado Pago recusar; quem chama
    deve estar numa transação para desfazer o que já tiver gravado.
    """
    restante = Decimal(valor).quantize(CENTAVOS)

    if restante <= 0:
        return {"automatico": Decimal("0.00"), "manual": Decimal("0.00")}

    pagamentos = (
        Pagamento.objects.select_for_update()
        .filter(reserva=reserva, status_pagamento__in=_PODEM_DEVOLVER)
        .exclude(codigo_transacao__isnull=True)
        .exclude(codigo_transacao="")
        .order_by("-data_pagamento", "-id")
    )

    devolvido = Decimal("0.00")

    for pagamento in pagamentos:
        if restante <= 0:
            break

        disponivel = _disponivel(pagamento)

        if disponivel <= 0:
            continue

        parte = min(restante, disponivel)
        total_da_order = (
            parte == Decimal(pagamento.valor_pago)
            and Decimal(pagamento.valor_reembolsado) == 0
        )

        if total_da_order:
            mercadopago.reembolsar_order(
                pagamento.codigo_transacao, referencia=referencia
            )
        else:
            mercadopago.reembolsar_order(
                pagamento.codigo_transacao,
                payment_id=_payment_id(pagamento),
                valor=parte,
                referencia=referencia,
            )

        pagamento.valor_reembolsado = (
            Decimal(pagamento.valor_reembolsado) + parte
        )
        pagamento.status_pagamento = (
            STATUS_REEMBOLSADO
            if _disponivel(pagamento) <= 0
            else STATUS_REEMBOLSADO_PARCIAL
        )
        pagamento.save(
            update_fields=[
                "valor_reembolsado",
                "status_pagamento",
                "mp_payment_id",
            ]
        )

        devolvido += parte
        restante -= parte

    return {"automatico": devolvido, "manual": restante}


def devolver_pagamento(pagamento, referencia):
    """
    Devolve tudo o que ainda resta de UM pagamento (por exemplo, a
    diferença paga num pedido de alteração que foi rejeitado).
    Retorna o valor devolvido. Lança MercadoPagoErro se o Mercado Pago
    recusar.
    """
    restante = _disponivel(pagamento)

    if restante <= 0:
        return Decimal("0.00")

    if Decimal(pagamento.valor_reembolsado) == 0:
        mercadopago.reembolsar_order(
            pagamento.codigo_transacao, referencia=referencia
        )
    else:
        mercadopago.reembolsar_order(
            pagamento.codigo_transacao,
            payment_id=_payment_id(pagamento),
            valor=restante,
            referencia=referencia,
        )

    pagamento.valor_reembolsado = Decimal(pagamento.valor_pago)
    pagamento.status_pagamento = STATUS_REEMBOLSADO
    pagamento.save(
        update_fields=["valor_reembolsado", "status_pagamento", "mp_payment_id"]
    )

    return restante
