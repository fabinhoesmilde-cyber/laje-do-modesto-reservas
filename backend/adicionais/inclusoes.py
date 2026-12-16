"""
Adicional que já inclui outro (ex.: um som completo que já traz o simples).

A relação é configurada no painel (Configurações > Adicionais, "Já inclui").
Quem contrata o adicional maior não contrata o menor à parte, porque já o
recebe. Vale também em cadeia: se A inclui B e B inclui C, A inclui C.
"""
from .models import Adicional


def mapa_de_inclusoes():
    """{id: ids de tudo o que ele já inclui}, só para quem inclui algo."""
    diretos = {}
    pares = Adicional.ja_inclui.through.objects.values_list(
        "from_adicional_id", "to_adicional_id"
    )

    for maior, menor in pares:
        diretos.setdefault(maior, set()).add(menor)

    mapa = {}

    for maior in diretos:
        vistos = set()
        fila = list(diretos[maior])

        while fila:
            atual = fila.pop()
            if atual in vistos or atual == maior:
                continue
            vistos.add(atual)
            fila.extend(diretos.get(atual, ()))

        mapa[maior] = vistos

    return mapa


def erro_de_inclusao(ids, ja_contratados=()):
    """
    Mensagem de erro se `ids` tiver um adicional junto de outro que já o
    inclui; None se estiver tudo certo.

    `ja_contratados`: adicionais que a reserva já tem. Um par que já estava
    na reserva (contratado antes de a relação existir) continua valendo.
    """
    ids = {int(i) for i in ids}
    antigos = {int(i) for i in ja_contratados}

    for maior, menores in sorted(mapa_de_inclusoes().items()):
        if maior not in ids:
            continue

        for menor in sorted(menores & ids):
            if maior in antigos and menor in antigos:
                continue

            nomes = dict(
                Adicional.objects.filter(id__in=(maior, menor))
                .values_list("id", "nome")
            )
            return (
                f'"{nomes[menor]}" já está incluso em "{nomes[maior]}". '
                f'Retire "{nomes[menor]}" para continuar.'
            )

    return None
