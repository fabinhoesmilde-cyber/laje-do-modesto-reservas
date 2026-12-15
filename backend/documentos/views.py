"""
API dos documentos.

Pública (só leitura, só versões publicadas):
    GET /api/documentos/                          vigentes de cada tipo (sem o texto)
    GET /api/documentos/<tipo>/                   vigente, com o texto
    GET /api/documentos/<tipo>/versoes/           versões publicadas (sem o texto)
    GET /api/documentos/<tipo>/versoes/<n>/       uma versão publicada, com o texto

Administrador:
    GET|POST  /api/painel/documentos/             todas as versões; POST cria rascunho
    GET|PATCH|DELETE /api/painel/documentos/<id>/ PATCH e DELETE só em rascunho
    POST      /api/painel/documentos/<id>/publicar/
    GET       /api/painel/aceites/?cliente=&reserva=&tipo=
"""
from django.core.exceptions import ValidationError as ErroDjango
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from config.autenticacao import TokenComValidade
from config.permissions import IsAdminUser
from historico.models import Registro
from historico.registro import fotografia, registrar, registrar_alteracao, rotulo

from .models import Aceite, Documento
from .serializers import (
    AceiteSerializer,
    DocumentoAdminSerializer,
    DocumentoResumoSerializer,
    DocumentoSerializer,
)

TIPOS_VALIDOS = {tipo for tipo, _ in Documento.TIPOS}
LIMITE_ACEITES = 500


def _mensagem(erro):
    return erro.messages[0] if getattr(erro, "messages", None) else str(erro)


def _tipo_ou_404(tipo):
    if tipo not in TIPOS_VALIDOS:
        return Response({"erro": "Documento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
    return None


# ---------- público ----------

@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def vigentes(request):
    documentos = [d for d in (Documento.vigente(t) for t in TIPOS_VALIDOS) if d]
    documentos.sort(key=lambda d: [t for t, _ in Documento.TIPOS].index(d.tipo))
    return Response(DocumentoResumoSerializer(documentos, many=True).data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def vigente(request, tipo):
    erro = _tipo_ou_404(tipo)
    if erro:
        return erro
    documento = Documento.vigente(tipo)
    if documento is None:
        return Response({"erro": "Documento ainda não publicado."}, status=status.HTTP_404_NOT_FOUND)
    return Response(DocumentoSerializer(documento).data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def versoes(request, tipo):
    erro = _tipo_ou_404(tipo)
    if erro:
        return erro
    publicadas = Documento.objects.filter(tipo=tipo, situacao=Documento.PUBLICADO)
    return Response(DocumentoResumoSerializer(publicadas, many=True).data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def versao(request, tipo, numero):
    erro = _tipo_ou_404(tipo)
    if erro:
        return erro
    documento = get_object_or_404(
        Documento, tipo=tipo, versao=numero, situacao=Documento.PUBLICADO
    )
    return Response(DocumentoSerializer(documento).data)


# ---------- administrador ----------

@api_view(["GET", "POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def painel_documentos(request):
    if request.method == "GET":
        consulta = Documento.objects.select_related("publicado_por")
        tipo = request.query_params.get("tipo")
        if tipo:
            consulta = consulta.filter(tipo=tipo)
        return Response(DocumentoAdminSerializer(consulta, many=True).data)

    if Documento.objects.filter(
        tipo=request.data.get("tipo"), situacao=Documento.RASCUNHO
    ).exists():
        return Response(
            {"erro": "Já existe um rascunho deste documento. Edite ou exclua o rascunho atual."},
            status=status.HTTP_409_CONFLICT,
        )

    serializer = DocumentoAdminSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    tipo = serializer.validated_data["tipo"]

    # Sem texto informado, o rascunho começa como cópia da versão vigente.
    vigente = Documento.vigente(tipo)
    dados = dict(serializer.validated_data)
    if vigente is not None:
        dados.setdefault("titulo", vigente.titulo)
        dados.setdefault("conteudo", vigente.conteudo)
        # Corrigir o texto não pode trocar a regra de cancelamento sem querer.
        dados.setdefault("politica_cancelamento", vigente.politica_cancelamento)
    dados.setdefault("titulo", dict(Documento.TIPOS)[tipo])
    dados.setdefault("conteudo", "")

    try:
        with transaction.atomic():
            documento = Documento.objects.create(
                versao=Documento.proxima_versao(tipo), **dados
            )
            objeto = rotulo(documento)
            registrar(
                Registro.CRIADO, f"{objeto} criado (rascunho).",
                usuario=request.user, objeto=objeto,
            )
    except IntegrityError:
        return Response(
            {"erro": "Já existe um rascunho deste documento. Edite ou exclua o rascunho atual."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(DocumentoAdminSerializer(documento).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "DELETE"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def painel_documento(request, pk):
    documento = get_object_or_404(Documento, pk=pk)

    if request.method == "GET":
        return Response(DocumentoAdminSerializer(documento).data)

    if documento.publicado:
        return Response(
            {"erro": "Documento publicado não pode ser alterado nem excluído. Crie uma nova versão."},
            status=status.HTTP_409_CONFLICT,
        )

    if request.method == "DELETE":
        with transaction.atomic():
            objeto = rotulo(documento)
            documento.delete()
            registrar(
                Registro.EXCLUIDO, f"{objeto} excluído (rascunho).",
                usuario=request.user, objeto=objeto,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = DocumentoAdminSerializer(documento, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        antes = fotografia(documento)
        documento = serializer.save()
        registrar_alteracao(documento, request.user, antes)
    return Response(DocumentoAdminSerializer(documento).data)


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def painel_publicar(request, pk):
    with transaction.atomic():
        documento = get_object_or_404(Documento.objects.select_for_update(), pk=pk)
        try:
            documento.publicar(request.user)
        except ErroDjango as erro:
            return Response({"erro": _mensagem(erro)}, status=status.HTTP_409_CONFLICT)
        objeto = rotulo(documento)
        registrar(
            Registro.ALTERADO,
            f"{objeto} publicado e agora vigente"
            + (" (exige novo aceite)." if documento.exige_novo_aceite else ".")
            + (
                " Regra de cancelamento das novas reservas: "
                f"{documento.politica_cancelamento}."
                if documento.tipo == Documento.REGULAMENTO else ""
            ),
            usuario=request.user, objeto=objeto,
            dados={"hash": documento.hash_conteudo},
        )
    return Response(DocumentoAdminSerializer(documento).data)


@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def painel_aceites(request):
    consulta = Aceite.objects.select_related(
        "documento", "cliente", "reserva", "registrado_por"
    )
    filtros = request.query_params
    if filtros.get("cliente", "").isdigit():
        consulta = consulta.filter(cliente_id=int(filtros["cliente"]))
    if filtros.get("reserva"):
        consulta = consulta.filter(reserva__codigo_reserva=filtros["reserva"].strip().upper())
    if filtros.get("tipo") in TIPOS_VALIDOS:
        consulta = consulta.filter(documento__tipo=filtros["tipo"])
    if filtros.get("documento", "").isdigit():
        consulta = consulta.filter(documento_id=int(filtros["documento"]))

    total = consulta.count()
    itens = consulta[:LIMITE_ACEITES]
    return Response({
        "total": total,
        "limite": LIMITE_ACEITES,
        "aceites": AceiteSerializer(itens, many=True).data,
    })
