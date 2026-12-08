"""
Convite de avaliação depois da festa.

Roda dentro de tarefas_periodicas (a cada 5 minutos). Para cada reserva
CONFIRMADA cuja festa já acabou, o e-mail sai uma vez só, no dia seguinte
ao fim da festa a partir das 10h (ninguém recebe de madrugada). Reservas
que acabaram há mais tempo do que a janela de envio não recebem: assim, ao
publicar o sistema, as festas antigas não disparam e-mails de uma vez.
"""
import logging
import secrets
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from configuracao_laje.contato import com_assinatura
from reservas.models import Reserva
from users.servicos import gerar_hash

from .models import Avaliacao

logger = logging.getLogger(__name__)

HORA_DO_ENVIO = time(10, 0)
JANELA_DE_ENVIO_DIAS = 3
VALIDADE_DO_LINK_DIAS = 30


def fim_da_festa(reserva):
    """Data e hora do fim, contando festas que passam da meia-noite."""
    fuso = timezone.get_current_timezone()
    inicio = datetime.combine(reserva.data_reserva, reserva.hora_inicio)
    fim = datetime.combine(reserva.data_reserva, reserva.hora_fim)
    if fim <= inicio:
        fim += timedelta(days=1)
    return timezone.make_aware(fim, fuso)


def momento_do_envio(reserva):
    """10h do dia seguinte ao fim da festa."""
    dia = fim_da_festa(reserva).date() + timedelta(days=1)
    return timezone.make_aware(
        datetime.combine(dia, HORA_DO_ENVIO), timezone.get_current_timezone()
    )


def _mensagem(reserva, token):
    base = settings.FRONTEND_URL.rstrip("/")
    link = f"{base}/avaliar.html?token={token}"
    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"
    data = reserva.data_reserva.strftime("%d/%m/%Y")

    return (
        f"Olá, {nome}!\n\n"
        f"Obrigado por escolher a Laje do Modesto para a sua festa do dia {data}. "
        "Foi um prazer receber você e seus convidados.\n\n"
        "Conte pra gente como foi: leva menos de um minuto e ajuda muito a "
        "melhorar o espaço.\n\n"
        f"{link}\n\n"
        f"O link vale por {VALIDADE_DO_LINK_DIAS} dias. Se não quiser avaliar, "
        "é só ignorar este e-mail: não vamos enviar outro."
    )


def enviar_convite(reserva):
    """Cria o convite e envia o e-mail. Se o e-mail falhar, nada fica gravado
    e a próxima rodada tenta de novo (dentro da janela de envio)."""
    token = secrets.token_urlsafe(32)

    with transaction.atomic():
        Avaliacao.objects.create(
            reserva=reserva,
            token_hash=gerar_hash(token),
            expira_em=timezone.now() + timedelta(days=VALIDADE_DO_LINK_DIAS),
        )
        send_mail(
            subject="Como foi a sua festa? - Laje do Modesto",
            message=com_assinatura(_mensagem(reserva, token)),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[reserva.cliente.email],
            fail_silently=False,
        )


def enviar_convites_pendentes(agora=None):
    """Envia os convites que já estão no horário. Devolve quantos saíram."""
    if agora is None:
        agora = timezone.now()

    # Filtro largo pelo banco (datas); o horário exato é conferido abaixo
    hoje = timezone.localtime(agora).date()
    candidatas = (
        Reserva.objects.filter(
            status__nome="CONFIRMADA",
            avaliacao__isnull=True,
            data_reserva__lt=hoje,
            data_reserva__gte=hoje - timedelta(days=JANELA_DE_ENVIO_DIAS + 2),
        )
        .exclude(cliente__email="")
        .select_related("cliente")
    )

    enviados = 0
    for reserva in candidatas:
        envio = momento_do_envio(reserva)
        if not (envio <= agora < envio + timedelta(days=JANELA_DE_ENVIO_DIAS)):
            continue
        try:
            enviar_convite(reserva)
            enviados += 1
        except Exception:
            logger.exception(
                "Falha ao enviar o convite de avaliação da reserva %s.",
                reserva.codigo_reserva,
            )

    return enviados
