"""
Entrada e saída do painel do administrador.

Entrar tem duas etapas:
1. POST /api/admin-login/ com usuário e senha. Senha certa: um código de 6
   dígitos vai para o e-mail do administrador e a resposta traz um
   "desafio" (com LOGIN_ADMIN_COM_CODIGO=False a resposta já traz o token).
2. POST /api/admin-login/codigo/ com o desafio e o código: devolve o token.

Proteções:
- qualquer falha (usuário inexistente, senha errada, conta que não é de
  administrador, conta desativada) tem a MESMA resposta: ninguém descobre
  se uma senha de cliente funcionaria no painel;
- limite por IP (AdminLoginThrottle) e por usuário: depois de
  FALHAS_MAXIMAS erros seguidos, o usuário fica bloqueado por
  BLOQUEIO_MINUTOS, venha a tentativa de onde vier;
- o código vale CODIGO_VALIDADE_MINUTOS e aceita CODIGO_TENTATIVAS erros;
- entradas e tentativas recusadas em contas de administrador vão para o
  histórico.
"""
import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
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

from config.autenticacao import TokenComValidade, novo_token
from config.permissions import IsAdminUser
from configuracao_laje.contato import com_assinatura
from documentos.aceites import ip_do_pedido
from historico.models import Registro
from historico.registro import registrar
from users.models import CodigoAcessoAdmin

logger = logging.getLogger(__name__)

FALHAS_MAXIMAS = 5
BLOQUEIO_MINUTOS = 15
CODIGO_VALIDADE_MINUTOS = 10
CODIGO_TENTATIVAS = 5

MENSAGEM_INVALIDO = "Usuário ou senha inválidos."
MENSAGEM_BLOQUEADO = (
    f"Muitas tentativas erradas. Aguarde {BLOQUEIO_MINUTOS} minutos e "
    "tente de novo."
)
MENSAGEM_CODIGO_VENCIDO = "Código vencido ou já usado. Entre de novo para receber outro."


class AdminLoginThrottle(AnonRateThrottle):
    scope = 'admin_login'
    rate = '10/hour'


class AdminCodigoThrottle(AnonRateThrottle):
    scope = 'admin_codigo'
    rate = '30/hour'


