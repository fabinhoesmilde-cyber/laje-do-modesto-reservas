"""
Tela "Sessões e aparelhos" do painel: cada administrador vê e encerra as
PRÓPRIAS sessões e aparelhos confiáveis (nunca os de outro administrador).

GET  /api/painel/sessoes/                      lista
POST /api/painel/sessoes/<id>/encerrar/        encerra uma sessão
POST /api/painel/sessoes/encerrar-outras/      sai de todos os outros aparelhos
POST /api/painel/aparelhos/<id>/revogar/       deixa de confiar num aparelho
"""
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.response import Response

from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from config.sessao_admin import (
    aparelhos_ativos,
    encerrar_tudo,
    revogar_aparelho,
    sessoes_ativas,
)
from documentos.aceites import ip_do_pedido
from historico.models import Registro
from historico.registro import registrar
from users.models import AparelhoConfiavel, SessaoAdmin


def _sessao_atual(request):
    return request.auth if isinstance(request.auth, SessaoAdmin) else None


def _registrar(request, texto):
    registrar(
        Registro.SESSAO_ADMIN_ENCERRADA,
        texto,
        usuario=request.user,
        objeto=request.user.get_username(),
        dados={"ip": ip_do_pedido(request)},
    )


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def sessoes_do_painel(request):
    atual = _sessao_atual(request)
    sessoes = [
        {
            "id": s.id,
            "nome": s.nome or "Navegador",
            "ip": s.ip,
            "criada_em": s.criada_em,
            "ultimo_uso_em": s.ultimo_uso_em,
            "expira_em": s.expira_em,
            "aparelho_confiavel": s.aparelho_id is not None,
            "atual": atual is not None and s.pk == atual.pk,
        }
        for s in sessoes_ativas(request.user).order_by("-ultimo_uso_em")
    ]
    aparelhos = [
        {
            "id": a.id,
            "nome": a.nome or "Aparelho",
            "ip": a.ip,
            "criado_em": a.criado_em,
            "ultimo_uso_em": a.ultimo_uso_em,
            "expira_em": a.expira_em,
            "atual": atual is not None and a.pk == atual.aparelho_id,
        }
        for a in aparelhos_ativos(request.user)
    ]
    return Response({"sessoes": sessoes, "aparelhos": aparelhos})


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def encerrar_sessao(request, sessao_id):
    sessao = get_object_or_404(sessoes_ativas(request.user), pk=sessao_id)
    sessao.encerrada_em = timezone.now()
    sessao.save(update_fields=["encerrada_em"])
    _registrar(request, f"Encerrou a sessão do painel em \"{sessao.nome}\".")
    return Response({"mensagem": "Sessão encerrada."})


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def encerrar_outras_sessoes(request):
    encerrar_tudo(request.user, exceto_sessao=_sessao_atual(request))
    _registrar(request, "Saiu do painel em todos os outros aparelhos.")
    return Response({"mensagem": "Os outros aparelhos foram desconectados."})


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def revogar_aparelho_do_painel(request, aparelho_id):
    aparelho = get_object_or_404(
        AparelhoConfiavel.objects.filter(user=request.user, revogado_em__isnull=True),
        pk=aparelho_id,
    )
    revogar_aparelho(aparelho)
    _registrar(request, f"Deixou de confiar no aparelho \"{aparelho.nome}\".")
    return Response({"mensagem": "Este aparelho vai pedir o código na próxima entrada."})
