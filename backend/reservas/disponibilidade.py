from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from configuracao_laje.models import ConfiguracaoReserva
from dias_bloqueados.models import DiaBloqueado

from .models import PedidoAlteracao, Reserva


def travar_agenda():
    """
    Trava a agenda até o fim da transação atual.

    Duas pessoas reservando ao mesmo tempo passariam juntas pela checagem
    de conflito. Com esta trava, a segunda espera a primeira terminar e só
    então confere o horário. Deve ser chamada dentro de transaction.atomic.

    No PostgreSQL e no MySQL a trava funciona de verdade. No SQLite
    (usado só em desenvolvimento) o Django simplesmente a ignora.
    """
    ConfiguracaoReserva.objects.select_for_update().filter(pk=1).first()


def reservas_que_ocupam_a_agenda(agora=None):
    """
    Reservas que de fato seguram o dia da Laje.

    Não seguram o dia:
    - CANCELADA;
    - EXPIRADA (o cliente não pagou a tempo);
    - AGUARDANDO_PAGAMENTO cujo prazo de pagamento já venceu (mesmo que o
      sistema ainda não tenha marcado como EXPIRADA).

    Uma reserva aguardando pagamento dentro do prazo segura o dia, para
    ninguém reservar a mesma data enquanto o cliente paga.
    """
    agora = agora or timezone.now()

    return Reserva.objects.exclude(
        status__nome__in=["CANCELADA", "EXPIRADA"]
    ).exclude(
        Q(status__nome="AGUARDANDO_PAGAMENTO") & Q(expira_em__lte=agora)
    )


def pedidos_que_seguram_datas(agora=None):
    """
    Pedidos de alteração em andamento seguram a NOVA data: aguardando o
    pagamento da diferença (dentro do prazo) ou aguardando o administrador.
    Assim ninguém reserva a data enquanto o pedido é decidido.
    """
    agora = agora or timezone.now()

    return PedidoAlteracao.objects.filter(
        Q(situacao=PedidoAlteracao.PENDENTE)
        | Q(
            situacao=PedidoAlteracao.AGUARDANDO_PAGAMENTO,
            expira_em__gt=agora,
        )
    )


def existe_conflito(inicio_dt, fim_dt, excluir_id=None):
    """
    Regra da Laje: só pode haver UMA reserva ativa por dia.

    Diz se já existe outra reserva, que não esteja cancelada, no dia em
    que a festa começa (inicio_dt). Não importa o horário: duas festas no
    mesmo dia não são permitidas.

    - Reservas CANCELADA, EXPIRADA ou com o prazo de pagamento vencido
      não ocupam o dia.
    - excluir_id permite ignorar uma reserva (útil ao alterar a própria).
    - Uma festa da noite que termina de madrugada (até as 05:00) pertence
      ao dia em que começou. A festa do dia seguinte começa às 08:00 ou
      depois, então as duas nunca se encontram.
    - fim_dt não é usado hoje; continua como parâmetro para que quem
      chama a função não precise mudar.
    """
    reservas = reservas_que_ocupam_a_agenda().filter(
        data_reserva=inicio_dt.date()
    )

    if excluir_id is not None:
        reservas = reservas.exclude(id=excluir_id)

    if reservas.exists():
        return True

    # Data pedida numa alteração em andamento (de outra reserva).
    pedidos = pedidos_que_seguram_datas().filter(
        nova_data=inicio_dt.date()
    )

    if excluir_id is not None:
        pedidos = pedidos.exclude(reserva_id=excluir_id)

    return pedidos.exists()


def existe_dia_bloqueado(inicio_dt, fim_dt):
    """Verifica se o intervalo da reserva toca alguma data bloqueada."""
    data_atual = inicio_dt.date()
    ultima_data = (fim_dt - timedelta(microseconds=1)).date()
    while data_atual <= ultima_data:
        if DiaBloqueado.objects.filter(data=data_atual).exists():
            return True
        data_atual += timedelta(days=1)
    return False