def _hash(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def _chave_falhas(username):
    return f"admin_login_falhas:{_hash(username.strip().lower())}"


def _bloqueado(username):
    return cache.get(_chave_falhas(username), 0) >= FALHAS_MAXIMAS


def _contar_falha(username):
    chave = _chave_falhas(username)
    falhas = cache.get(chave, 0) + 1
    # O prazo recomeça a cada erro: quem insiste fica bloqueado mais tempo.
    cache.set(chave, falhas, BLOQUEIO_MINUTOS * 60)
    return falhas


def _conta_de_admin(username):
    """A conta de administrador com este usuário, se existir (para o histórico)."""
    if not username.strip():
        return None
    return get_user_model().objects.filter(
        username__iexact=username.strip(), is_staff=True
    ).first()


def _registrar_falha(request, username, motivo):
    admin = _conta_de_admin(username)
    if admin is None:
        return
    registrar(
        Registro.LOGIN_ADMIN_FALHOU,
        f"Entrada no painel recusada para \"{admin.get_username()}\": {motivo}.",
        origem=Registro.SISTEMA,
        objeto=admin.get_username(),
        dados={"ip": ip_do_pedido(request)},
    )


def _resposta_invalida():
    return Response({'erro': MENSAGEM_INVALIDO}, status=status.HTTP_401_UNAUTHORIZED)


def _entrar(request, usuario, como):
    token = novo_token(usuario)
    registrar(
        Registro.LOGIN_ADMIN,
        f"Entrou no painel ({como}).",
        usuario=usuario,
        objeto=usuario.get_username(),
        dados={"ip": ip_do_pedido(request)},
    )
    return Response({'token': token.key, 'username': usuario.get_username()})


def email_mascarado(email):
    """fabio@gmail.com -> f****@gmail.com"""
    nome, _, dominio = email.partition("@")
    if not dominio:
        return "seu e-mail"
    return f"{nome[:1]}****@{dominio}"


def _enviar_codigo(usuario, codigo):
    mensagem = (
        f"Olá, {usuario.first_name or usuario.get_username()}!\n\n"
        f"Seu código para entrar no painel da Laje do Modesto é:\n\n"
        f"    {codigo}\n\n"
        f"Ele vale por {CODIGO_VALIDADE_MINUTOS} minutos e só pode ser usado uma vez.\n\n"
        "Se não foi você que tentou entrar, alguém sabe a sua senha: troque-a "
        "agora pelo \"Esqueci a senha\" da tela de entrada."
    )
    send_mail(
        subject=f"{codigo} é o seu código de acesso - Laje do Modesto",
        message=com_assinatura(mensagem),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[usuario.email],
        fail_silently=False,
    )


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AdminLoginThrottle])
def admin_login(request):
    dados = request.data if isinstance(request.data, dict) else {}
    username = str(dados.get('username') or '')
    password = str(dados.get('password') or '')

    if not username.strip() or not password:
        return Response(
            {'erro': 'Informe o usuário e a senha.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if _bloqueado(username):
        return Response({'erro': MENSAGEM_BLOQUEADO}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    user = authenticate(username=username, password=password)

    # Senha errada, conta de cliente ou desativada: mesma resposta.
    if not user or not user.is_active or not (user.is_staff or user.is_superuser):
        falhas = _contar_falha(username)
        _registrar_falha(request, username, f"senha errada ({falhas}ª tentativa seguida)")
        if falhas >= FALHAS_MAXIMAS:
            return Response({'erro': MENSAGEM_BLOQUEADO}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        return _resposta_invalida()

    cache.delete(_chave_falhas(username))

    if not getattr(settings, 'LOGIN_ADMIN_COM_CODIGO', True):
        return _entrar(request, user, "usuário e senha")

    if not user.email:
        return Response(
            {'erro': 'Este administrador não tem e-mail cadastrado para receber o '
                     'código de acesso. Cadastre o e-mail no servidor (ver o guia de deploy).'},
            status=status.HTTP_400_BAD_REQUEST
        )

    desafio = secrets.token_urlsafe(32)
    codigo = f"{secrets.randbelow(1_000_000):06d}"

    try:
        with transaction.atomic():
            # Um código novo anula os anteriores ainda não usados.
            CodigoAcessoAdmin.objects.filter(user=user, usado_em__isnull=True).delete()
            CodigoAcessoAdmin.objects.create(
                user=user,
                desafio_hash=_hash(desafio),
                codigo_hash=_hash(f"{desafio}:{codigo}"),
                expira_em=timezone.now() + timedelta(minutes=CODIGO_VALIDADE_MINUTOS),
            )
            _enviar_codigo(user, codigo)
    except Exception:
        logger.exception("Falha ao enviar o código de acesso do painel.")
        return Response(
            {'erro': 'Não foi possível enviar o código por e-mail. Tente de novo em instantes.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )

    return Response({
        'etapa': 'codigo',
        'desafio': desafio,
        'email': email_mascarado(user.email),
        'validade_minutos': CODIGO_VALIDADE_MINUTOS,
    })


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AdminCodigoThrottle])
def admin_login_codigo(request):
    dados = request.data if isinstance(request.data, dict) else {}
    desafio = str(dados.get('desafio') or '').strip()
    codigo = ''.join(c for c in str(dados.get('codigo') or '') if c.isdigit())

    if not desafio or len(codigo) != 6:
        return Response({'erro': 'Digite os 6 números do código.'}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        pedido = CodigoAcessoAdmin.objects.select_for_update().select_related('user').filter(
            desafio_hash=_hash(desafio),
            usado_em__isnull=True,
            expira_em__gt=timezone.now(),
        ).first()

        if pedido is None or pedido.tentativas >= CODIGO_TENTATIVAS:
            return Response({'erro': MENSAGEM_CODIGO_VENCIDO}, status=status.HTTP_400_BAD_REQUEST)

        usuario = pedido.user
        if not usuario.is_active or not (usuario.is_staff or usuario.is_superuser):
            return Response({'erro': MENSAGEM_CODIGO_VENCIDO}, status=status.HTTP_400_BAD_REQUEST)

        if not hmac.compare_digest(pedido.codigo_hash, _hash(f"{desafio}:{codigo}")):
            pedido.tentativas += 1
            pedido.save(update_fields=['tentativas'])
            restantes = CODIGO_TENTATIVAS - pedido.tentativas
            registrar(
                Registro.LOGIN_ADMIN_FALHOU,
                f"Código de acesso errado para \"{usuario.get_username()}\" "
                f"({pedido.tentativas}ª tentativa).",
                origem=Registro.SISTEMA,
                objeto=usuario.get_username(),
                dados={"ip": ip_do_pedido(request)},
            )
            if restantes <= 0:
                return Response({'erro': MENSAGEM_CODIGO_VENCIDO}, status=status.HTTP_400_BAD_REQUEST)
            return Response(
                {'erro': f'Código incorreto. Restam {restantes} tentativa(s).'},
                status=status.HTTP_400_BAD_REQUEST
            )

        pedido.usado_em = timezone.now()
        pedido.save(update_fields=['usado_em'])
        return _entrar(request, usuario, "senha e código por e-mail")


@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def admin_logout(request):
    """Sair do painel: o token é apagado no servidor."""
    request.auth.delete()
    return Response({'mensagem': 'Você saiu do painel.'})
