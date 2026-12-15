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
from django.core.mail import EmailMessage, send_mail
from django.db import transaction
from django.utils import timezone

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


def _regra_de_cancelamento(reserva):
    """Resumo da regra desta reserva, para o e-mail de confirmação (só v2)."""
    from .regras import POLITICA_V2, faixas_para_mostrar, materiais_da_reserva

    if getattr(reserva, "politica_cancelamento", "") != POLITICA_V2:
        return ""

    linhas = [
        f"- {faixa['texto']}: multa de {faixa['percentual']}%"
        for faixa in faixas_para_mostrar()
    ]
    materiais = materiais_da_reserva(reserva)
    return (
        "Cancelamento desta reserva:\n"
        "- Até 7 dias depois da contratação: sem multa, com devolução de tudo "
        "(art. 49 do Código de Defesa do Consumidor).\n"
        "Depois desse prazo:\n" + "\n".join(linhas) + "\n"
        "A multa não é cobrada sobre a taxa de serviço nem sobre os materiais "
        "de limpeza e higiene. Quando há multa, a taxa de serviço não é "
        "devolvida"
        + (
            f"; os materiais ({_reais(materiais)}) são sempre devolvidos."
            if materiais > 0 else "."
        )
        + "\n\n"
    )


def _enviar(reserva, assunto, mensagem, anexos=None):
    """Envia ao cliente. Devolve True se o e-mail saiu."""
    destino = reserva.cliente.email

    if not destino:
        return False

    try:
        email = EmailMessage(
            subject=assunto,
            body=com_assinatura(mensagem),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[destino],
        )
        for nome, conteudo, tipo in anexos or []:
            email.attach(nome, conteudo, tipo)
        email.send(fail_silently=False)
        return True
    except Exception:
        logger.exception(
            "Falha ao enviar e-mail da reserva %s.", reserva.codigo_reserva
        )
        return False


def _reservar_envio(reserva, campo):
    """
    Marca na reserva que o e-mail vai sair, e só devolve True para quem
    marcou primeiro. Assim, mesmo que a confirmação ou o cancelamento
    passem duas vezes por aqui (aviso do Mercado Pago e conferência
    periódica ao mesmo tempo, por exemplo), o e-mail sai uma vez só.
    Reservas de exemplo (sem banco) sempre enviam.
    """
    if getattr(reserva, "pk", None) is None:
        return True
    from .models import Reserva

    marcadas = Reserva.objects.filter(
        pk=reserva.pk, **{f"{campo}__isnull": True}
    ).update(**{campo: timezone.now()})
    return marcadas == 1


def _liberar_envio(reserva, campo):
    """O envio falhou: desfaz a marca, para um próximo envio poder sair."""
    if getattr(reserva, "pk", None) is None:
        return
    from .models import Reserva

    Reserva.objects.filter(pk=reserva.pk).update(**{campo: None})


def _link_minha_conta():
    return f"{settings.FRONTEND_URL.rstrip('/')}/minha-conta.html"


def _anexo_comprovante(reserva, dados_comprovante=None):
    """Comprovante em PDF; se não der para gerar, o e-mail sai sem ele."""
    from . import comprovante

    try:
        if dados_comprovante is None:
            nome, pdf = comprovante.comprovante_da_reserva(reserva)
        else:
            nome = comprovante.nome_do_arquivo(dados_comprovante["codigo"])
            pdf = comprovante.gerar_pdf(dados_comprovante)
        return [(nome, pdf, "application/pdf")]
    except Exception:
        logger.exception(
            "Falha ao gerar o comprovante da reserva %s.", reserva.codigo_reserva
        )
        return []


def enviar_reserva_confirmada(reserva, dados_comprovante=None):
    """
    E-mail de confirmação com o comprovante em PDF. Sai uma vez por
    reserva (campo comprovante_enviado_em).
    """
    if not _reservar_envio(reserva, "comprovante_enviado_em"):
        return

    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"
    anexos = _anexo_comprovante(reserva, dados_comprovante)
    comprovante = (
        "O comprovante da reserva está anexado a este e-mail (PDF).\n\n"
        if anexos else ""
    )

    mensagem = (
        f"Olá, {nome}!\n\n"
        "Sua reserva na Laje do Modesto está confirmada.\n\n"
        f"{_detalhes(reserva)}\n"
        f"{comprovante}"
        f"{_regra_de_cancelamento(reserva)}"
        "Você pode ver, alterar ou cancelar a reserva em Minha conta:\n"
        f"{_link_minha_conta()}\n\n"
        "Guarde este e-mail. Até breve!"
    )

    if not _enviar(reserva, "Reserva confirmada - Laje do Modesto", mensagem, anexos):
        _liberar_envio(reserva, "comprovante_enviado_em")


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
    if not _reservar_envio(reserva, "email_cancelamento_enviado_em"):
        return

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
    if not _enviar(reserva, "Reserva cancelada - Laje do Modesto", mensagem):
        _liberar_envio(reserva, "email_cancelamento_enviado_em")


