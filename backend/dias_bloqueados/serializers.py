
from rest_framework import serializers
from .models import DiaBloqueado


class DiaBloqueadoSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiaBloqueado
        fields = "__all__"


class DiaBloqueadoPublicoSerializer(serializers.ModelSerializer):
    """O que qualquer pessoa vê: só a data. O motivo é anotação interna."""

    class Meta:
        model = DiaBloqueado
        fields = ["id", "data"]
