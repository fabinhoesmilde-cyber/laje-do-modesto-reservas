"""
Login por token com prazo de validade.

- Administrador: vale TOKEN_VALIDADE_ADMIN_HORAS (padrão 12 horas). Cada
  login gera um token novo e derruba o anterior; "Sair" apaga o token no
  servidor.
- Cliente: vale TOKEN_VALIDADE_CLIENTE_DIAS (padrão 7 dias). O mesmo token
  serve para os aparelhos em que ele entrou, até vencer; depois disso o
  próximo login gera um novo. Viaja num cookie HttpOnly
  (config/sessao_cliente.py), nunca no corpo da resposta.

Token vencido é apagado na hora e a resposta é 401 ("Sua sessão
expirou"), que as telas já tratam mandando para a página de entrar.
"""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication, get_authorization_header
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

MENSAGEM_EXPIRADA = "Sua sessão expirou. Entre novamente."


def validade(usuario):
    if usuario.is_staff or usuario.is_superuser:
        return timedelta(hours=getattr(settings, "TOKEN_VALIDADE_ADMIN_HORAS", 12))

    return timedelta(days=getattr(settings, "TOKEN_VALIDADE_CLIENTE_DIAS", 7))


def token_vencido(token, agora=None):
    agora = agora or timezone.now()
    return token.created + validade(token.user) <= agora


@transaction.atomic
def novo_token(usuario):
    """Apaga o token anterior (se houver) e cria outro."""
    Token.objects.filter(user=usuario).delete()
    return Token.objects.create(user=usuario)


@transaction.atomic
def token_valido(usuario):
    """O token atual, se ainda vale; senão, um novo."""
    token = Token.objects.select_related("user").filter(user=usuario).first()

    if token is None or token_vencido(token):
        return novo_token(usuario)

    return token


class TokenComValidade(TokenAuthentication):
    """
    TokenAuthentication do DRF, recusando tokens vencidos.

    Sem o cabeçalho Authorization, aceita também o cookie de sessão do
    painel do administrador (config/sessao_admin.py) e o do cliente
    (config/sessao_cliente.py).
    """

    def authenticate(self, request):
        if get_authorization_header(request):
            return super().authenticate(request)

        from config import sessao_admin, sessao_cliente

        # O cookie do cliente só vale quando a tela do cliente pede
        # (X-Laje-Cliente: 1). Nos outros pedidos (validar cupom, entrar,
        # cadastro...) o navegador manda o cookie sozinho, sem o CSRF: ali
        # ele é ignorado e o pedido segue como antes.
        if sessao_cliente.pedido_da_area_do_cliente(request):
            return sessao_cliente.autenticar_pelo_cookie(request)

        return sessao_admin.autenticar_pelo_cookie(request)

    def authenticate_credentials(self, key):
        usuario, token = super().authenticate_credentials(key)

        if token_vencido(token):
            token.delete()
            raise AuthenticationFailed(MENSAGEM_EXPIRADA)

        return usuario, token
