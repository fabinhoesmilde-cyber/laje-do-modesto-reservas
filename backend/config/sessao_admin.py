"""
Sessão do painel do administrador em cookies seguros.

Por que cookie e não o token no localStorage: o cookie de sessão é
HttpOnly (nenhum JavaScript da página consegue ler, nem um script
malicioso), Secure em produção (só viaja em HTTPS) e SameSite=Strict
(outro site não consegue usá-lo).

Cookies:
- laje_painel        sessão (HttpOnly, caminho /api/).
- laje_painel_csrf   proteção contra CSRF: o painel lê e devolve no
                     cabeçalho X-CSRFToken em todo POST/PUT/PATCH/DELETE.
- laje_aparelho      "Confiar neste dispositivo" (HttpOnly, só vai para a
                     tela de entrar): 30 dias fixos contados do código.

Prazos:
- sem confiar no aparelho: SESSAO_ADMIN_HORAS (12 horas, como antes);
- com aparelho confiável: até o fim dos 30 dias do aparelho, sem renovar.
- a chave da sessão muda a cada ROTACAO_HORAS de uso (a anterior ainda
  vale por TOLERANCIA_ROTACAO para pedidos que já estavam a caminho).

No banco ficam só os hashes (SHA-256) das chaves.
"""
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from documentos.aceites import ip_do_pedido
from users.models import AparelhoConfiavel, SessaoAdmin

COOKIE_SESSAO = "laje_painel"
COOKIE_CSRF = "laje_painel_csrf"
COOKIE_APARELHO = "laje_aparelho"
CABECALHO_CSRF = "HTTP_X_CSRFTOKEN"

CAMINHO_SESSAO = "/api/"
CAMINHO_APARELHO = "/api/admin-login/"

APARELHO_DIAS = 30
ROTACAO_HORAS = 24
TOLERANCIA_ROTACAO = timedelta(minutes=2)
ATUALIZAR_USO_A_CADA = timedelta(minutes=5)

MENSAGEM_CSRF = "Falha na verificação de segurança. Recarregue a página e tente de novo."


def gerar_hash(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def validade_sem_aparelho():
    return timedelta(hours=getattr(settings, "TOKEN_VALIDADE_ADMIN_HORAS", 12))


def _seguro():
    return bool(getattr(settings, "USAR_HTTPS", False))


# ---------------------------------------------------------------------------
# Nome do aparelho (para a lista de sessões)

_NAVEGADORES = (
    ("EdgA?/", "Edge"),
    ("SamsungBrowser/", "Samsung Internet"),
    ("OPR/", "Opera"),
    ("Firefox/|FxiOS/", "Firefox"),
    ("Chrome/|CriOS/", "Chrome"),
    ("Safari/", "Safari"),
)
_SISTEMAS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("Macintosh|Mac OS X", "Mac"),
    ("Linux", "Linux"),
)


def nome_do_aparelho(request):
    agente = request.META.get("HTTP_USER_AGENT", "")
    navegador = next((n for p, n in _NAVEGADORES if re.search(p, agente)), "Navegador")
    sistema = next((n for p, n in _SISTEMAS if re.search(p, agente)), "")
    return f"{navegador} no {sistema}" if sistema else navegador


# ---------------------------------------------------------------------------
# Criar, ler e encerrar

def _cookie(resposta, nome, valor, expira_em, caminho, http_only=True):
    resposta.set_cookie(
        nome,
        valor,
        max_age=max(int((expira_em - timezone.now()).total_seconds()), 0),
        path=caminho,
        secure=_seguro(),
        httponly=http_only,
        samesite="Strict",
    )


def _gravar_cookies_da_sessao(resposta, chave, csrf, expira_em):
    _cookie(resposta, COOKIE_SESSAO, chave, expira_em, CAMINHO_SESSAO)
    # O CSRF precisa ser lido pelo JavaScript do painel (as páginas ficam
    # fora de /api/), por isso não é HttpOnly e vale para o site todo.
    _cookie(resposta, COOKIE_CSRF, csrf, expira_em, "/", http_only=False)


def apagar_cookies_da_sessao(resposta):
    resposta.delete_cookie(COOKIE_SESSAO, path=CAMINHO_SESSAO, samesite="Strict")
    resposta.delete_cookie(COOKIE_CSRF, path="/", samesite="Strict")


def apagar_cookie_do_aparelho(resposta):
    resposta.delete_cookie(COOKIE_APARELHO, path=CAMINHO_APARELHO, samesite="Strict")


def criar_aparelho(request, usuario, resposta):
    chave = secrets.token_urlsafe(32)
    aparelho = AparelhoConfiavel.objects.create(
        user=usuario,
        chave_hash=gerar_hash(chave),
        nome=nome_do_aparelho(request),
        ip=ip_do_pedido(request),
        expira_em=timezone.now() + timedelta(days=APARELHO_DIAS),
        ultimo_uso_em=timezone.now(),
    )
    _cookie(resposta, COOKIE_APARELHO, chave, aparelho.expira_em, CAMINHO_APARELHO)
    return aparelho


def aparelho_confiavel(request, usuario):
    """O aparelho confiável deste navegador, se ainda vale para este usuário."""
    chave = request.COOKIES.get(COOKIE_APARELHO)
    if not chave:
        return None
    return AparelhoConfiavel.objects.filter(
        user=usuario,
        chave_hash=gerar_hash(chave),
        revogado_em__isnull=True,
        expira_em__gt=timezone.now(),
    ).first()