def agendar_reserva_cancelada_pelo_admin(reserva, devolvido, manual):
    transaction.on_commit(
        lambda: enviar_reserva_cancelada_pelo_admin(reserva, devolvido, manual)
    )


def _valor_pago(reserva):
    if getattr(reserva, "pk", None) is None:
        return Decimal(getattr(reserva, "valor_pago_exemplo", 0) or 0)
    from .comprovante import valor_recebido

    return valor_recebido(reserva)


def enviar_reserva_cancelada_pelo_cliente(reserva, devolucao, motivo):
    """
    Confirmação do cancelamento feito pelo cliente. Só é chamada quando a
    reserva JÁ ESTÁ cancelada: no prazo grátis, na hora; com taxa, quando
    o administrador aprova (o pedido em si não gera este e-mail).

    devolucao: {"automatico": Decimal, "manual": Decimal}, como devolvido
    por reservas.acoes.devolver_ao_cliente.
    motivo: "arrependimento", "prazo" ou "aprovado".
    """
    if not _reservar_envio(reserva, "email_cancelamento_enviado_em"):
        return

    nome = (reserva.cliente.nome or "").split(" ")[0] or "cliente"
    pago = _valor_pago(reserva)
    retido = Decimal(reserva.taxa_cancelamento or 0)
    automatico = Decimal(devolucao.get("automatico") or 0)
    manual = Decimal(devolucao.get("manual") or 0)

    if motivo == "arrependimento":
        regra = (
            "O cancelamento foi feito no prazo de arrependimento (até 7 dias "
            "da contratação, art. 49 do Código de Defesa do Consumidor), "
            "sem nenhuma taxa."
        )
    elif motivo == "prazo":
        regra = (
            "O cancelamento foi feito com mais de 7 dias de antecedência, "
            "sem nenhuma taxa."
        )
    elif getattr(reserva, "politica_cancelamento", "") == "v2":
        servico = min(Decimal(reserva.valor_taxa_servico or 0), retido)
        regra = (
            "Seu pedido de cancelamento foi aprovado. Como informado no "
            f"pedido, a multa foi de {reserva.percentual_multa}% "
            f"({_reais(retido - servico)}), pelos dias que faltavam para o "
            "evento"
            + (
                f", e a taxa de serviço ({_reais(servico)}) ficou retida."
                if servico > 0 else "."
            )
        )
    else:
        regra = (
            "Seu pedido de cancelamento foi aprovado. Como faltavam menos de "
            "7 dias para o evento, ficaram retidos a taxa de serviço e a "
            "multa de 20% sobre o restante, como informado no pedido."
        )

    valores = []
    if pago > 0:
        valores.append(f"Valor pago: {_reais(pago)}")
    if retido > 0:
        valores.append(f"Valor retido (taxa de serviço e multa): {_reais(retido)}")
    if automatico > 0:
        valores.append(
            f"Devolução de {_reais(automatico)} pelo Mercado Pago, no mesmo "
            "meio de pagamento. O prazo para aparecer depende do meio usado "
            "(no cartão, pode levar até a próxima fatura)."
        )
    if manual > 0:
        valores.append(
            f"Devolução de {_reais(manual)} feita diretamente pela Laje do "
            "Modesto (valor pago fora do site). Entraremos em contato."
        )
    if automatico <= 0 and manual <= 0:
        valores.append("Não há valor a devolver.")

    mensagem = (
        f"Olá, {nome}!\n\n"
        "Sua reserva na Laje do Modesto foi CANCELADA.\n\n"
        f"{regra}\n\n"
        f"{_detalhes(reserva)}\n"
        + "\n".join(valores)
        + "\n\nEm caso de dúvida, responda este e-mail.\n"
    )

    if not _enviar(reserva, "Cancelamento confirmado - Laje do Modesto", mensagem):
        _liberar_envio(reserva, "email_cancelamento_enviado_em")


def agendar_reserva_cancelada_pelo_cliente(reserva, devolucao, motivo):
    transaction.on_commit(
        lambda: enviar_reserva_cancelada_pelo_cliente(reserva, devolucao, motivo)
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

    # Central de notificações do painel + aviso no celular
    from notificacoes.gerar import notificar_nova_reserva

    notificar_nova_reserva(reserva, exceto=exceto_id)
