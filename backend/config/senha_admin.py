"""
"Esqueci a senha" do administrador.

Usa o mesmo pedido com link de uso único da recuperação dos clientes
(users.senha: ReinicioSenha, validade de 1 hora, intervalo mínimo entre
pedidos), mas só para contas de administrador e com outra página
(admin-redefinir-senha.html). Um link de cliente não serve aqui, e um
link de administrador não serve na página dos clientes.

A resposta do pedido é sempre a mesma: ninguém descobre qual e-mail é de
administrador. Trocar a senha derruba o login aberto no painel.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from config.sessao_admin import encerrar_tudo
from configuracao_laje.contato import com_assinatura
from documentos.aceites import ip_do_pedido
from historico.models import Registro
from historico.registro import registrar
from users.cadastro import erro
from users.models import CodigoAcessoAdmin, ReinicioSenha
from users.senha import (
    INTERVALO_MINIMO_MINUTOS,
    MENSAGEM_LINK_INVALIDO,
    VALIDADE_REDEFINICAO_HORAS,
    criar_reinicio,
)
from users.servicos import gerar_hash

logger = logging.getLogger(__name__)

MENSAGEM_PEDIDO = (
    "Se este e-mail for de um administrador, enviamos um link para criar "
    "uma nova senha. Confira a caixa de entrada e o spam."
)


class AdminEsqueciSenhaThrottle(AnonRateThrottle):
    scope = "admin_esqueci_senha"
    rate = "5/hour"


class AdminRedefinirSenhaThrottle(AnonRateThrottle):
    scope = "admin_redefinir_senha"
    rate = "20/hour"


def conta_de_admin_ativa(usuario):
    return bool(usuario.is_active and (usuario.is_staff or usuario.is_superuser))


def _enviar_link(usuario, token):
    base = settings.FRONTEND_URL.rstrip("/")
    link = f"{base}/admin-redefinir-senha.html?token={token}"
    mensagem = (
        f"Olá, {usuario.first_name or usuario.get_username()}!\n\n"
        "Recebemos um pedido para criar uma nova senha do painel da Laje do "
        f"Modesto. Acesse o link abaixo (válido por {VALIDADE_REDEFINICAO_HORAS} hora):\n\n"
        f"{link}\n\n"
        "Se você não pediu isso, ignore este e-mail: sua senha continua a mesma."
    )
    send_mail(
        subject="Nova senha do painel - Laje do Modesto",
        message=com_assinatura(mensagem),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[usuario.email],
        fail_silently=False,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AdminEsqueciSenhaThrottle])
def admin_esqueci_senha(request):
    dados = request.data if isinstance(request.data, dict) else {}
    email = str(dados.get("email") or "").strip()

    if not email:
        return erro("Informe o e-mail.")

    resposta = Response({"mensagem": MENSAGEM_PEDIDO})

    usuario = get_user_model().objects.filter(email__iexact=email, is_staff=True).first()
    if usuario is None or not conta_de_admin_ativa(usuario):
        return resposta

    limite = timezone.now() - timedelta(minutes=INTERVALO_MINIMO_MINUTOS)
    if ReinicioSenha.objects.filter(user=usuario, criado_em__gt=limite).exists():
        return resposta

    try:
        with transaction.atomic():
            token = criar_reinicio(usuario)
            _enviar_link(usuario, token)
    except Exception:
        # Falha de e-mail não pode mudar a resposta (revelaria a conta).
        logger.exception("Falha ao enviar o e-mail de nova senha do administrador.")

    return resposta


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AdminRedefinirSenhaThrottle])
@transaction.atomic
def admin_redefinir_senha(request):
    dados = request.data if isinstance(request.data, dict) else {}
    token = str(dados.get("token") or "").strip()
    senha = str(dados.get("senha") or "")

    if not token or not senha:
        return erro("O link e a nova senha são obrigatórios.")

    pedido = ReinicioSenha.objects.select_for_update().select_related("user").filter(
        token_hash=gerar_hash(token),
        usado_em__isnull=True,
        expira_em__gt=timezone.now(),
    ).first()

    if pedido is None or not conta_de_admin_ativa(pedido.user):
        return erro(MENSAGEM_LINK_INVALIDO)

    usuario = pedido.user

    try:
        validate_password(senha, user=usuario)
    except ValidationError as problema:
        # O link continua valendo para tentar outra senha
        return erro(" ".join(problema.messages))

    usuario.set_password(senha)
    usuario.save(update_fields=["password"])

    # Quem estava no painel com a senha antiga (inclusive um invasor) sai.
    Token.objects.filter(user=usuario).delete()
    encerrar_tudo(usuario)
    CodigoAcessoAdmin.objects.filter(user=usuario, usado_em__isnull=True).delete()

    pedido.usado_em = timezone.now()
    pedido.save(update_fields=["usado_em"])
    ReinicioSenha.objects.filter(user=usuario, usado_em__isnull=True).delete()

    registrar(
        Registro.SENHA_ADMIN_REDEFINIDA,
        "Senha do painel redefinida pelo link enviado por e-mail.",
        usuario=usuario,
        objeto=usuario.get_username(),
        dados={"ip": ip_do_pedido(request)},
    )

    return Response({"mensagem": "Senha alterada. Agora você já pode entrar."})
