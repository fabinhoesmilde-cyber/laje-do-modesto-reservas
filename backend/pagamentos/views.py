import logging

from django.conf import settings
from rest_framework import status, viewsets
from config.autenticacao import TokenComValidade
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from config.permissions import IsAdminUser
from . import confirmacao, mercadopago
from .assinatura import assinatura_valida
from .models import Pagamento
from .serializers import PagamentoSerializer

logger = logging.getLogger(__name__)


class PagamentoViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Pagamento.objects.select_related(
        "reserva__cliente", "reserva__status"
    )
    serializer_class = PagamentoSerializer

    authentication_classes = [TokenComValidade]
    permission_classes = [IsAdminUser]


def _id_da_order(request):
    """Número da order avisada (o Mercado Pago manda na URL e no corpo)."""
    data_id = request.query_params.get("data.id")

    if not data_id and isinstance(request.data, dict):
        data_id = (request.data.get("data") or {}).get("id")

    data_id = str(data_id or "").strip()

    # Só letras e números: nada de barras ou outros símbolos na URL do
    # Mercado Pago.
    if not data_id or len(data_id) > 64 or not data_id.isalnum():
        return None

    return data_id


def _tipo_do_aviso(request):
    tipo = request.query_params.get("type")

    if not tipo and isinstance(request.data, dict):
        tipo = request.data.get("type")

    return tipo


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([])
def webhook_mercadopago(request):
    """
    Recebe os avisos do Mercado Pago sobre as orders.

    Respostas:
    - 200: aviso recebido (mesmo quando não muda nada);
    - 401: assinatura inválida;
    - 503: assinatura secreta não configurada no .env;
    - 500: não foi possível consultar o Mercado Pago (ele tenta de novo).
    """
    segredo = getattr(settings, "MERCADOPAGO_WEBHOOK_SECRET", "")

    if not segredo:
        logger.error("MERCADOPAGO_WEBHOOK_SECRET não está configurado no .env.")
        return Response(status=status.HTTP_503_SERVICE_UNAVAILABLE)

    order_id = _id_da_order(request)

    if not assinatura_valida(
        segredo,
        request.headers.get("x-signature"),
        request.headers.get("x-request-id"),
        order_id,
    ):
        logger.warning("Aviso do Mercado Pago com assinatura inválida.")
        return Response(status=status.HTTP_401_UNAUTHORIZED)

    if _tipo_do_aviso(request) != "order":
        # Outros tipos de aviso não interessam a este sistema.
        return Response({"recebido": True})

    try:
        resultado = confirmacao.processar_order(order_id)
    except mercadopago.MercadoPagoErro as erro:
        logger.error("Falha ao conferir o pagamento no Mercado Pago: %s", erro)
        return Response(status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    logger.info("Aviso do Mercado Pago processado: %s", resultado)

    return Response({"recebido": True})
