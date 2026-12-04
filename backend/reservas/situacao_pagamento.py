"""
Situação do pagamento de uma reserva, para a página de retorno do
Mercado Pago (pagamento-retorno.html).

O cliente chega lá com a chave de acompanhamento que recebeu ao criar a
reserva. Se a reserva ainda aguarda pagamento, o sistema pergunta ao
Mercado Pago antes de responder: assim a reserva é confirmada mesmo que
o aviso automático (webhook) atrase ou não chegue (como em
desenvolvimento, no 127.0.0.1).
"""
import logging

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from pagamentos import confirmacao, mercadopago

from .pagamento_reserva import dados_de_pagamento, reserva_da_chave
from .regras import STATUS_AGUARDANDO_PAGAMENTO, STATUS_EXPIRADA

logger = logging.getLogger(__name__)


class SituacaoPagamentoThrottle(AnonRateThrottle):
    """A página consulta de tempos em tempos; isto evita abuso."""
    scope = "situacao_pagamento"
    rate = "120/hour"


def _conferir_no_mercado_pago(reserva):
    if not reserva.pagamento_order_id:
        return

    if reserva.status.nome not in (
        STATUS_AGUARDANDO_PAGAMENTO,
        STATUS_EXPIRADA,
    ):
        return

    try:
        confirmacao.processar_order(reserva.pagamento_order_id)
    except mercadopago.MercadoPagoErro as erro:
        # Sem problema: o webhook ou a próxima consulta resolvem.
        logger.warning("Não foi possível conferir o pagamento agora: %s", erro)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([SituacaoPagamentoThrottle])
def situacao_pagamento(request):
    reserva = reserva_da_chave(request.query_params.get("chave"))

    if reserva is None:
        return Response(
            {"erro": "Reserva não encontrada."},
            status=status.HTTP_404_NOT_FOUND,
        )

    _conferir_no_mercado_pago(reserva)
    reserva.refresh_from_db()

    nome_status = reserva.status.nome

    # Prazo vencido e ainda sem aviso: para o cliente, já está expirada.
    if reserva.pagamento_vencido():
        nome_status = STATUS_EXPIRADA

    pagamento = {"necessario": False}

    if nome_status == STATUS_AGUARDANDO_PAGAMENTO:
        pagamento = dados_de_pagamento(reserva)
        pagamento.pop("acompanhamento", None)

    return Response({
        "codigo_reserva": reserva.codigo_reserva,
        "status": nome_status,
        "data_reserva": reserva.data_reserva,
        "hora_inicio": reserva.hora_inicio,
        "hora_fim": reserva.hora_fim,
        "valor_total": str(reserva.valor_total),
        "pagamento": pagamento,
    })
