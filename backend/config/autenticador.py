"""
Aplicativo autenticador na entrada do painel.

Sem ele, o código da entrada e o "Esqueci a senha" vão para o mesmo e-mail:
quem tomar o e-mail toma o painel. Com ele ativo, a entrada pede a senha e o
código de 6 números do aplicativo do celular; o e-mail não basta.

Ativar (cada administrador, na tela Configurações > Acesso ao painel):
1. POST /api/painel/autenticador/iniciar/   {senha}  -> QR Code e segredo
2. POST /api/painel/autenticador/confirmar/ {codigo} -> ativo + 10 códigos de
   recuperação (mostrados uma vez só)

Sem o celular, cada código de recuperação entra uma vez. Sem o celular e sem
os códigos, o dono técnico desliga pela VPS:
    python manage.py desligar_autenticador USUARIO
"""
import hashlib
import logging
import secrets

import segno
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from config import totp
from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from configuracao_laje.contato import com_assinatura
from documentos.aceites import ip_do_pedido
from historico.models import Registro
from historico.registro import registrar
from users.cadastro import erro
from users.models import AutenticadorAdmin, CodigoRecuperacaoAdmin

logger = logging.getLogger(__name__)

QUANTIDADE_RECUPERACAO = 10
# Sem letras e números que se confundem (0/O, 1/I/L).
_ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class AutenticadorThrottle(UserRateThrottle):
    scope = "admin_autenticador"
    rate = "20/hour"


# --------------------------------------------------------------------------
# Regras (usadas também pela entrada no painel)
# --------------------------------------------------------------------------

