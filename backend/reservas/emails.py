"""
E-mails enviados ao cliente sobre a reserva.

Os e-mails saem só DEPOIS que a mudança foi gravada no banco
(transaction.on_commit): assim ninguém recebe "reserva confirmada" de uma
operação que acabou sendo desfeita. Se o envio falhar, a reserva continua
valendo; a falha só fica registrada no log.
"""
import logging
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from configuracao_laje.contato import com_assinatura

logger = logging.getLogger(__name__)


def _reais(valor):
    texto = f"{Decimal(valor):,.2f}"
    # 1,140.00 -> 1.140,00
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _detalhes(reserva):
    taxa = Decimal(getattr(reserva, "valor_taxa_servico", 0) or 0)
    inclui = f" (inclui taxa de serviço de {_reais(taxa)})" if taxa > 0 else ""
    return (
        f"Código da reserva: {reserva.codigo_reserva}\n"
        f"Data: {reserva.data_reserva.strftime('%d/%m/%Y')}\n"
        f"Horário: {reserva.hora_inicio.strftime('%H:%M')} às "
        f"{reserva.hora_fim.strftime('%H:%M')}\n"
        f"Valor total: {_reais(reserva.valor_total)}{inclui}\n"
    )


def _enviar(reserva, assunto, mensagem):
    destino = reserva.cliente.email

    if not destino:
        return

    try:
        send_mail(
            subject=assunto,
            message=com_assinatura(mensagem),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[destino],
            fail_silently=False,
        )
    except Exception:
        logger.exception(
            "Falha ao enviar e-mail da reserva %s.", reserva.codigo_reserva
        )


def _link_minha_conta():
    return f"{settings.FRONTEND_URL.rstrip('/')}/minha-conta.html"


def enviar_reserva_confirmada(reserva):
    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"

    mensagem = (
        f"Olá, {nome}!\n\n"
        "Sua reserva na Laje do Modesto está confirmada.\n\n"
        f"{_detalhes(reserva)}\n"
        "Você pode ver, alterar ou cancelar a reserva em Minha conta:\n"
        f"{_link_minha_conta()}\n\n"
        "Guarde este e-mail. Até breve!"
    )

    _enviar(reserva, "Reserva confirmada - Laje do Modesto", mensagem)


def enviar_pagamento_devolvido(reserva):
    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"

    mensagem = (
        f"Olá, {nome}!\n\n"
        "Recebemos seu pagamento depois do prazo de 30 minutos e, nesse "
        "meio-tempo, a data foi reservada por outra pessoa. Por isso a "
        "reserva abaixo foi cancelada e o valor pago "
        f"({_reais(reserva.valor_reembolso or reserva.valor_total)}) foi "
        "devolvido integralmente pelo Mercado Pago.\n\n"
        f"{_detalhes(reserva)}\n"
        "O prazo para o valor aparecer depende do meio de pagamento usado. "
        "Você pode escolher outra data em nosso site.\n"
    )

    _enviar(reserva, "Pagamento devolvido - Laje do Modesto", mensagem)


def agendar_reserva_confirmada(reserva):
    """Envia o e-mail de confirmação quando a transação terminar."""
    transaction.on_commit(lambda: enviar_reserva_confirmada(reserva))


def agendar_pagamento_devolvido(reserva):
    transaction.on_commit(lambda: enviar_pagamento_devolvido(reserva))


def enviar_alteracao_decidida(reserva, aprovada, diferenca):
    """
    `diferenca` é a diferença do pedido (positiva: o cliente pagou a mais;
    negativa: o cliente tem valor a receber).
    """
    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"
    diferenca = Decimal(diferenca)

    # A devolução vem depois dos dados da reserva, para que o
    # "ficou assim:" seja seguido direto pelos dados.
    devolucao = ""
    if aprovada:
        texto = "Seu pedido de alteração foi APROVADO. A reserva ficou assim:"
        if diferenca < 0:
            devolucao = (
                f"A diferença de {_reais(-diferenca)} será devolvida "
                "pelo mesmo meio de pagamento.\n\n"
            )
        assunto = "Alteração aprovada - Laje do Modesto"
    else:
        texto = (
            "Seu pedido de alteração não pôde ser aceito. A reserva "
            "continua como estava:"
        )
        if diferenca > 0:
            devolucao = (
                f"A diferença que você pagou ({_reais(diferenca)}) "
                "foi devolvida pelo Mercado Pago.\n\n"
            )
        assunto = "Alteração não aprovada - Laje do Modesto"

    mensagem = (
        f"Olá, {nome}!\n\n{texto}\n\n{_detalhes(reserva)}\n"
        f"{devolucao}"
        f"Veja os detalhes em Minha conta:\n{_link_minha_conta()}\n"
    )

    _enviar(reserva, assunto, mensagem)


