"""
Ações sobre uma reserva que já foi localizada e conferida (de quem é).
Quem chama decide como achar a reserva; aqui ficam só as regras:
cancelamento com taxa e devolução do dinheiro. A alteração fica em
alteracao.py.
"""
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from pagamentos import mercadopago, reembolso

from .models import StatusReserva
from .regras import POLITICA_V2, calcular_cancelamento_da_reserva, festa_ja_comecou


class ErroDeRegra(Exception):
    """Pedido recusado por uma regra de negócio (vira resposta de erro)."""

    def __init__(self, mensagem, codigo=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.codigo = codigo


def devolver_ao_cliente(reserva, valor, referencia):
    """
    Devolve pelo Mercado Pago o que foi pago online. O que não foi pago
    online (reserva feita pelo administrador, por exemplo) fica em
    "manual" e é anotado na observação da reserva.
    """
    try:
        resultado = reembolso.devolver(reserva, valor, referencia)
    except mercadopago.MercadoPagoNaoConfigurado:
        raise ErroDeRegra(
            'A devolução pelo Mercado Pago está indisponível no momento. '
            'Tente novamente mais tarde.',
            503,
        )
    except mercadopago.MercadoPagoErro:
        raise ErroDeRegra(
            'Não foi possível fazer a devolução pelo Mercado Pago agora. '
            'Nada foi alterado; tente novamente em instantes.',
            502,
        )

    if resultado['manual'] > 0:
        reserva.devolucao_manual_pendente = (
            Decimal(reserva.devolucao_manual_pendente or 0)
            + resultado['manual']
        )
        texto = (
            f'Devolver manualmente R$ {resultado["manual"]} '
            '(valor não pago pelo Mercado Pago).'
        )
        reserva.observacao = (
            f'{reserva.observacao}\n{texto}' if reserva.observacao else texto
        )

    return resultado


def texto_da_devolucao(resultado):
    from historico.registro import dinheiro

    partes = []
    if resultado['automatico'] > 0:
        partes.append(
            f"{dinheiro(resultado['automatico'])} devolvidos pelo Mercado Pago"
        )
    if resultado['manual'] > 0:
        partes.append(f"{dinheiro(resultado['manual'])} a devolver manualmente")
    if not partes:
        return "Nada a devolver."
    return "Devolução: " + "; ".join(partes) + "."


def resumo_devolucao(resultado):
    return {
        'devolvido_automaticamente': str(resultado['automatico']),
        'devolver_manualmente': str(resultado['manual']),
    }


def _conferir_valor_visto(calculo, taxa_vista):
    """
    O site manda o valor retido que mostrou ao cliente. Se a conta mudou
    nesse meio-tempo (virou o dia e a multa subiu de faixa), nada é feito e
    o cliente vê o valor novo antes de decidir.
    """
    if taxa_vista is None:
        return
    try:
        vista = Decimal(str(taxa_vista))
        mudou = not vista.is_finite() or vista != calculo['taxa']
    except InvalidOperation:
        mudou = True
    if mudou:
        raise ErroDeRegra(
            'O valor do cancelamento mudou desde que você abriu a página. '
            'Confira o novo valor e confirme de novo.',
            409,
        )


def cancelar_reserva(reserva, usuario=None, taxa_vista=None):
    if reserva.status.nome != 'CONFIRMADA':
        raise ErroDeRegra(
            'Não é possível solicitar o cancelamento. '
            'Somente reservas confirmadas podem ser canceladas.'
        )

    if reserva.data_reserva < timezone.localdate():
        raise ErroDeRegra(
            'Não é possível cancelar uma reserva de data passada.'
        )

    if festa_ja_comecou(reserva):
        raise ErroDeRegra(
            'Não é possível cancelar: a festa já começou.'
        )

    calculo = calcular_cancelamento_da_reserva(reserva)
    _conferir_valor_visto(calculo, taxa_vista)

    # Dentro do prazo grátis o cancelamento é automático.
    # Fora do prazo (com taxa), o administrador ainda precisa aprovar.
    if calculo['dentro_do_prazo']:
        nome_novo_status = 'CANCELADA'
    else:
        nome_novo_status = 'CANCELAMENTO_SOLICITADO'

    novo_status = StatusReserva.objects.filter(
        nome=nome_novo_status
    ).first()

    if not novo_status:
        raise ErroDeRegra(f'Status {nome_novo_status} não encontrado.', 500)

    devolucao = None

    # Dentro do prazo o dinheiro volta agora; fora do prazo, só quando o
    # administrador aprovar. A devolução vem antes de gravar: se o Mercado
    # Pago recusar, nada muda.
    if calculo['dentro_do_prazo']:
        devolucao = devolver_ao_cliente(
            reserva, calculo['reembolso'], f'cancelamento:{reserva.id}'
        )

    # Pedidos de alteração em andamento deixam de valer.
    from .alteracao import cancelar_pedidos_da_reserva
    cancelar_pedidos_da_reserva(reserva)

    reserva.status = novo_status
    reserva.taxa_cancelamento = calculo['taxa']
    reserva.valor_reembolso = calculo['reembolso']
    reserva.percentual_multa = calculo['percentual']

    if calculo['dentro_do_prazo']:
        reserva.cancelado_em = timezone.now()

    reserva.save()

    from historico.models import Registro
    from historico.registro import dinheiro, registrar

    if calculo['dentro_do_prazo']:
        registrar(
            Registro.RESERVA_CANCELADA,
            "Reserva cancelada pelo cliente, "
            + (
                "no prazo de arrependimento (até 7 dias da contratação, art. 49 do CDC), "
                if calculo['arrependimento'] else "dentro do prazo, "
            )
            + "sem taxa. " + texto_da_devolucao(devolucao),
            reserva=reserva, usuario=usuario,
        )
    else:
        registrar(
            Registro.CANCELAMENTO_PEDIDO,
            "Cliente pediu o cancelamento com "
            + (
                f"multa de {calculo['percentual']}% ({dinheiro(calculo['multa'])}) "
                f"e taxa de serviço de {dinheiro(calculo['taxa_servico_retida'])}, "
                f"total retido de "
                if calculo['politica'] == POLITICA_V2 else "taxa de "
            )
            + f"{dinheiro(calculo['taxa'])}; devolução prevista de "
            f"{dinheiro(calculo['reembolso'])}. Aguardando o administrador.",
            reserva=reserva, usuario=usuario,
        )

    if calculo['dentro_do_prazo']:
        from .emails import agendar_reserva_cancelada_pelo_cliente
        agendar_reserva_cancelada_pelo_cliente(
            reserva, devolucao,
            'arrependimento' if calculo['arrependimento'] else 'prazo',
        )

    if calculo['dentro_do_prazo']:
        mensagem = 'Reserva cancelada com sucesso.'
    elif calculo['politica'] == POLITICA_V2:
        mensagem = (
            'Solicitação de cancelamento enviada. '
            f"Multa de {calculo['percentual']}%: {dinheiro(calculo['multa'])}. "
            f"Valor a devolver: {dinheiro(calculo['reembolso'])}, depois da "
            'aprovação da Laje do Modesto.'
        )
    else:
        mensagem = (
            'Solicitação de cancelamento enviada. '
            'Como faltam menos de 7 dias para o evento e já passou o prazo '
            'de arrependimento (7 dias da contratação), '
            'será cobrada uma taxa e o pedido aguarda aprovação.'
        )

    resposta = {
        'mensagem': mensagem,
        'codigo_reserva': reserva.codigo_reserva,
        'status': reserva.status.nome,
        'taxa_cancelamento': str(calculo['taxa']),
        'valor_reembolso': str(calculo['reembolso']),
        'percentual_multa': calculo['percentual'],
        'multa': str(calculo['multa']),
    }

    if devolucao is not None:
        resposta['devolucao'] = resumo_devolucao(devolucao)

    return resposta

