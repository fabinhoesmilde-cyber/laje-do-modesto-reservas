"""
Regras de pagamento ligadas à criação da reserva.

Fica separado da view para a view continuar legível e para os testes
poderem usar estas funções diretamente.
"""
from django.conf import settings
from django.core import signing
from django.utils import timezone

from .models import Reserva, StatusReserva
from .regras import STATUS_AGUARDANDO_PAGAMENTO, STATUS_EXPIRADA

# A chave de acompanhamento deixa o cliente ver a situação do pagamento
# depois de voltar do Mercado Pago, sem precisar digitar CPF. Ela é assinada
# com a SECRET_KEY: não dá para inventar uma chave de outra reserva.
_SAL_ACOMPANHAMENTO = "reservas.pagamento.acompanhamento"
VALIDADE_ACOMPANHAMENTO_SEGUNDOS = 7 * 24 * 60 * 60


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
        "acompanhamento": chave_de_acompanhamento(reserva),
    }


def chave_de_acompanhamento(reserva):
    return signing.dumps(reserva.codigo_reserva, salt=_SAL_ACOMPANHAMENTO)


def reserva_da_chave(chave):
    """Reserva da chave de acompanhamento, ou None se a chave não valer."""
    if not isinstance(chave, str) or not chave or len(chave) > 200:
        return None

    try:
        codigo = signing.loads(
            chave,
            salt=_SAL_ACOMPANHAMENTO,
            max_age=VALIDADE_ACOMPANHAMENTO_SEGUNDOS,
        )
    except signing.BadSignature:
        return None

    return Reserva.objects.filter(codigo_reserva=codigo).first()


def expirar_vencidas(agora=None):
    """
    Marca como EXPIRADA toda reserva que aguardava pagamento e cujo prazo
    já passou. Devolve quantas foram marcadas.

    A agenda já ignora essas reservas mesmo antes desta marcação; isto só
    deixa a situação certa para o cliente e para o administrador. Se o
    pagamento ainda for aprovado depois, o aviso do Mercado Pago cuida
    disso (confirma, ou devolve o dinheiro se o dia foi ocupado).
    """
    agora = agora or timezone.now()
    expirada = StatusReserva.objects.filter(nome=STATUS_EXPIRADA).first()

    from .alteracao import expirar_pedidos_vencidos
    expirar_pedidos_vencidos(agora)

    if expirada is None:
        return 0

    from django.db import transaction

    from historico.models import Registro
    from historico.registro import registrar

    with transaction.atomic():
        vencidas = list(
            Reserva.objects.select_for_update().filter(
                status__nome=STATUS_AGUARDANDO_PAGAMENTO,
                expira_em__lte=agora,
            )
        )

        for reserva in vencidas:
            reserva.status = expirada
            reserva.save(update_fields=["status"])
            registrar(
                Registro.RESERVA_EXPIRADA,
                "Prazo para pagar terminou sem pagamento aprovado. "
                "Reserva expirada e data liberada.",
                reserva=reserva,
            )

    return len(vencidas)


# --------------------------------------------------------------------------
# Cupom
# --------------------------------------------------------------------------

def _reservas_que_gastam_o_cupom(cupom, agora):
    """
    Reservas com o cupom que já gastaram um uso ou que ainda podem gastar:
    tudo, menos as expiradas e as que aguardam pagamento com o prazo vencido.
    """
    return Reserva.objects.filter(cupom=cupom).exclude(
        status__nome=STATUS_EXPIRADA
    ).exclude(
        status__nome=STATUS_AGUARDANDO_PAGAMENTO, expira_em__lte=agora
    )


def erro_de_uso_do_cupom(cupom, cliente=None):
    """
    Mensagem de erro, ou None se o cupom ainda pode ser usado.

    Com o pagamento online, o uso só é contado quando o pagamento é
    aprovado. Por isso as reservas que aguardam pagamento dentro do prazo
    também ocupam uma vaga: sem isso, várias pessoas passariam pelo mesmo
    último uso antes de a primeira pagar. Cada cliente usa um cupom uma vez.
    """
    agora = timezone.now()

    if not cupom.pode_ser_utilizado():
        return (
            "Este cupom está inativo, fora da validade "
            "ou atingiu o limite de utilizações."
        )

    aguardando = _reservas_que_gastam_o_cupom(cupom, agora).filter(
        status__nome=STATUS_AGUARDANDO_PAGAMENTO
    ).count()

    if cupom.uso_atual + aguardando >= cupom.uso_maximo:
        return (
            "Este cupom atingiu o limite de utilizações. Se alguém deixar "
            "de pagar a reserva, ele pode voltar a ficar disponível."
        )

    if cliente is not None and _reservas_que_gastam_o_cupom(
        cupom, agora
    ).filter(cliente=cliente).exists():
        return "Você já usou este cupom em outra reserva."

    return None