def _hash(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def _normalizar_recuperacao(texto):
    return "".join(c for c in str(texto).upper() if c.isalnum())


def autenticador_ativo(usuario):
    return AutenticadorAdmin.objects.filter(
        user=usuario, ativado_em__isnull=False
    ).exists()


def conferir_codigo(usuario, digitado):
    """
    Confere o código do aplicativo ou um código de recuperação. Devolve
    "aplicativo", "recuperacao" ou None. Deve rodar numa transação.
    Um código do aplicativo já usado não vale de novo, e um de recuperação
    vale uma vez só.
    """
    digitado = str(digitado or "").strip()[:40]
    numeros = "".join(c for c in digitado if c.isdigit())

    autenticador = AutenticadorAdmin.objects.select_for_update().filter(
        user=usuario, ativado_em__isnull=False
    ).first()

    if autenticador is None:
        return None

    if len(numeros) == totp.DIGITOS and len(digitado.replace(" ", "")) == totp.DIGITOS:
        passo = totp.passo_do_codigo(autenticador.segredo, numeros)

        if passo is None or passo <= autenticador.ultimo_passo:
            return None

        autenticador.ultimo_passo = passo
        autenticador.save(update_fields=["ultimo_passo"])
        return "aplicativo"

    texto = _normalizar_recuperacao(digitado)

    if len(texto) != 10:
        return None

    usado = CodigoRecuperacaoAdmin.objects.select_for_update().filter(
        user=usuario, codigo_hash=_hash(texto), usado_em__isnull=True
    ).update(usado_em=timezone.now())

    return "recuperacao" if usado else None


def codigos_restantes(usuario):
    return CodigoRecuperacaoAdmin.objects.filter(
        user=usuario, usado_em__isnull=True
    ).count()


def _novos_codigos_de_recuperacao(usuario):
    """Troca todos os códigos de recuperação. Devolve os novos (texto)."""
    CodigoRecuperacaoAdmin.objects.filter(user=usuario).delete()
    codigos = []

    for _ in range(QUANTIDADE_RECUPERACAO):
        texto = "".join(secrets.choice(_ALFABETO) for _ in range(10))
        CodigoRecuperacaoAdmin.objects.create(user=usuario, codigo_hash=_hash(texto))
        codigos.append(f"{texto[:5]}-{texto[5:]}")

    return codigos


def avisar_por_email(usuario, assunto, texto):
    if not usuario.email:
        return

    try:
        send_mail(
            subject=f"{assunto} - Laje do Modesto",
            message=com_assinatura(
                f"Olá, {usuario.first_name or usuario.get_username()}!\n\n{texto}\n\n"
                "Se não foi você, entre no painel, troque a senha e encerre as "
                "outras sessões em Configurações > Acesso ao painel."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[usuario.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception("Falha ao enviar aviso do aplicativo autenticador.")


def _registrar(request, acao, texto):
    registrar(
        acao, texto,
        usuario=request.user,
        objeto=request.user.get_username(),
        dados={"ip": ip_do_pedido(request)},
    )


# --------------------------------------------------------------------------
# Rotas do painel (cada administrador cuida só do próprio)
# --------------------------------------------------------------------------

def _dados(request):
    return request.data if isinstance(request.data, dict) else {}


def _situacao(usuario):
    autenticador = AutenticadorAdmin.objects.filter(user=usuario).first()
    ativo = autenticador is not None and autenticador.ativado_em is not None
    return {
        "ativo": ativo,
        "ativado_em": autenticador.ativado_em if ativo else None,
        "codigos_restantes": codigos_restantes(usuario) if ativo else 0,
    }


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def situacao_autenticador(request):
    return Response(_situacao(request.user))


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@throttle_classes([AutenticadorThrottle])
def iniciar_autenticador(request):
    """Gera o segredo e o QR Code. Pede a senha: quem pegou uma sessão
    aberta não consegue prender o dono com um aplicativo dele."""
    usuario = request.user

    # 400, e não 401: o painel trata 401 como sessão encerrada
    if not usuario.check_password(str(_dados(request).get("senha") or "")):
        return erro("Senha incorreta.")

    if autenticador_ativo(usuario):
        return erro("O aplicativo autenticador já está ativo.")

    segredo = totp.novo_segredo()
    AutenticadorAdmin.objects.update_or_create(
        user=usuario,
        defaults={"segredo": segredo, "ativado_em": None, "ultimo_passo": 0},
    )
    endereco = totp.endereco_para_o_aplicativo(segredo, usuario.get_username())

    return Response({
        "segredo": segredo,
        "endereco": endereco,
        "qr_code": segno.make(endereco, error="m").svg_data_uri(scale=5, border=2),
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@throttle_classes([AutenticadorThrottle])
@transaction.atomic
def confirmar_autenticador(request):
    usuario = request.user
    digitado = "".join(c for c in str(_dados(request).get("codigo") or "") if c.isdigit())

    autenticador = AutenticadorAdmin.objects.select_for_update().filter(
        user=usuario, ativado_em__isnull=True
    ).first()

    if autenticador is None:
        return erro("Comece de novo: leia o QR Code com o aplicativo.")

    passo = totp.passo_do_codigo(autenticador.segredo, digitado)

    if passo is None:
        return erro(
            "Código incorreto. Confira se o relógio do celular está certo "
            "e digite o código que aparece agora no aplicativo."
        )

    autenticador.ativado_em = timezone.now()
    autenticador.ultimo_passo = passo
    autenticador.save(update_fields=["ativado_em", "ultimo_passo"])
    codigos = _novos_codigos_de_recuperacao(usuario)

    _registrar(request, Registro.AUTENTICADOR_ATIVADO,
               "Aplicativo autenticador ativado na entrada do painel.")
    transaction.on_commit(lambda: avisar_por_email(
        usuario, "Aplicativo autenticador ativado",
        "O aplicativo autenticador foi ativado na sua entrada do painel. "
        "A partir de agora, além da senha, o painel pede o código do aplicativo.",
    ))

    return Response({
        **_situacao(usuario),
        "codigos_de_recuperacao": codigos,
        "mensagem": "Aplicativo autenticador ativado.",
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@throttle_classes([AutenticadorThrottle])
@transaction.atomic
def novos_codigos_de_recuperacao(request):
    usuario = request.user

    if conferir_codigo(usuario, _dados(request).get("codigo")) != "aplicativo":
        return erro("Código do aplicativo incorreto.")

    return Response({
        **_situacao(usuario),
        "codigos_de_recuperacao": _novos_codigos_de_recuperacao(usuario),
        "mensagem": "Códigos novos gerados. Os anteriores não valem mais.",
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@throttle_classes([AutenticadorThrottle])
@transaction.atomic
def desativar_autenticador(request):
    usuario = request.user
    dados = _dados(request)

    if not usuario.check_password(str(dados.get("senha") or "")):
        return erro("Senha incorreta.")

    if conferir_codigo(usuario, dados.get("codigo")) is None:
        return erro("Código do aplicativo (ou de recuperação) incorreto.")

    AutenticadorAdmin.objects.filter(user=usuario).delete()
    CodigoRecuperacaoAdmin.objects.filter(user=usuario).delete()

    _registrar(request, Registro.AUTENTICADOR_DESATIVADO,
               "Aplicativo autenticador desativado. A entrada volta a usar o código por e-mail.")
    transaction.on_commit(lambda: avisar_por_email(
        usuario, "Aplicativo autenticador desativado",
        "O aplicativo autenticador foi desativado na sua entrada do painel. "
        "O código de entrada volta a ir por e-mail.",
    ))

    return Response({**_situacao(usuario), "mensagem": "Aplicativo autenticador desativado."})
