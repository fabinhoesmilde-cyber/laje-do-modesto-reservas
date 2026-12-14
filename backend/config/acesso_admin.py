"""
Acesso ao painel: a própria senha e a lista de administradores.

* Todo administrador troca a própria senha (senha atual + nova).
* Só o dono técnico (conta "superusuário") adiciona, desativa e reativa
  administradores. Assim, quem roubar o login de outro administrador não
  consegue tirar o acesso do dono nem criar contas novas.
* O dono nunca digita a senha de ninguém: o novo administrador recebe um
  convite por e-mail e cria a própria senha (mesma página e mesmo pedido de
  uso único do "Esqueci a senha", com validade maior).
* Administrador não é apagado, só desativado: o Histórico continua
  mostrando quem fez cada coisa.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from config.autenticacao import TokenComValidade, novo_token
from config.sessao_admin import encerrar_tudo, trocar_chave
from config.permissions import IsAdminUser
from configuracao_laje.contato import com_assinatura
from documentos.aceites import ip_do_pedido
from historico.models import Registro
from historico.registro import registrar
from notificacoes.models import InscricaoPush
from users.cadastro import erro
from users.models import CodigoAcessoAdmin, ReinicioSenha, SessaoAdmin
from users.servicos import gerar_hash

logger = logging.getLogger(__name__)

VALIDADE_CONVITE_HORAS = 48


class IsDonoTecnico(BasePermission):
    message = "Só a conta do dono técnico pode gerenciar administradores."

    def has_permission(self, request, view):
        usuario = request.user
        return bool(
            usuario
            and usuario.is_authenticated
            and usuario.is_active
            and usuario.is_superuser
        )


class TrocarSenhaAdminThrottle(UserRateThrottle):
    scope = "admin_trocar_senha"
    rate = "10/hour"


def _dados(request):
    return request.data if isinstance(request.data, dict) else {}


def _situacao(usuario):
    if not usuario.is_active:
        return "desativado"
    if not usuario.has_usable_password():
        return "convite_pendente"
    return "ativo"


def _administrador(usuario):
    return {
        "id": usuario.id,
        "username": usuario.get_username(),
        "nome": usuario.first_name,
        "email": usuario.email,
        "dono_tecnico": usuario.is_superuser,
        "situacao": _situacao(usuario),
        "ultimo_acesso": usuario.last_login,
        "criado_em": usuario.date_joined,
    }


def _administradores():
    return get_user_model().objects.filter(is_staff=True).order_by(
        "-is_active", "-is_superuser", "first_name", "username"
    )


# ---------------------------------------------------------------------------
# Quem está logado (e, para o dono técnico, a lista)
# ---------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def acesso_ao_painel(request):
    eu = request.user
    resposta = {"eu": _administrador(eu), "administradores": None}

    if eu.is_superuser:
        resposta["administradores"] = [_administrador(u) for u in _administradores()]

    return Response(resposta)


# ---------------------------------------------------------------------------
# Minha senha
# ---------------------------------------------------------------------------

def _avisar_senha_trocada(usuario):
    base = settings.FRONTEND_URL.rstrip("/")
    mensagem = (
        f"Olá, {usuario.first_name or usuario.get_username()}!\n\n"
        "A senha do seu acesso ao painel da Laje do Modesto acabou de ser "
        "alterada pelo próprio painel.\n\n"
        "Se foi você, não precisa fazer nada.\n\n"
        "Se não foi você, crie uma nova senha agora pelo \"Esqueci a senha\" "
        f"da tela de entrada:\n\n{base}/admin-login.html"
    )
    send_mail(
        subject="Senha do painel alterada - Laje do Modesto",
        message=com_assinatura(mensagem),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[usuario.email],
        fail_silently=False,
    )


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@throttle_classes([TrocarSenhaAdminThrottle])
def trocar_minha_senha(request):
    dados = _dados(request)
    senha_atual = str(dados.get("senha_atual") or "")
    nova_senha = str(dados.get("nova_senha") or "")

    if not senha_atual or not nova_senha:
        return erro("Informe a senha atual e a nova senha.")

    usuario = request.user

    # 400, e não 401: o painel trata 401 como sessão encerrada
    if not usuario.check_password(senha_atual):
        return erro("A senha atual está incorreta.")

    if senha_atual == nova_senha:
        return erro("A nova senha precisa ser diferente da atual.")

    try:
        validate_password(nova_senha, user=usuario)
    except ValidationError as problema:
        return erro(" ".join(problema.messages))

    # O aviso sai antes de gravar: o envio pode levar segundos e, até a
    # troca do token, este aparelho continua com acesso.
    if usuario.email:
        try:
            _avisar_senha_trocada(usuario)
        except Exception:
            logger.exception("Falha ao enviar o aviso de senha do painel alterada.")

    with transaction.atomic():
        usuario.set_password(nova_senha)
        usuario.save(update_fields=["password"])

        # Os outros aparelhos saem; este continua (com chave nova).
        sessao_atual = request.auth if isinstance(request.auth, SessaoAdmin) else None
        encerrar_tudo(usuario, exceto_sessao=sessao_atual)
        if sessao_atual is None:
            token = novo_token(usuario)  # apaga o token anterior
        else:
            Token.objects.filter(user=usuario).delete()
        CodigoAcessoAdmin.objects.filter(user=usuario, usado_em__isnull=True).delete()
        ReinicioSenha.objects.filter(user=usuario, usado_em__isnull=True).delete()

        registrar(
            Registro.SENHA_ADMIN_TROCADA,
            "Senha do painel trocada pelo próprio administrador.",
            usuario=usuario,
            objeto=usuario.get_username(),
            dados={"ip": ip_do_pedido(request)},
        )

    resposta = Response({"mensagem": "Senha alterada. Os outros aparelhos foram desconectados."})
    if sessao_atual is not None:
        trocar_chave(sessao_atual, resposta)
    else:
        # Entrada pelo cabeçalho Authorization (API): devolve o token novo.
        resposta.data["token"] = token.key
    return resposta


# ---------------------------------------------------------------------------
# Administradores (só o dono técnico)
# ---------------------------------------------------------------------------

def _criar_convite(usuario):
    """Pedido de uso único para criar a senha. Anula os anteriores."""
    ReinicioSenha.objects.filter(user=usuario, usado_em__isnull=True).delete()
    token = secrets.token_urlsafe(32)
    ReinicioSenha.objects.create(
        user=usuario,
        token_hash=gerar_hash(token),
        expira_em=timezone.now() + timedelta(hours=VALIDADE_CONVITE_HORAS),
    )
    return token


def _enviar_convite(usuario, token, convidado_por):
    base = settings.FRONTEND_URL.rstrip("/")
    link = f"{base}/admin-redefinir-senha.html?token={token}"
    quem = convidado_por.first_name or convidado_por.get_username()
    mensagem = (
        f"Olá, {usuario.first_name or usuario.get_username()}!\n\n"
        f"{quem} cadastrou você como administrador do painel da Laje do "
        "Modesto.\n\n"
        f"1. Crie a sua senha pelo link abaixo (válido por {VALIDADE_CONVITE_HORAS} horas):\n\n"
        f"{link}\n\n"
        f"2. Depois, entre em {base}/admin-login.html com o usuário "
        f"\"{usuario.get_username()}\" e a senha que você criou.\n\n"
        "A cada entrada no painel enviamos um código de 6 números para este "
        "e-mail. Não passe a sua senha nem o código para ninguém."
    )
    send_mail(
        subject="Seu acesso ao painel - Laje do Modesto",
        message=com_assinatura(mensagem),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[usuario.email],
        fail_silently=False,
    )


def _buscar_admin(admin_id):
    return _administradores().filter(id=admin_id).first()


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsDonoTecnico])
def adicionar_administrador(request):
    dados = _dados(request)
    nome = str(dados.get("nome") or "").strip()
    username = str(dados.get("username") or "").strip()
    email = str(dados.get("email") or "").strip().lower()

    if not nome or not username or not email:
        return erro("Informe o nome, o usuário e o e-mail.")

    if len(nome) > 150:
        return erro("O nome é muito longo.")

    Usuario = get_user_model()

    try:
        Usuario.username_validator(username)
    except ValidationError:
        return erro(
            "O usuário pode ter só letras, números e os sinais @ . + - _ "
            "(sem espaços nem acentos)."
        )

    if len(username) > 150:
        return erro("O usuário é muito longo.")

    try:
        validate_email(email)
    except ValidationError:
        return erro("Informe um e-mail válido.")

    if Usuario.objects.filter(username__iexact=username).exists():
        return erro("Já existe uma conta com este usuário. Escolha outro.")

    # O código de acesso e o "Esqueci a senha" procuram o administrador
    # pelo e-mail: cada um precisa do seu.
    if Usuario.objects.filter(is_staff=True, email__iexact=email).exists():
        return erro("Este e-mail já é de outro administrador.")

    try:
        with transaction.atomic():
            novo = Usuario(
                username=username,
                email=email,
                first_name=nome,
                is_staff=True,
                is_superuser=False,
                is_active=True,
            )
            novo.set_unusable_password()
            novo.save()

            token = _criar_convite(novo)
            _enviar_convite(novo, token, request.user)

            registrar(
                Registro.ADMIN_CRIADO,
                f"Administrador {username} ({nome}) adicionado. Convite enviado para {email}.",
                usuario=request.user,
                objeto=username,
                dados={"ip": ip_do_pedido(request)},
            )
    except Exception:
        logger.exception("Falha ao adicionar administrador.")
        return erro(
            "Não foi possível enviar o convite por e-mail. Nada foi salvo; "
            "tente de novo em instantes.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "mensagem": f"Administrador adicionado. Enviamos o convite para {email}.",
            "administrador": _administrador(novo),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsDonoTecnico])
def reenviar_convite(request, admin_id):
    alvo = _buscar_admin(admin_id)

    if alvo is None:
        return erro("Administrador não encontrado.", status.HTTP_404_NOT_FOUND)

    if _situacao(alvo) != "convite_pendente":
        return erro("Este administrador já criou a senha ou está desativado.")

    try:
        with transaction.atomic():
            token = _criar_convite(alvo)
            _enviar_convite(alvo, token, request.user)
    except Exception:
        logger.exception("Falha ao reenviar o convite de administrador.")
        return erro(
            "Não foi possível enviar o convite por e-mail. Tente de novo em instantes.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response({"mensagem": f"Convite reenviado para {alvo.email}."})


def _mudar_situacao(request, admin_id, ativo):
    alvo = _buscar_admin(admin_id)

    if alvo is None:
        return erro("Administrador não encontrado.", status.HTTP_404_NOT_FOUND)

    if alvo.pk == request.user.pk:
        return erro("Você não pode desativar a sua própria conta.")

    if alvo.is_active == ativo:
        return Response({"administrador": _administrador(alvo)})

    with transaction.atomic():
        alvo.is_active = ativo
        alvo.save(update_fields=["is_active"])

        if not ativo:
            # Sai do painel na hora e nenhum código ou link pendente vale
            Token.objects.filter(user=alvo).delete()
            encerrar_tudo(alvo)
            InscricaoPush.objects.filter(usuario=alvo).delete()
            CodigoAcessoAdmin.objects.filter(user=alvo, usado_em__isnull=True).delete()
            ReinicioSenha.objects.filter(user=alvo, usado_em__isnull=True).delete()

        registrar(
            Registro.ADMIN_REATIVADO if ativo else Registro.ADMIN_DESATIVADO,
            f"Administrador {alvo.get_username()} {'reativado' if ativo else 'desativado'}.",
            usuario=request.user,
            objeto=alvo.get_username(),
            dados={"ip": ip_do_pedido(request)},
        )

    return Response({"administrador": _administrador(alvo)})


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsDonoTecnico])
def desativar_administrador(request, admin_id):
    return _mudar_situacao(request, admin_id, ativo=False)


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsDonoTecnico])
def reativar_administrador(request, admin_id):
    return _mudar_situacao(request, admin_id, ativo=True)
