"""
Entrada e saída do painel do administrador.

Entrar tem duas etapas:
1. POST /api/admin-login/ com usuário e senha. Senha certa: um código de 6
   dígitos vai para o e-mail do administrador e a resposta traz um
   "desafio" (com LOGIN_ADMIN_COM_CODIGO=False a resposta já traz o token).
2. POST /api/admin-login/codigo/ com o desafio e o código (e "confiar":
   true para confiar neste dispositivo por 30 dias). Com o aplicativo
   autenticador ativo (config/autenticador.py), a etapa 1 responde
   etapa "aplicativo", nada vai por e-mail, e o código é o do aplicativo
   ou um código de recuperação.

Entrou: a sessão vai em cookies seguros (config/sessao_admin.py), nunca
na resposta. Num aparelho confiável (cookie laje_aparelho válido), a senha
certa já basta, sem código, até o fim dos 30 dias.

Proteções:
- qualquer falha (usuário inexistente, senha errada, conta que não é de
  administrador, conta desativada) tem a MESMA resposta: ninguém descobre
  se uma senha de cliente funcionaria no painel;
- limite por IP (AdminLoginThrottle) e por usuário (config/tentativas.py):
  FALHAS_MAXIMAS erros seguidos bloqueiam aquele IP naquela conta por
  BLOQUEIO_MINUTOS; muitos erros de IPs diferentes bloqueiam a conta,
  menos para quem está num aparelho confiável;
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

from config import tentativas
from config.autenticacao import TokenComValidade
from config.autenticador import (
    autenticador_ativo,
    avisar_por_email,
    codigos_restantes,
    conferir_codigo,
)
from config.sessao_admin import (
    aparelho_confiavel,
    apagar_cookies_da_sessao,
    criar_aparelho,
    criar_sessao,
)
from config.permissions import IsAdminUser
from configuracao_laje.contato import com_assinatura
from documentos.aceites import ip_do_pedido
from historico.models import Registro
from historico.registro import registrar
from users.models import CodigoAcessoAdmin, SessaoAdmin

logger = logging.getLogger(__name__)

FALHAS_MAXIMAS = tentativas.POR_IP
BLOQUEIO_MINUTOS = tentativas.BLOQUEIO_MINUTOS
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


def _ip(request):
    return ip_do_pedido(request)


def _bloqueado(request, username):
    # Num aparelho confiável do próprio administrador, só o limite por IP
    # vale: quem erra a senha de propósito não tranca o dono para fora.
    admin = _conta_de_admin(username)
    confiavel = admin is not None and aparelho_confiavel(request, admin) is not None
    return tentativas.bloqueado(
        "admin", username, _ip(request), aparelho_confiavel=confiavel
    )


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


def _entrar(request, usuario, como, confiar=False, aparelho=None):
    resposta = Response({'username': usuario.get_username()})
    if confiar and aparelho is None:
        aparelho = criar_aparelho(request, usuario, resposta)
        como += ", aparelho marcado como confiável por 30 dias"
    elif aparelho is not None:
        aparelho.ultimo_uso_em = timezone.now()
        aparelho.save(update_fields=['ultimo_uso_em'])
    criar_sessao(request, usuario, resposta, aparelho=aparelho)
    if aparelho is not None:
        resposta.data['confiavel_ate'] = aparelho.expira_em
    registrar(
        Registro.LOGIN_ADMIN,
        f"Entrou no painel ({como}).",
        usuario=usuario,
        objeto=usuario.get_username(),
        dados={"ip": ip_do_pedido(request)},
    )
    return resposta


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

    if _bloqueado(request, username):
        return Response({'erro': MENSAGEM_BLOQUEADO}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    user = authenticate(username=username, password=password)

    # Senha errada, conta de cliente ou desativada: mesma resposta.
    if not user or not user.is_active or not (user.is_staff or user.is_superuser):
        falhas = tentativas.contar_falha("admin", username, _ip(request))
        _registrar_falha(request, username, f"senha errada ({falhas}ª tentativa seguida)")
        if falhas >= FALHAS_MAXIMAS:
            return Response({'erro': MENSAGEM_BLOQUEADO}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        return _resposta_invalida()

    tentativas.limpar("admin", username, _ip(request))

    if not getattr(settings, 'LOGIN_ADMIN_COM_CODIGO', True):
        return _entrar(request, user, "usuário e senha")

    aparelho = aparelho_confiavel(request, user)
    if aparelho is not None:
        return _entrar(request, user, "senha em aparelho confiável", aparelho=aparelho)

    # Com o aplicativo autenticador ativo, nada vai por e-mail: o código
    # vem do celular (config/autenticador.py).
    if autenticador_ativo(user):
        desafio = secrets.token_urlsafe(32)
        with transaction.atomic():
            CodigoAcessoAdmin.objects.filter(user=user, usado_em__isnull=True).delete()
            CodigoAcessoAdmin.objects.create(
                user=user,
                desafio_hash=_hash(desafio),
                codigo_hash="",
                por_aplicativo=True,
                expira_em=timezone.now() + timedelta(minutes=CODIGO_VALIDADE_MINUTOS),
            )
        return Response({
            'etapa': 'aplicativo',
            'desafio': desafio,
            'validade_minutos': CODIGO_VALIDADE_MINUTOS,
        })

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
    digitado = str(dados.get('codigo') or '').strip()[:40]
    codigo = ''.join(c for c in digitado if c.isdigit())

    if not desafio or not digitado:
        return Response({'erro': 'Digite o código.'}, status=status.HTTP_400_BAD_REQUEST)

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

        if pedido.por_aplicativo:
            como = conferir_codigo(usuario, digitado)
            certo = como is not None
        else:
            como = "e-mail"
            certo = len(codigo) == 6 and hmac.compare_digest(
                pedido.codigo_hash, _hash(f"{desafio}:{codigo}")
            )

        if not certo:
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

        if como == "recuperacao":
            restantes = codigos_restantes(usuario)
            transaction.on_commit(lambda: avisar_por_email(
                usuario, "Código de recuperação usado",
                "Alguém entrou no painel com a sua senha e um código de "
                f"recuperação. Restam {restantes} código(s). Se perdeu o "
                "celular, desative e ative de novo o aplicativo autenticador "
                "em Configurações > Acesso ao painel.",
            ))

        descricao = {
            "aplicativo": "senha e aplicativo autenticador",
            "recuperacao": "senha e código de recuperação",
        }.get(como, "senha e código por e-mail")
        return _entrar(
            request, usuario, descricao,
            confiar=dados.get('confiar') is True,
        )


@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def admin_logout(request):
    """
    Sair do painel: a sessão acaba no servidor e os cookies saem do
    navegador. O aparelho continua confiável (a próxima entrada pede só a
    senha); para desfazer, use a tela "Sessões e aparelhos".
    """
    resposta = Response({'mensagem': 'Você saiu do painel.'})
    if isinstance(request.auth, SessaoAdmin):
        request.auth.encerrada_em = timezone.now()
        request.auth.save(update_fields=['encerrada_em'])
        apagar_cookies_da_sessao(resposta)
    else:
        request.auth.delete()
    return resposta


@api_view(['GET'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def admin_sessao(request):
    """Quem está no painel (a tela de entrar usa para pular o login)."""
    return Response({'username': request.user.get_username()})
