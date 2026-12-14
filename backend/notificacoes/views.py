"""
Central de notificações e notificações no aparelho (painel).

Cada administrador vê e mexe só nas PRÓPRIAS notificações e aparelhos.

GET  /api/painel/notificacoes/?antes=<id>   lista (20 por vez) + não lidas
GET  /api/painel/notificacoes/contagem/     só o número de não lidas
POST /api/painel/notificacoes/<id>/lida/    marca uma como lida
POST /api/painel/notificacoes/todas-lidas/  marca todas como lidas

GET  /api/painel/push/                      chave pública + meus aparelhos
POST /api/painel/push/inscrever/            liga neste aparelho
POST /api/painel/push/cancelar/             desliga neste aparelho (endpoint)
POST /api/painel/push/<id>/remover/         remove um aparelho da lista
POST /api/painel/push/teste/                notificação de teste nos meus aparelhos
"""
from urllib.parse import urlparse

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response

from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from config.sessao_admin import nome_do_aparelho

from .models import InscricaoPush, Notificacao
from .push import TEXTO_TESTE, conteudo, enviar_para, push_configurado

POR_PAGINA = 20


def _nao_lidas(usuario):
    return Notificacao.objects.filter(usuario=usuario, lida_em__isnull=True).count()


def _dados(n):
    return {
        "id": n.id,
        "tipo": n.tipo,
        "tipo_nome": n.get_tipo_display(),
        "titulo": n.titulo,
        "texto": n.texto,
        "codigo_reserva": n.codigo_reserva,
        "criada_em": n.criada_em,
        "lida": n.lida_em is not None,
    }


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def lista_de_notificacoes(request):
    itens = Notificacao.objects.filter(usuario=request.user)
    antes = request.query_params.get("antes")
    if antes:
        try:
            itens = itens.filter(id__lt=int(antes))
        except ValueError:
            return Response({"erro": "Parâmetro inválido."}, status=status.HTTP_400_BAD_REQUEST)

    pagina = list(itens.order_by("-id")[:POR_PAGINA + 1])
    return Response({
        "itens": [_dados(n) for n in pagina[:POR_PAGINA]],
        "mais": len(pagina) > POR_PAGINA,
        "nao_lidas": _nao_lidas(request.user),
    })


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def contagem_de_notificacoes(request):
    return Response({"nao_lidas": _nao_lidas(request.user)})


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def marcar_lida(request, notificacao_id):
    notificacao = get_object_or_404(Notificacao, pk=notificacao_id, usuario=request.user)
    if notificacao.lida_em is None:
        notificacao.lida_em = timezone.now()
        notificacao.save(update_fields=["lida_em"])
    return Response({"nao_lidas": _nao_lidas(request.user)})


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def marcar_todas_lidas(request):
    Notificacao.objects.filter(usuario=request.user, lida_em__isnull=True).update(
        lida_em=timezone.now()
    )
    return Response({"nao_lidas": 0})


# ---------------------------------------------------------------------------
# Notificações no aparelho (Web Push)

def _aparelhos(usuario):
    return [
        {
            "id": i.id,
            "nome": i.nome or "Aparelho",
            "criada_em": i.criada_em,
            "ultimo_envio_em": i.ultimo_envio_em,
            "endpoint_final": i.endpoint[-12:],
        }
        for i in InscricaoPush.objects.filter(usuario=usuario)
    ]


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def push_do_painel(request):
    return Response({
        "ativo": push_configurado(),
        "chave_publica": getattr(settings, "VAPID_PUBLIC_KEY", "") if push_configurado() else "",
        "aparelhos": _aparelhos(request.user),
    })


def _endpoint_valido(endpoint):
    if not isinstance(endpoint, str) or not endpoint or len(endpoint) > 1000:
        return False
    partes = urlparse(endpoint)
    return partes.scheme == "https" and bool(partes.hostname)


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def inscrever_push(request):
    if not push_configurado():
        return Response(
            {"erro": "As notificações no aparelho ainda não foram configuradas no servidor."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    endpoint = request.data.get("endpoint")
    chaves = request.data.get("keys") or {}
    p256dh = chaves.get("p256dh") if isinstance(chaves, dict) else None
    auth = chaves.get("auth") if isinstance(chaves, dict) else None
    if (
        not _endpoint_valido(endpoint)
        or not isinstance(p256dh, str) or not p256dh or len(p256dh) > 200
        or not isinstance(auth, str) or not auth or len(auth) > 100
    ):
        return Response({"erro": "Inscrição inválida."}, status=status.HTTP_400_BAD_REQUEST)

    # O mesmo navegador pode trocar de administrador: a inscrição passa a
    # ser de quem está entrando agora.
    InscricaoPush.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "usuario": request.user,
            "p256dh": p256dh,
            "auth": auth,
            "nome": nome_do_aparelho(request)[:80],
            "falhas_seguidas": 0,
        },
    )
    return Response({
        "mensagem": "Notificações ligadas neste aparelho.",
        "aparelhos": _aparelhos(request.user),
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def cancelar_push(request):
    endpoint = request.data.get("endpoint")
    if isinstance(endpoint, str) and endpoint:
        InscricaoPush.objects.filter(usuario=request.user, endpoint=endpoint).delete()
    return Response({
        "mensagem": "Notificações desligadas neste aparelho.",
        "aparelhos": _aparelhos(request.user),
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def remover_push(request, inscricao_id):
    inscricao = get_object_or_404(InscricaoPush, pk=inscricao_id, usuario=request.user)
    inscricao.delete()
    return Response({
        "mensagem": "Aparelho removido. Ele não recebe mais notificações.",
        "aparelhos": _aparelhos(request.user),
    })


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def testar_push(request):
    if not push_configurado():
        return Response(
            {"erro": "As notificações no aparelho ainda não foram configuradas no servidor."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    inscricoes = list(InscricaoPush.objects.filter(usuario=request.user))
    if not inscricoes:
        return Response(
            {"erro": "Nenhum aparelho seu está com as notificações ligadas."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    dados = conteudo(TEXTO_TESTE, tag="laje-teste")
    enviados = sum(enviar_para(i, dados) for i in inscricoes)
    if not enviados:
        return Response(
            {"erro": "Não foi possível enviar a notificação de teste. Desligue e ligue de novo neste aparelho."},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    return Response({
        "mensagem": f"Notificação de teste enviada para {enviados} aparelho(s).",
        "aparelhos": _aparelhos(request.user),
    })
