from rest_framework import serializers

from reservas.regras import POLITICA_V1

from .aceites import NATUREZA_NA_RESERVA
from .models import Aceite, Documento


class DocumentoResumoSerializer(serializers.ModelSerializer):
    """Sem o texto: para listas."""

    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)
    natureza_na_reserva = serializers.SerializerMethodField()

    class Meta:
        model = Documento
        fields = [
            "id", "tipo", "tipo_nome", "versao", "titulo", "resumo_alteracoes",
            "exige_novo_aceite", "situacao", "publicado_em", "hash_conteudo",
            "natureza_na_reserva", "politica_cancelamento",
        ]

    def get_natureza_na_reserva(self, obj):
        return NATUREZA_NA_RESERVA.get(obj.tipo)


class DocumentoSerializer(DocumentoResumoSerializer):
    class Meta(DocumentoResumoSerializer.Meta):
        fields = DocumentoResumoSerializer.Meta.fields + ["conteudo"]


class DocumentoAdminSerializer(DocumentoSerializer):
    """Rascunho do painel. Tipo e versão só se escolhem ao criar."""

    publicado_por_nome = serializers.SerializerMethodField()
    total_aceites = serializers.SerializerMethodField()

    class Meta(DocumentoSerializer.Meta):
        fields = DocumentoSerializer.Meta.fields + [
            "criado_em", "atualizado_em", "publicado_por_nome", "total_aceites",
        ]
        read_only_fields = [
            "versao", "situacao", "publicado_em", "hash_conteudo",
            "criado_em", "atualizado_em",
        ]
        extra_kwargs = {
            "titulo": {"required": False},
            "conteudo": {"required": False},
        }

    def get_publicado_por_nome(self, obj):
        return obj.publicado_por.get_username() if obj.publicado_por else ""

    def get_total_aceites(self, obj):
        return obj.aceites.count()

    def validate_tipo(self, valor):
        if self.instance is not None and valor != self.instance.tipo:
            raise serializers.ValidationError("O tipo do documento não muda.")
        return valor

    def validate(self, dados):
        tipo = dados.get("tipo", getattr(self.instance, "tipo", None))
        politica = dados.get("politica_cancelamento", POLITICA_V1)
        if tipo != Documento.REGULAMENTO and politica != POLITICA_V1:
            raise serializers.ValidationError({
                "politica_cancelamento":
                    "Só o Regulamento de Reservas define a regra de cancelamento."
            })
        return dados


class AceiteSerializer(serializers.ModelSerializer):
    documento_tipo = serializers.CharField(source="documento.tipo", read_only=True)
    documento_nome = serializers.CharField(source="documento.get_tipo_display", read_only=True)
    documento_versao = serializers.IntegerField(source="documento.versao", read_only=True)
    natureza_nome = serializers.CharField(source="get_natureza_display", read_only=True)
    origem_nome = serializers.CharField(source="get_origem_display", read_only=True)
    cliente_nome = serializers.CharField(source="cliente.nome", read_only=True)
    codigo_reserva = serializers.SerializerMethodField()
    registrado_por_nome = serializers.SerializerMethodField()

    class Meta:
        model = Aceite
        fields = [
            "id", "aceito_em", "documento_tipo", "documento_nome", "documento_versao",
            "natureza", "natureza_nome", "origem", "origem_nome",
            "cliente", "cliente_nome", "codigo_reserva", "registrado_por_nome",
            "ip", "navegador", "hash_conteudo",
        ]
        read_only_fields = fields

    def get_codigo_reserva(self, obj):
        return obj.reserva.codigo_reserva if obj.reserva_id else ""

    def get_registrado_por_nome(self, obj):
        return obj.registrado_por.get_username() if obj.registrado_por else ""
