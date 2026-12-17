from datetime import date

from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from users.cadastro import erro
from users.servicos import gerar_hash

from .models import Avaliacao

LIMITE_TEXTO = 2000
NOTA_QUE_PEDE_MOTIVO = 3  # de 1 a 3 o cliente explica o que não foi bom

MENSAGEM_LINK_INVALIDO = (
    "Link inválido ou vencido. Se quiser contar como foi a festa, fale com a gente."
)


class AvaliacaoThrottle(AnonRateThrottle):
    scope = "avaliacao"
    rate = "30/hour"


def _dados(request):
    return request.data if isinstance(request.data, dict) else {}


def _buscar(token, travar=False):
    if not token:
        return None
    consulta = Avaliacao.objects.select_related("reserva__cliente")
    if travar:
        consulta = consulta.select_for_update()
    return consulta.filter(
        token_hash=gerar_hash(token), expira_em__gt=timezone.now()
    ).first()


def _resumo_publico(avaliacao):
    reserva = avaliacao.reserva
    return {
        "nome": (reserva.cliente.nome or "").split(" ")[0],
        "data_festa": reserva.data_reserva,
        "codigo": reserva.codigo_reserva,
        "respondida": avaliacao.respondida_em is not None,
    }


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AvaliacaoThrottle])
def consultar_avaliacao(request):
    avaliacao = _buscar(str(_dados(request).get("token") or "").strip())
    if avaliacao is None:
        return erro(MENSAGEM_LINK_INVALIDO, status.HTTP_404_NOT_FOUND)
    return Response(_resumo_publico(avaliacao))


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AvaliacaoThrottle])
@transaction.atomic
def responder_avaliacao(request):
    dados = _dados(request)
    avaliacao = _buscar(str(dados.get("token") or "").strip(), travar=True)

    if avaliacao is None:
        return erro(MENSAGEM_LINK_INVALIDO, status.HTTP_404_NOT_FOUND)

    if avaliacao.respondida_em is not None:
        return erro("Esta festa já foi avaliada. Obrigado!")

    try:
        nota = int(dados.get("nota"))
    except (TypeError, ValueError, OverflowError):
        nota = 0
    if not 1 <= nota <= 5:
        return erro("Escolha uma nota de 1 a 5 estrelas.")

    o_que_nao_foi_bom = str(dados.get("o_que_nao_foi_bom") or "").strip()
    sugestao = str(dados.get("sugestao") or "").strip()

    if nota <= NOTA_QUE_PEDE_MOTIVO and not o_que_nao_foi_bom:
        return erro("Conte o que não foi bom: é isso que nos ajuda a melhorar.")

    if len(o_que_nao_foi_bom) > LIMITE_TEXTO or len(sugestao) > LIMITE_TEXTO:
        return erro(f"Cada comentário pode ter até {LIMITE_TEXTO} caracteres.")

    avaliacao.nota = nota
    avaliacao.o_que_nao_foi_bom = o_que_nao_foi_bom
    avaliacao.sugestao = sugestao
    avaliacao.respondida_em = timezone.now()
    avaliacao.save(update_fields=["nota", "o_que_nao_foi_bom", "sugestao", "respondida_em"])

    return Response({"mensagem": "Obrigado pela avaliação! Ela vai direto para o dono da laje."})


def _data(texto):
    try:
        return date.fromisoformat(texto) if texto else None
    except ValueError:
        return None


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def painel_avaliacoes(request):
    """Avaliações por data da festa. ?inicio=&fim=&nota_max= (opcionais)."""
    inicio = _data(request.query_params.get("inicio"))
    fim = _data(request.query_params.get("fim"))

    enviadas = Avaliacao.objects.select_related("reserva__cliente")
    if inicio:
        enviadas = enviadas.filter(reserva__data_reserva__gte=inicio)
    if fim:
        enviadas = enviadas.filter(reserva__data_reserva__lte=fim)

    respondidas = enviadas.filter(respondida_em__isnull=False)
    numeros = respondidas.aggregate(media=Avg("nota"), total=Count("id"))
    distribuicao = {str(n): 0 for n in range(1, 6)}
    for linha in respondidas.values("nota").annotate(qtd=Count("id")):
        distribuicao[str(linha["nota"])] = linha["qtd"]

    lista = respondidas
    try:
        nota_max = int(request.query_params.get("nota_max") or 0)
    except ValueError:
        nota_max = 0
    if 1 <= nota_max <= 5:
        lista = lista.filter(nota__lte=nota_max)

    itens = [
        {
            "codigo": a.reserva.codigo_reserva,
            "cliente": a.reserva.cliente.nome,
            "data_festa": a.reserva.data_reserva,
            "nota": a.nota,
            "o_que_nao_foi_bom": a.o_que_nao_foi_bom,
            "sugestao": a.sugestao,
            "respondida_em": a.respondida_em,
        }
        for a in lista.order_by("-respondida_em")[:300]
    ]

    media = numeros["media"]
    return Response({
        "resumo": {
            "enviadas": enviadas.count(),
            "respondidas": numeros["total"],
            "media": round(media, 1) if media is not None else None,
            "distribuicao": distribuicao,
        },
        "itens": itens,
    })
