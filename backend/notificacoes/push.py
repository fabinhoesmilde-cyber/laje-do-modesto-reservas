"""
Notificações no celular e no computador (Web Push, com chaves VAPID).

O texto que vai para o aparelho é genérico (aparece na tela bloqueada):
nada de nome, telefone ou valores do cliente. O detalhe fica no painel.

Sem as chaves no .env (VAPID_PUBLIC_KEY e VAPID_PRIVATE_KEY, geradas por
`python manage.py gerar_chaves_push`), nada é enviado: a central do
painel continua funcionando normalmente.

Falhas:
- 404/410: o aparelho cancelou a permissão ou o app foi removido -> a
  inscrição é apagada;
- outras: ficam no log; depois de MAX_FALHAS seguidas a inscrição sai.
"""
import json
import logging
import threading
from email.utils import parseaddr

from django.conf import settings
from django.db import connection
from django.db.models import F, Q
from django.utils import timezone

from .models import InscricaoPush, Notificacao

logger = logging.getLogger("notificacoes")

TITULO = "LAJE DO MODESTO"
MAX_FALHAS = 10
VALIDADE_SEGUNDOS = 24 * 60 * 60

TEXTOS = {
    Notificacao.NOVA_RESERVA: "Nova reserva recebida! Um cliente acabou de realizar uma reserva. Acesse o painel para conferir.",
    Notificacao.CANCELAMENTO: "Reserva cancelada. Acesse o painel para conferir.",
    Notificacao.ALTERACAO_PEDIDA: "Novo pedido de alteração de reserva. Acesse o painel para conferir.",
    Notificacao.RESERVA_ALTERADA: "Uma reserva foi alterada. Acesse o painel para conferir.",
    Notificacao.PAGAMENTO: "Atualização de pagamento. Acesse o painel para conferir.",
}
TEXTO_TESTE = "Tudo certo! As notificações da Laje estão ligadas neste aparelho."


def push_configurado():
    return bool(
        getattr(settings, "VAPID_PUBLIC_KEY", "")
        and getattr(settings, "VAPID_PRIVATE_KEY", "")
    )


def contato_vapid():
    contato = getattr(settings, "VAPID_CONTATO", "")
    if contato:
        return contato
    email = parseaddr(getattr(settings, "DEFAULT_FROM_EMAIL", ""))[1]
    if "@" in email:
        return f"mailto:{email}"
    return getattr(settings, "FRONTEND_URL", "https://localhost")


def conteudo(texto, codigo="", tag="laje"):
    url = "admin.html" + (f"?reserva={codigo}" if codigo else "")
    return json.dumps({"titulo": TITULO, "texto": texto, "url": url, "tag": tag})


def _falhou(inscricao):
    InscricaoPush.objects.filter(pk=inscricao.pk).update(
        falhas_seguidas=F("falhas_seguidas") + 1
    )
    InscricaoPush.objects.filter(
        pk=inscricao.pk, falhas_seguidas__gte=MAX_FALHAS
    ).delete()


def enviar_para(inscricao, dados):
    """Envia para um aparelho. True se o serviço de push aceitou."""
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={
                "endpoint": inscricao.endpoint,
                "keys": {"p256dh": inscricao.p256dh, "auth": inscricao.auth},
            },
            data=dados,
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": contato_vapid()},
            ttl=VALIDADE_SEGUNDOS,
            timeout=10,
            headers={"Urgency": "high"},
        )
    except WebPushException as erro:
        situacao = getattr(getattr(erro, "response", None), "status_code", None)
        if situacao in (404, 410):
            logger.info("Aparelho %s não aceita mais notificações; inscrição removida.", inscricao.pk)
            InscricaoPush.objects.filter(pk=inscricao.pk).delete()
        else:
            logger.warning("Falha no envio de notificação ao aparelho %s (HTTP %s).", inscricao.pk, situacao)
            _falhou(inscricao)
        return False
    except Exception:
        logger.exception("Falha no envio de notificação ao aparelho %s.", inscricao.pk)
        _falhou(inscricao)
        return False

    InscricaoPush.objects.filter(pk=inscricao.pk).update(
        ultimo_envio_em=timezone.now(), falhas_seguidas=0
    )
    return True


def inscricoes_ativas(usuario_ids):
    return InscricaoPush.objects.filter(
        Q(usuario__is_staff=True) | Q(usuario__is_superuser=True),
        usuario_id__in=usuario_ids,
        usuario__is_active=True,
    )


def enviar_push(usuario_ids, tipo, codigo=""):
    if not push_configurado():
        return 0
    dados = conteudo(TEXTOS.get(tipo, TEXTOS[Notificacao.PAGAMENTO]), codigo, f"laje-{tipo.lower()}")
    return sum(enviar_para(i, dados) for i in inscricoes_ativas(usuario_ids))


def agendar_push(usuario_ids, tipo, codigo=""):
    """Envia em segundo plano: quem fez a ação não espera os aparelhos."""
    if not push_configurado() or not usuario_ids:
        return
    if not getattr(settings, "PUSH_EM_SEGUNDO_PLANO", True):
        enviar_push(usuario_ids, tipo, codigo)
        return

    def tarefa():
        try:
            enviar_push(usuario_ids, tipo, codigo)
        except Exception:
            logger.exception("Falha ao enviar notificações.")
        finally:
            connection.close()

    threading.Thread(target=tarefa, name="laje-push").start()
