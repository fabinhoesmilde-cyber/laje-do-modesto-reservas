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

from . import alteracao
from .models import PedidoAlteracao
from .pagamento_reserva import dados_de_pagamento, reserva_da_chave
from .regras import STATUS_AGUARDANDO_PAGAMENTO, STATUS_EXPIRADA

logger = logging.getLogger(__name__)

STATUS_CONFIRMADA = "CONFIRMADA"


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


def _conferir_pedido_de_alteracao(reserva):
    """
    Último pedido de alteração com cobrança da diferença. Se ainda aguarda
    pagamento, pergunta ao Mercado Pago (como na reserva).
    """
    pedido = (
        reserva.pedidos_alteracao.exclude(pagamento_order_id__isnull=True)
        .order_by("-criado_em")
        .first()
    )

    if pedido is None:
        return None

    if pedido.situacao in (
        PedidoAlteracao.AGUARDANDO_PAGAMENTO,
        PedidoAlteracao.EXPIRADO,
    ):
        try:
            confirmacao.processar_order(pedido.pagamento_order_id)
        except mercadopago.MercadoPagoErro as erro:
            logger.warning(
                "Não foi possível conferir a diferença agora: %s", erro
            )

    return pedido


def _detalhes_da_confirmacao(reserva):
    """
    O que a tela de "reserva confirmada" mostra além do básico: o que foi
    pago, item a item, a regra de cancelamento e o contato da laje.

    Sem dados pessoais do cliente (nome, e-mail, CPF, telefone): quem tem
    a chave só vê a reserva, nunca quem a fez.
    """
    from .comprovante import dados_do_comprovante
    from .regras import (
        DURACAO_BASE_HORAS,
        POLITICA_V2,
        PRAZO_ARREPENDIMENTO_DIAS,
        faixas_para_mostrar,
    )

    dados = dados_do_comprovante(reserva)
    contato = dados["contato"]

    cancelamento = None
    if getattr(reserva, "politica_cancelamento", "") == POLITICA_V2:
        cancelamento = {
            "arrependimento_dias": PRAZO_ARREPENDIMENTO_DIAS,
            "faixas": [
                {"texto": f["texto"], "percentual": f["percentual"]}
                for f in faixas_para_mostrar()
            ],
        }

    return {
        "itens": [
            {"descricao": descricao, "valor": str(valor)}
            for descricao, valor in dados["itens"]
        ],
        "pagamento": dados["pagamento"],
        "convidados": reserva.quantidade_convidados,
        "horas_extras": reserva.horas_extras or 0,
        "duracao_base_horas": DURACAO_BASE_HORAS,
        "cancelamento": cancelamento,
        "laje": {
            "nome": contato["nome"],
            "telefone": contato["telefone"],
            "email": contato["email"],
            "endereco": contato["endereco"],
        },
    }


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
    pedido = _conferir_pedido_de_alteracao(reserva)
    reserva.refresh_from_db()

    nome_status = reserva.status.nome

    # Prazo vencido e ainda sem aviso: para o cliente, já está expirada.
    if reserva.pagamento_vencido():
        nome_status = STATUS_EXPIRADA

    pagamento = {"necessario": False}

    if nome_status == STATUS_AGUARDANDO_PAGAMENTO:
        pagamento = dados_de_pagamento(reserva)
        pagamento.pop("acompanhamento", None)

    resposta = {
        "codigo_reserva": reserva.codigo_reserva,
        "status": nome_status,
        "data_reserva": reserva.data_reserva,
        "hora_inicio": reserva.hora_inicio,
        "hora_fim": reserva.hora_fim,
        "valor_total": str(reserva.valor_total),
        "pagamento": pagamento,
    }

    if nome_status == STATUS_CONFIRMADA:
        try:
            resposta["confirmacao"] = _detalhes_da_confirmacao(reserva)
        except Exception:
            # A tela funciona sem os detalhes; a confirmação não pode falhar.
            logger.exception(
                "Detalhes da reserva %s indisponíveis.", reserva.codigo_reserva
            )

    if pedido is not None:
        pedido.refresh_from_db()
        resposta["alteracao"] = alteracao.dados_do_pedido(pedido)

    return Response(resposta)
