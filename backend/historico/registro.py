"""
Funções para gravar o histórico.

Chame `registrar` dentro da mesma transação da ação: se a ação for
desfeita, o registro some junto.
"""
from decimal import Decimal

from django.db import transaction
from django.db.models import AutoField, BigAutoField

from .models import Registro

# Campos preenchidos sozinhos, que não interessam no "antes → depois".
CAMPOS_IGNORADOS = {"id", "criado_em", "atualizado_em"}


def _nome_de(usuario):
    if usuario is None:
        return ""

    if not (usuario.is_staff or usuario.is_superuser):
        from clientes.models import Cliente

        cliente = Cliente.objects.filter(user=usuario).only("nome").first()
        if cliente is not None and cliente.nome:
            return cliente.nome

    return usuario.get_username()


def _origem_de(usuario):
    if usuario is None:
        return Registro.SISTEMA

    if usuario.is_staff or usuario.is_superuser:
        return Registro.ADMIN

    return Registro.CLIENTE


def registrar(acao, descricao, *, reserva=None, usuario=None, origem=None,
              objeto="", dados=None):
    if usuario is not None and not usuario.is_authenticated:
        usuario = None

    registro = Registro.objects.create(
        acao=acao,
        descricao=descricao,
        origem=origem or _origem_de(usuario),
        usuario=usuario,
        usuario_nome=_nome_de(usuario),
        reserva=reserva,
        codigo_reserva=(reserva.codigo_reserva or "") if reserva else "",
        objeto=objeto[:150],
        dados=dados or {},
    )

    # Central de notificações do painel (cancelamentos, alterações,
    # pagamentos...): mesma transação, então some junto se a ação falhar.
    from notificacoes.gerar import notificar_pelo_registro

    notificar_pelo_registro(registro)
    return registro


# Textos

def dinheiro(valor):
    """Decimal('1234.5') -> 'R$ 1.234,50'"""
    valor = Decimal(valor or 0).quantize(Decimal("0.01"))
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def data_e_hora(data, hora=None):
    texto = data.strftime("%d/%m/%Y")
    if hora is not None:
        texto += f" às {hora.strftime('%H:%M')}"
    return texto


# Cadastros do painel

def rotulo(instancia):
    """'Cupom PROMO10', 'Dia bloqueado 2027-01-10 - Manutenção' etc."""
    nome = str(instancia._meta.verbose_name)
    return f"{nome[:1].upper()}{nome[1:]} {instancia}"


def _texto(valor):
    if valor is None or valor == "":
        return "vazio"
    if valor is True:
        return "Sim"
    if valor is False:
        return "Não"
    return str(valor)


def fotografia(instancia):
    """Valores atuais dos campos, em texto, para comparar depois."""
    valores = {}

    for campo in instancia._meta.concrete_fields:
        if isinstance(campo, (AutoField, BigAutoField)):
            continue
        if campo.name in CAMPOS_IGNORADOS:
            continue

        valores[campo.name] = (
            str(campo.verbose_name),
            _texto(campo.value_from_object(instancia)),
        )

    # Relações (ex.: o que um adicional já inclui): os nomes, em ordem.
    for campo in instancia._meta.many_to_many:
        valores[campo.name] = (
            str(campo.verbose_name),
            _texto(", ".join(sorted(
                str(item) for item in getattr(instancia, campo.name).all()
            ))),
        )

    return valores


def diferencas(antes, depois):
    """Lista de (campo, de, para) só com o que mudou."""
    mudancas = []

    for nome, (titulo, novo) in depois.items():
        velho = antes.get(nome, (titulo, "vazio"))[1]
        if velho != novo:
            mudancas.append((titulo, velho, novo))

    return mudancas


def registrar_alteracao(instancia, usuario, antes, objeto=None):
    """Grava 'ALTERADO' com o antes → depois. Sem mudança, não grava."""
    mudancas = diferencas(antes, fotografia(instancia))

    if not mudancas:
        return None

    objeto = objeto or rotulo(instancia)
    detalhes = "; ".join(f"{t}: {de} → {para}" for t, de, para in mudancas)

    return registrar(
        Registro.ALTERADO,
        f"{objeto} alterado. {detalhes}",
        usuario=usuario,
        objeto=objeto,
        dados={"mudancas": [list(m) for m in mudancas]},
    )


class RegistraCadastro:
    """
    Para ModelViewSet do painel: grava no histórico cada cadastro criado,
    alterado ou excluído pelo administrador.
    """

    def perform_create(self, serializer):
        with transaction.atomic():
            instancia = serializer.save()
            objeto = rotulo(instancia)
            registrar(
                Registro.CRIADO, f"{objeto} criado.",
                usuario=self.request.user, objeto=objeto,
            )

    def perform_update(self, serializer):
        with transaction.atomic():
            antes = fotografia(serializer.instance)
            instancia = serializer.save()
            registrar_alteracao(instancia, self.request.user, antes)

    def perform_destroy(self, instance):
        with transaction.atomic():
            objeto = rotulo(instance)
            instance.delete()
            registrar(
                Registro.EXCLUIDO, f"{objeto} excluído.",
                usuario=self.request.user, objeto=objeto,
            )