def criar_sessao(request, usuario, resposta, aparelho=None):
    agora = timezone.now()
    expira_em = aparelho.expira_em if aparelho else agora + validade_sem_aparelho()
    chave = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)

    # Limpeza: sessões que acabaram há mais de 30 dias saem do banco.
    limite = agora - timedelta(days=30)
    SessaoAdmin.objects.filter(user=usuario).filter(
        Q(encerrada_em__lt=limite) | Q(expira_em__lt=limite)
    ).delete()

    sessao = SessaoAdmin.objects.create(
        user=usuario,
        aparelho=aparelho,
        chave_hash=gerar_hash(chave),
        csrf_hash=gerar_hash(csrf),
        nome=nome_do_aparelho(request),
        ip=ip_do_pedido(request),
        rotacionada_em=agora,
        ultimo_uso_em=agora,
        expira_em=expira_em,
    )
    _gravar_cookies_da_sessao(resposta, chave, csrf, expira_em)
    return sessao


def trocar_chave(sessao, resposta):
    """Gera chave e CSRF novos para a sessão (ex.: depois de trocar a senha)."""
    chave = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    sessao.chave_anterior_hash = ""
    sessao.chave_hash = gerar_hash(chave)
    sessao.csrf_hash = gerar_hash(csrf)
    sessao.rotacionada_em = timezone.now()
    sessao.save(update_fields=["chave_anterior_hash", "chave_hash", "csrf_hash", "rotacionada_em"])
    _gravar_cookies_da_sessao(resposta, chave, csrf, sessao.expira_em)


def sessoes_ativas(usuario):
    return SessaoAdmin.objects.filter(
        user=usuario, encerrada_em__isnull=True, expira_em__gt=timezone.now()
    )


def aparelhos_ativos(usuario):
    return AparelhoConfiavel.objects.filter(
        user=usuario, revogado_em__isnull=True, expira_em__gt=timezone.now()
    )


def encerrar_tudo(usuario, exceto_sessao=None):
    """
    Encerra as sessões do painel e desfaz a confiança nos aparelhos do
    usuário. Com exceto_sessao, essa sessão (e o aparelho dela) continua.
    """
    agora = timezone.now()
    sessoes = sessoes_ativas(usuario)
    aparelhos = aparelhos_ativos(usuario)
    if exceto_sessao is not None:
        sessoes = sessoes.exclude(pk=exceto_sessao.pk)
        if exceto_sessao.aparelho_id:
            aparelhos = aparelhos.exclude(pk=exceto_sessao.aparelho_id)
    sessoes.update(encerrada_em=agora)
    aparelhos.update(revogado_em=agora)


def revogar_aparelho(aparelho):
    agora = timezone.now()
    aparelho.revogado_em = agora
    aparelho.save(update_fields=["revogado_em"])
    aparelho.sessoes.filter(encerrada_em__isnull=True).update(encerrada_em=agora)


# ---------------------------------------------------------------------------
# Autenticação de cada pedido (usada por config.autenticacao.TokenComValidade)

def autenticar_pelo_cookie(request):
    """
    (usuário, sessão) se o cookie de sessão vale; None se não há cookie ou
    ele não vale mais (a rota decide se precisa de login: 401).
    """
    chave = request.COOKIES.get(COOKIE_SESSAO)
    if not chave:
        return None

    agora = timezone.now()
    chave_hash = gerar_hash(chave)
    sessao = SessaoAdmin.objects.select_related("user").filter(
        Q(chave_hash=chave_hash)
        | Q(chave_anterior_hash=chave_hash, rotacionada_em__gt=agora - TOLERANCIA_ROTACAO),
        encerrada_em__isnull=True,
        expira_em__gt=agora,
    ).first()
    if sessao is None:
        return None

    usuario = sessao.user
    if not usuario.is_active or not (usuario.is_staff or usuario.is_superuser):
        return None

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        enviado = request.META.get(CABECALHO_CSRF, "")
        if not enviado or not hmac.compare_digest(gerar_hash(enviado), sessao.csrf_hash):
            raise PermissionDenied(MENSAGEM_CSRF)

    campos = {}
    if agora - sessao.ultimo_uso_em > ATUALIZAR_USO_A_CADA:
        campos["ultimo_uso_em"] = agora
    if sessao.chave_hash == chave_hash and agora - sessao.rotacionada_em > timedelta(hours=ROTACAO_HORAS):
        nova = secrets.token_urlsafe(32)
        campos.update(
            chave_hash=gerar_hash(nova),
            chave_anterior_hash=chave_hash,
            rotacionada_em=agora,
        )
        # Só um pedido faz a troca, mesmo com vários chegando juntos.
        if SessaoAdmin.objects.filter(pk=sessao.pk, chave_hash=chave_hash).update(**campos):
            django_request = getattr(request, "_request", request)
            django_request.nova_chave_do_painel = (nova, sessao.expira_em)
        campos = {}
    if campos:
        SessaoAdmin.objects.filter(pk=sessao.pk).update(**campos)

    return usuario, sessao


class RenovarCookieDoPainel:
    """Middleware: grava no navegador a chave nova quando a sessão roda."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resposta = self.get_response(request)
        nova = getattr(request, "nova_chave_do_painel", None)
        if nova:
            chave, expira_em = nova
            _cookie(resposta, COOKIE_SESSAO, chave, expira_em, CAMINHO_SESSAO)
        return resposta
