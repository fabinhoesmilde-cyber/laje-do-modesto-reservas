from rest_framework import serializers

from .inclusoes import mapa_de_inclusoes
from .models import Adicional


class AdicionalSerializer(serializers.ModelSerializer):
    # Tudo o que ele inclui, já contando as inclusões em cadeia: é o que as
    # telas usam para bloquear. `ja_inclui` é só o que foi marcado no painel.
    inclui_todos = serializers.SerializerMethodField()

    class Meta:
        model = Adicional
        fields = '__all__'

        read_only_fields = [
            'criado_em',
        ]

    def get_inclui_todos(self, adicional):
        # Uma consulta só para a lista inteira. Só é lido ao montar a
        # resposta, depois de gravar, então já traz a relação nova.
        raiz = self.root
        if not hasattr(raiz, '_mapa_de_inclusoes'):
            raiz._mapa_de_inclusoes = mapa_de_inclusoes()
        return sorted(raiz._mapa_de_inclusoes.get(adicional.id, ()))

    def validate_ja_inclui(self, escolhidos):
        if self.instance is None:
            return escolhidos

        mapa = mapa_de_inclusoes()

        for adicional in escolhidos:
            if adicional.id == self.instance.id:
                raise serializers.ValidationError(
                    'Um adicional não pode incluir ele mesmo.'
                )

            if self.instance.id in mapa.get(adicional.id, ()):
                raise serializers.ValidationError(
                    f'"{adicional.nome}" já inclui "{self.instance.nome}". '
                    'Os dois não podem incluir um ao outro.'
                )

        return escolhidos
