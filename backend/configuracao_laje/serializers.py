from rest_framework import serializers
from .models import ConfiguracaoReserva


DURACAO_BASE_HORAS = 8


def _minutos(hora):
    return hora.hour * 60 + hora.minute


class ConfiguracaoReservaSerializer(serializers.ModelSerializer):

    class Meta:
        model = ConfiguracaoReserva
        fields = "__all__"

    def validate_taxa_servico(self, valor):
        if valor < 0:
            raise serializers.ValidationError("A taxa de serviço não pode ser negativa.")
        return valor

    def validate(self, dados):
        atual = self.instance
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