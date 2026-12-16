"""
Apaga os dados de teste antes de colocar o sistema no ar.

    python manage.py zerar_dados_de_teste              # só mostra o que apagaria
    python manage.py zerar_dados_de_teste --confirmar  # apaga de verdade

Apaga: reservas (com pagamentos, adicionais escolhidos, pedidos de
alteração e aceites dos documentos), clientes, contas de cliente (com
login e pedidos de nova senha), cadastros não concluídos e o histórico.

Mantém: configuração da laje (valores, horários, informações), documentos
(políticas e termos, com todas as versões), adicionais,
cupons (o contador de usos volta a zero), dias bloqueados, os status das
reservas, os totais do contador de visitantes e os administradores (usuários "equipe" ou "superusuário").

Faça um backup do banco antes (ver docs/08-Deploy.md). Não tem como desfazer.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from clientes.models import Cliente
from cupons.models import Cupom
from documentos.models import Aceite, liberar_exclusao_de_aceites
from historico.models import Registro
from pagamentos.models import Pagamento
from reservas.models import PedidoAlteracao, Reserva, ReservaAdicional
from users.models import CadastroPendente, ReinicioSenha


def _contas_de_cliente():
    return get_user_model().objects.filter(is_staff=False, is_superuser=False)


def o_que_sera_apagado():
    """[(descrição, queryset)] na ordem em que podem ser apagados."""
    contas = _contas_de_cliente()
    return [
        ("Aceites de documentos", Aceite.objects.all()),
        ("Histórico", Registro.objects.all()),
        ("Pagamentos", Pagamento.objects.all()),
        ("Pedidos de alteração", PedidoAlteracao.objects.all()),
        ("Adicionais escolhidos nas reservas", ReservaAdicional.objects.all()),
        ("Reservas", Reserva.objects.all()),
        ("Clientes", Cliente.objects.all()),
        ("Cadastros não concluídos", CadastroPendente.objects.all()),
        ("Pedidos de nova senha", ReinicioSenha.objects.filter(user__in=contas)),
        ("Contas de cliente (login)", contas),
    ]


class Command(BaseCommand):
    help = "Apaga reservas, clientes e histórico de teste (mantém as configurações)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirmar", action="store_true",
            help="Apaga de verdade. Sem isso, só mostra o que seria apagado.",
        )

    def handle(self, *args, **opcoes):
        confirmar = opcoes["confirmar"]
        grupos = o_que_sera_apagado()

        self.stdout.write("Vai apagar:" if confirmar else "Seria apagado (nada foi apagado ainda):")
        for descricao, consulta in grupos:
            self.stdout.write(f"  {descricao}: {consulta.count()}")

        cupons_usados = Cupom.objects.exclude(uso_atual=0).count()
        self.stdout.write(f"  Cupons com o contador de usos zerado: {cupons_usados}")

        admins = get_user_model().objects.exclude(pk__in=_contas_de_cliente())
        self.stdout.write(
            "Ficam: configuração, documentos, adicionais, cupons, dias bloqueados e os "
            f"administradores ({', '.join(admins.values_list('username', flat=True)) or 'nenhum'})."
        )

        if not confirmar:
            self.stdout.write(self.style.WARNING(
                "Para apagar de verdade, rode de novo com --confirmar (faça o backup antes)."
            ))
            return

        with transaction.atomic(), liberar_exclusao_de_aceites():
            for _, consulta in grupos:
                consulta.delete()
            Cupom.objects.exclude(uso_atual=0).update(uso_atual=0)

        self.stdout.write(self.style.SUCCESS("Dados de teste apagados."))
