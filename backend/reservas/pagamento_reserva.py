"""
Regras de pagamento ligadas à criação da reserva.

Fica separado da view para a view continuar legível e para os testes
poderem usar estas funções diretamente.
"""
from django.conf import settings
from django.utils import timezone

from .models import Reserva
from .regras import STATUS_AGUARDANDO_PAGAMENTO


def pagamento_online_ativo():
    """True quando a reserva deve passar pelo Mercado Pago."""
    return bool(getattr(settings, "PAGAMENTO_ONLINE_ATIVO", False))


def pendente_valida_do_cliente(cliente):
    """
    Reserva do cliente que ainda aguarda pagamento DENTRO do prazo
    (ou None). Serve para não deixar uma pessoa prender vários dias
    sem pagar.
    """
    if cliente is None:
        return None

    return Reserva.objects.filter(
        cliente=cliente,
        status__nome=STATUS_AGUARDANDO_PAGAMENTO,
        expira_em__gt=timezone.now(),
    ).order_by("-criado_em").first()


def dados_de_pagamento(reserva):
    """Parte da resposta da API que diz como e até quando pagar."""
    if reserva.status.nome != STATUS_AGUARDANDO_PAGAMENTO:
        return {"necessario": False}

    return {
        "necessario": True,
        "link": reserva.pagamento_link,
        "expira_em": reserva.expira_em,
    }
