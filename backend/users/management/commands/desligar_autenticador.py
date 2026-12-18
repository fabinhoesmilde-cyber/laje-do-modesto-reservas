"""
Desliga o aplicativo autenticador de um administrador que perdeu o celular
e os códigos de recuperação. Roda na VPS:

    python manage.py desligar_autenticador USUARIO

A próxima entrada dele volta a pedir o código por e-mail. Ele pode ativar
o aplicativo de novo em Configurações > Acesso ao painel.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from config.autenticador import avisar_por_email
from historico.models import Registro
from historico.registro import registrar
from users.models import AutenticadorAdmin, CodigoRecuperacaoAdmin


class Command(BaseCommand):
    help = "Desliga o aplicativo autenticador de um administrador."

    def add_arguments(self, parser):
        parser.add_argument("usuario")

    def handle(self, *args, usuario, **options):
        admin = get_user_model().objects.filter(
            username__iexact=usuario, is_staff=True
        ).first()

        if admin is None:
            raise CommandError(f'Administrador "{usuario}" não encontrado.')

        apagados, _ = AutenticadorAdmin.objects.filter(user=admin).delete()
        CodigoRecuperacaoAdmin.objects.filter(user=admin).delete()

        if not apagados:
            self.stdout.write("Este administrador não tinha o aplicativo ativo.")
            return

        registrar(
            Registro.AUTENTICADOR_DESATIVADO,
            "Aplicativo autenticador desligado pelo servidor "
            "(python manage.py desligar_autenticador).",
            origem=Registro.SISTEMA,
            objeto=admin.get_username(),
        )
        avisar_por_email(
            admin, "Aplicativo autenticador desligado",
            "O aplicativo autenticador da sua entrada no painel foi desligado "
            "pelo servidor. O código de entrada volta a ir por e-mail.",
        )
        self.stdout.write(self.style.SUCCESS(
            f'Aplicativo autenticador de "{admin.get_username()}" desligado.'
        ))
