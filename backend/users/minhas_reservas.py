from django.utils import timezone
from rest_framework import status
from config.autenticacao import TokenComValidade
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from clientes.models import Cliente
from documentos.aceites import (
    aceites_da_reserva,
    pendentes_de_novo_aceite,
    resumo_do_documento,
)
from reservas import alteracao
from reservas.models import PedidoAlteracao, Reserva, ReservaAdicional
from reservas.pagamento_reserva import chave_de_acompanhamento
from reservas.regras import calcular_cancelamento_da_reserva, festa_ja_comecou

from .permissoes import IsCliente


def dinheiro(valor):
    """Valores em reais viajam como texto ("700.00"), sem erro de arredondamento."""
    return None if valor is None else str(valor)


def previa_do_cancelamento(reserva):
    """
    Mostra ao cliente, antes de ele decidir, quanto pagaria de taxa e
    quanto receberia de volta se cancelasse agora.
    """
    resultado = calcular_cancelamento_da_reserva(reserva)

    return {
        "dentro_do_prazo": resultado["dentro_do_prazo"],
        "arrependimento": resultado["arrependimento"],
        "taxa": dinheiro(resultado["taxa"]),
        "taxa_servico_retida": dinheiro(resultado["taxa_servico_retida"]),
        "multa": dinheiro(resultado["multa"]),
        "reembolso": dinheiro(resultado["reembolso"]),
        "politica": resultado["politica"],
        "percentual": resultado["percentual"],
        "dias_restantes": resultado["dias_restantes"],
        "materiais": dinheiro(resultado.get("materiais")),
        "base_da_multa": dinheiro(resultado.get("base_da_multa")),
    }


def _pedido_para_mostrar(reserva):
    """
    Pedido de alteração em andamento (aguardando pagamento ou o adm) ou o
    último já decidido, para o cliente ver o que aconteceu.
    """
    pedidos = list(reserva.pedidos_alteracao.all())  # do mais novo ao mais antigo

    ativo = alteracao.pedido_ativo(reserva, pedidos)
    if ativo is not None:
        return ativo

    return next(
        (
            p for p in pedidos
            if p.situacao not in (
                PedidoAlteracao.EXPIRADO, PedidoAlteracao.CANCELADO
            )
        ),
        None,
    )


def dados_da_reserva(reserva, detalhado=False):
    nome_status = reserva.status.nome

    # Só dá para mexer numa reserva confirmada e que ainda não aconteceu
    futura_confirmada = (
        nome_status == "CONFIRMADA"
        and reserva.data_reserva >= timezone.localdate()
    )

    # Depois do horário de início, o espaço já está em uso: sem cancelamento.
    pode_cancelar = futura_confirmada and not festa_ja_comecou(reserva)

    dados = {
        "codigo_reserva": reserva.codigo_reserva,
        "status": nome_status,
        "data_reserva": reserva.data_reserva,
        "hora_inicio": reserva.hora_inicio.strftime("%H:%M"),
        "hora_fim": reserva.hora_fim.strftime("%H:%M"),
        "valor_total": dinheiro(reserva.valor_total),
        "quantidade_convidados": reserva.quantidade_convidados,
        "pode_cancelar": pode_cancelar,
        "pode_alterar": futura_confirmada,
        "politica_cancelamento": reserva.politica_cancelamento,
    }

    if pode_cancelar:
        dados["previa_cancelamento"] = previa_do_cancelamento(reserva)

    pedido = _pedido_para_mostrar(reserva)

    if pedido is not None:
        dados["alteracao"] = alteracao.dados_do_pedido(
            pedido, list(reserva.pagamento_set.all())
        )

        # Chave para a página de retorno do Mercado Pago acompanhar o
        # pagamento da diferença (só o dono da reserva vê isto).
        if "pagamento" in dados["alteracao"]:
            dados["alteracao"]["pagamento"]["acompanhamento"] = (
                chave_de_acompanhamento(reserva)
            )

    if nome_status == "ALTERACAO_SOLICITADA":
        dados["alteracao_solicitada"] = {
            "nova_data": reserva.nova_data_solicitada,
            "novo_horario_inicio": (
                reserva.novo_horario_inicio_solicitado.strftime("%H:%M")
                if reserva.novo_horario_inicio_solicitado else None
            ),
        }

    if nome_status in ("CANCELAMENTO_SOLICITADO", "CANCELADA"):
        dados["taxa_cancelamento"] = dinheiro(reserva.taxa_cancelamento)
        dados["valor_reembolso"] = dinheiro(reserva.valor_reembolso)
        dados["percentual_multa"] = reserva.percentual_multa
        dados["cancelado_em"] = reserva.cancelado_em

    if detalhado:
        dados.update({
            "valor_base": dinheiro(reserva.valor_base),
            "valor_desconto": dinheiro(reserva.valor_desconto),
            "valor_adicionais": dinheiro(reserva.valor_adicionais),
            "valor_taxa_servico": dinheiro(reserva.valor_taxa_servico),
            "valor_materiais": dinheiro(reserva.valor_materiais),
            "politica_aceita_em": reserva.politica_aceita_em,
            "horas_extras": reserva.horas_extras,
            "adicionais": [
                {
                    "id": item.adicional_id,
                    "nome": item.adicional.nome,
                    "quantidade": item.quantidade,
                    "valor_total": dinheiro(item.valor_total),
                }
                for item in ReservaAdicional.objects.filter(
                    reserva=reserva
                ).select_related("adicional")
            ],
            # Documentos aceitos nesta reserva e os que precisam de novo
            # aceite antes de um pedido de alteração.
            "aceites": aceites_da_reserva(reserva),
            "novo_aceite": [
                resumo_do_documento(documento, natureza)
                for documento, natureza in pendentes_de_novo_aceite(reserva.cliente)
            ],
        })

    return dados


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsCliente])
def minhas_reservas(request):
    cliente = Cliente.objects.get(user=request.user)

    reservas = Reserva.objects.filter(cliente=cliente).select_related(
        "status"
    ).prefetch_related(
        "pedidos_alteracao", "pagamento_set"
    ).order_by("-data_reserva", "-hora_inicio")

    return Response([dados_da_reserva(reserva) for reserva in reservas])


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsCliente])
def detalhe_reserva(request, codigo):
    cliente = Cliente.objects.get(user=request.user)

    # Filtra pelo dono: reserva de outra pessoa responde igual a uma que
    # não existe, para não revelar quais códigos são válidos.
    reserva = Reserva.objects.select_related("status").filter(
        cliente=cliente,
        codigo_reserva=codigo,
    ).first()

    if reserva is None:
        return Response(
            {"erro": "Reserva não encontrada."},
            status=status.HTTP_404_NOT_FOUND
        )

    return Response(dados_da_reserva(reserva, detalhado=True))