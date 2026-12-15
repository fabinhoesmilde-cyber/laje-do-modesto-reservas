from rest_framework import serializers
from .models import ConfiguracaoReserva


DURACAO_BASE_HORAS = 8


def _minutos(hora):
    return hora.hour * 60 + hora.minute


class ConfiguracaoReservaSerializer(serializers.ModelSerializer):

    # Regra de cancelamento das reservas novas (a do Regulamento vigente) e
    # a tabela de multas. Só leitura: a regra muda ao publicar o Regulamento.
    politica_cancelamento = serializers.SerializerMethodField()
    faixas_cancelamento = serializers.SerializerMethodField()

    class Meta:
        model = ConfiguracaoReserva
        fields = "__all__"

    def get_politica_cancelamento(self, obj):
        from documentos.models import politica_de_cancelamento_vigente

        return politica_de_cancelamento_vigente()

    def get_faixas_cancelamento(self, obj):
        from reservas.regras import faixas_para_mostrar

        return faixas_para_mostrar()

    def validate_valor_materiais(self, valor):
        if valor < 0:
            raise serializers.ValidationError(
                "O valor dos materiais não pode ser negativo."
            )
        return valor

    def validate_taxa_servico(self, valor):
        if valor < 0:
            raise serializers.ValidationError("A taxa de serviço não pode ser negativa.")
        return valor

    def validate(self, dados):
        atual = self.instance

        base = dados.get("valor_base", getattr(atual, "valor_base", None))
        materiais = dados.get(
            "valor_materiais", getattr(atual, "valor_materiais", None)
        )
        if (
            ("valor_base" in dados or "valor_materiais" in dados)
            and base is not None and materiais is not None and materiais > base
        ):
            raise serializers.ValidationError({
                "valor_materiais": (
                    "O valor dos materiais faz parte do valor da festa e não "
                    "pode ser maior que ele."
                )
            })

        minima = dados.get(
            "hora_inicio_minima", getattr(atual, "hora_inicio_minima", None)
        )
        maxima = dados.get(
            "hora_inicio_maxima", getattr(atual, "hora_inicio_maxima", None)
        )
        limite = dados.get(
            "hora_limite_fim", getattr(atual, "hora_limite_fim", None)
        )

        if minima is None or maxima is None or limite is None:
            return dados

        for campo, hora in (
            ("hora_inicio_minima", minima),
            ("hora_inicio_maxima", maxima),
            ("hora_limite_fim", limite),
        ):
            if hora.minute != 0 or hora.second != 0:
                raise serializers.ValidationError(
                    {campo: "Use somente horas cheias (ex.: 08:00)."}
                )

        if minima > maxima:
            raise serializers.ValidationError({
                "hora_inicio_maxima": (
                    "O último horário de início não pode ser antes do "
                    "primeiro."
                )
            })

        if _minutos(limite) > 12 * 60:
            raise serializers.ValidationError({
                "hora_limite_fim": (
                    "O horário limite é no dia seguinte, da 00:00 às 12:00."
                )
            })

        # A festa mais tardia (8 horas) precisa terminar até o limite.
        fim_mais_tarde = _minutos(maxima) + DURACAO_BASE_HORAS * 60
        if fim_mais_tarde > 24 * 60 + _minutos(limite):
            raise serializers.ValidationError({
                "hora_inicio_maxima": (
                    "Começando nesse horário, as 8 horas de festa passariam "
                    "do horário limite. Escolha um início mais cedo ou um "
                    "limite mais tarde."
                )
            })

        return dados