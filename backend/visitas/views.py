"""
- POST /api/visita/          pública: a página avisa que foi aberta.
- GET  /api/painel/visitas/  só administradores: os números.
"""
import logging

from django.db import Error as ErroDoBanco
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

from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from config.sessao_admin import COOKIE_SESSAO
from documentos.aceites import ip_do_pedido

from .contagem import contar, embaralhar, eh_robo, resumo

logger = logging.getLogger(__name__)


class VisitaThrottle(AnonRateThrottle):
    """Cada página aberta faz um pedido; no celular muita gente divide o IP."""
    scope = "visita"
    rate = "300/hour"

    def get_ident(self, request):
        # O contador de tentativas também não guarda o IP.
        return embaralhar(super().get_ident(request), "limite")


def _deve_contar(request, navegador):
    # O cookie do painel só existe no navegador de quem entrou como
    # administrador; ele nem precisa ser conferido para não contar.
    if COOKIE_SESSAO in request.COOKIES:
        return False

    # Quem liga "não me rastreie" no navegador fica de fora.
    if "1" in (request.META.get("HTTP_DNT"), request.META.get("HTTP_SEC_GPC")):
        return False

    return not eh_robo(navegador)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([VisitaThrottle])
def registrar_visita(request):
    """
    Não recebe nem devolve dados: responde 204 tendo contado ou não. Um
    erro aqui nunca pode atrapalhar a página.
    """
    navegador = request.META.get("HTTP_USER_AGENT", "")

    if _deve_contar(request, navegador):
        try:
            contar(ip_do_pedido(request) or "", navegador)
        except ErroDoBanco:
            logger.exception("Não foi possível contar a visita.")

    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def visitas_do_painel(request):
    return Response(resumo())