def agendar_alteracao_decidida(reserva, aprovada, diferenca):
    transaction.on_commit(
        lambda: enviar_alteracao_decidida(reserva, aprovada, diferenca)
    )


def enviar_reserva_cancelada_pelo_admin(reserva, devolvido, manual):
    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"
    texto = "Sua reserva foi CANCELADA pela Laje do Modesto."

    if Decimal(devolvido) > 0:
        texto += (
            f"\n\nO valor de {_reais(devolvido)} será devolvido pelo "
            "mesmo meio de pagamento."
        )
    if Decimal(manual) > 0:
        texto += (
            f"\n\nO valor de {_reais(manual)} (pago diretamente) será "
            "devolvido por nós; entraremos em contato."
        )

    mensagem = (
        f"Olá, {nome}!\n\n{texto}\n\n{_detalhes(reserva)}\n"
        "Em caso de dúvida, responda este e-mail.\n"
    )
    _enviar(reserva, "Reserva cancelada - Laje do Modesto", mensagem)


def agendar_reserva_cancelada_pelo_admin(reserva, devolvido, manual):
    transaction.on_commit(
        lambda: enviar_reserva_cancelada_pelo_admin(reserva, devolvido, manual)
    )


def enviar_reserva_alterada_pelo_admin(reserva):
    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"
    mensagem = (
        f"Olá, {nome}!\n\nA data ou o horário da sua reserva foi alterado, "
        "como combinado com a Laje do Modesto. O valor não mudou. "
        f"A reserva ficou assim:\n\n{_detalhes(reserva)}\n"
        f"Veja os detalhes em Minha conta:\n{_link_minha_conta()}\n"
    )
    _enviar(reserva, "Reserva alterada - Laje do Modesto", mensagem)


def agendar_reserva_alterada_pelo_admin(reserva):
    transaction.on_commit(lambda: enviar_reserva_alterada_pelo_admin(reserva))


# ---------------------------------------------------------------------------
# Aviso para a equipe: nova reserva confirmada
# ---------------------------------------------------------------------------

def _admins_para_avisar(exceto_id=None):
    from django.contrib.auth import get_user_model

    usuarios = get_user_model().objects.filter(
        is_staff=True, is_active=True
    ).exclude(email="")

    if exceto_id is not None:
        usuarios = usuarios.exclude(pk=exceto_id)

    # Quem ainda não criou a senha (convite pendente) não recebe
    return [u for u in usuarios if u.has_usable_password()]


def enviar_aviso_admins_nova_reserva(reserva, exceto_id=None):
    cliente = reserva.cliente
    painel = f"{settings.FRONTEND_URL.rstrip('/')}/admin.html"
    data = reserva.data_reserva.strftime("%d/%m/%Y")

    mensagem = (
        "Nova reserva confirmada na Laje do Modesto.\n\n"
        f"{_detalhes(reserva)}"
        f"Convidados: {reserva.quantidade_convidados}\n\n"
        f"Cliente: {cliente.nome}\n"
        f"Telefone: {cliente.telefone or '-'}\n"
        f"E-mail: {cliente.email or '-'}\n\n"
        f"Ver no painel: {painel}"
    )

    for admin in _admins_para_avisar(exceto_id):
        try:
            send_mail(
                subject=f"Nova reserva: {data} ({reserva.codigo_reserva})",
                message=mensagem,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[admin.email],
                fail_silently=False,
            )
        except Exception:
            logger.exception(
                "Falha ao avisar %s da reserva %s.",
                admin.get_username(), reserva.codigo_reserva,
            )


def agendar_aviso_admins_nova_reserva(reserva, exceto=None):
    """Avisa a equipe quando a transação terminar (quem criou não recebe)."""
    exceto_id = getattr(exceto, "pk", None)
    transaction.on_commit(
        lambda: enviar_aviso_admins_nova_reserva(reserva, exceto_id)
    )
