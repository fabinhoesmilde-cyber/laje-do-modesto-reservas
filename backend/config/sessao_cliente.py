"""
Login do cliente em cookie seguro (antes ficava no localStorage).

No localStorage, qualquer script da página lê o token: se um dia um script
malicioso rodar no site, leva o login do cliente embora. No cookie
HttpOnly, nenhum JavaScript lê.

Cookies:
- laje_cliente       o token do cliente (HttpOnly, caminho /api/,
                     SameSite=Strict, Secure com USAR_HTTPS).
- laje_cliente_csrf  proteção contra CSRF: as telas leem e devolvem no
                     cabeçalho X-CSRFToken em todo POST/PUT/PATCH/DELETE.
                     É um HMAC do token: não revela o token e não precisa
                     de coluna no banco.

O token continua o mesmo de antes (rest_framework Token, prazo
TOKEN_VALIDADE_CLIENTE_DIAS, compartilhado pelos aparelhos do cliente);
só muda o caminho por onde viaja. O cabeçalho Authorization continua
aceito (testes e integrações), mas as telas não recebem mais o token.

O cookie só vale nos pedidos com o cabeçalho X-Laje-Cliente: 1, que as
telas do cliente mandam. O navegador manda o cookie sozinho para toda a
/api/ (validar cupom, entrar, cadastro...); sem o cabeçalho ele é
ignorado e o pedido segue como visitante, em vez de ser barrado pelo CSRF.
Outro site também não consegue mandar esse cabeçalho (CORS).
"""
import hashlib
import hmac

from django.conf import settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied

COOKIE_SESSAO = "laje_cliente"
COOKIE_CSRF = "laje_cliente_csrf"
CAMINHO_SESSAO = "/api/"
CABECALHO_CSRF = "HTTP_X_CSRFTOKEN"
CABECALHO_AREA = "HTTP_X_LAJE_CLIENTE"

MENSAGEM_CSRF = "Falha na verificação de segurança. Recarregue a página e tente de novo."


def _seguro():
    return bool(getattr(settings, "USAR_HTTPS", False))


def csrf_do_token(chave):
    return hmac.new(
        settings.SECRET_KEY.encode(),
        f"laje-cliente-csrf:{chave}".encode(),
        hashlib.sha256,
    ).hexdigest()


def gravar_cookies(resposta, token):
    from config.autenticacao import validade

    expira_em = token.created + validade(token.user)
    segundos = max(int((expira_em - timezone.now()).total_seconds()), 0)

    resposta.set_cookie(
        COOKIE_SESSAO, token.key, max_age=segundos, path=CAMINHO_SESSAO,
        secure=_seguro(), httponly=True, samesite="Strict",
    )
    # As telas (fora de /api/) precisam ler o CSRF: não é HttpOnly.
    resposta.set_cookie(
        COOKIE_CSRF, csrf_do_token(token.key), max_age=segundos, path="/",
        secure=_seguro(), httponly=False, samesite="Strict",
    )
    return resposta


def apagar_cookies(resposta):
    resposta.delete_cookie(COOKIE_SESSAO, path=CAMINHO_SESSAO, samesite="Strict")
    resposta.delete_cookie(COOKIE_CSRF, path="/", samesite="Strict")
    return resposta


def pedido_da_area_do_cliente(request):
    return request.META.get(CABECALHO_AREA) == "1"


def autenticar_pelo_cookie(request):
    """
    (usuário, token) se o cookie do cliente vale; None sem cookie (a rota
    decide se precisa de login); 401 se o cookie não vale mais.
    """
    from config.autenticacao import MENSAGEM_EXPIRADA, token_vencido

    chave = request.COOKIES.get(COOKIE_SESSAO)
    if not chave:
        return None

    # Havia um login, mas não vale mais: 401, e a tela manda para "Entrar".
    token = Token.objects.select_related("user").filter(key=chave[:64]).first()
    if token is None:
        raise AuthenticationFailed(MENSAGEM_EXPIRADA)

    usuario = token.user
    # Só cliente: o painel tem a própria sessão (config/sessao_admin.py).
    if not usuario.is_active or usuario.is_staff or usuario.is_superuser:
        raise AuthenticationFailed(MENSAGEM_EXPIRADA)

    if token_vencido(token):
        token.delete()
        raise AuthenticationFailed(MENSAGEM_EXPIRADA)

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        enviado = request.META.get(CABECALHO_CSRF, "")
        if not enviado or not hmac.compare_digest(enviado, csrf_do_token(chave)):
            raise PermissionDenied(MENSAGEM_CSRF)

    return usuario, token
