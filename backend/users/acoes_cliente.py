from django.db import transaction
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
    AceiteInvalido,
    conferir_novo_aceite,
    pendentes_de_novo_aceite,
    registrar_aceites,
    resumo_do_documento,
)
from documentos.models import Aceite
from reservas import alteracao
from reservas.acoes import ErroDeRegra, cancelar_reserva
from reservas.models import Reserva

from .permissoes import IsCliente


def reserva_do_cliente(usuario, codigo):
    """
    Acha a reserva travada para escrita, mas só se for do cliente logado.
    Reserva de outra pessoa é tratada como inexistente.
    """
    cliente = Cliente.objects.get(user=usuario)

    return Reserva.objects.select_for_update().filter(
        cliente=cliente,
        codigo_reserva=codigo,
    ).first()


def nao_encontrada():
    return Response(
        {"erro": "Reserva não encontrada."},
        status=status.HTTP_404_NOT_FOUND
    )


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsCliente])
@transaction.atomic
def cancelar_minha_reserva(request, codigo):
    reserva = reserva_do_cliente(request.user, codigo)

    if reserva is None:
        return nao_encontrada()

    try:
        resultado = cancelar_reserva(
            reserva,
            usuario=request.user,
            taxa_vista=(
                request.data.get("taxa_vista")
                if isinstance(request.data, dict) else None
            ),
        )
    except ErroDeRegra as erro:
        transaction.set_rollback(True)
        return Response({"erro": erro.mensagem}, status=erro.codigo)

    return Response(resultado)


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsCliente])
@transaction.atomic
def alterar_minha_reserva(request, codigo):
    dados = request.data

    if not isinstance(dados, dict):
        return Response(
            {"erro": "Dados inválidos."},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva = reserva_do_cliente(request.user, codigo)

    if reserva is None:
        return nao_encontrada()

    # Documento mudou de forma relevante desde o último aceite: aceita de novo.
    try:
        novos_aceites = conferir_novo_aceite(reserva.cliente, dados.get("aceites"))
    except AceiteInvalido as erro:
        return Response(
            {
                "erro": erro.mensagem,
                "novo_aceite": [
                    resumo_do_documento(documento, natureza)
                    for documento, natureza in pendentes_de_novo_aceite(reserva.cliente)
                ],
            },
            status=status.HTTP_409_CONFLICT
        )

    # Valores e horário de fim são sempre calculados pelo servidor.
    try:
        resultado = alteracao.pedir(reserva, dados, usuario=request.user)
    except ErroDeRegra as erro:
        transaction.set_rollback(True)
        return Response({"erro": erro.mensagem}, status=erro.codigo)

    registrar_aceites(
        novos_aceites, cliente=reserva.cliente, reserva=reserva,
        request=request, origem=Aceite.ALTERACAO,
    )

    return Response(resultado)


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsCliente])
@transaction.atomic
def previa_da_alteracao(request, codigo):
    """Mostra o novo valor e a diferença antes de o cliente confirmar."""
    dados = request.data

    if not isinstance(dados, dict):
        return Response(
            {"erro": "Dados inválidos."},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva = reserva_do_cliente(request.user, codigo)

    if reserva is None:
        return nao_encontrada()

    try:
        ativo = alteracao.pedido_ativo(reserva)

        if ativo is not None and ativo.situacao == "PENDENTE":
            raise ErroDeRegra(
                "Esta reserva já tem um pedido de alteração aguardando o "
                "administrador."
            )

        resultado = alteracao.previa(reserva, dados)
    except ErroDeRegra as erro:
        return Response({"erro": erro.mensagem}, status=erro.codigo)

    return Response(resultado)