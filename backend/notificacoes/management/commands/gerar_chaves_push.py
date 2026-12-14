"""
Gera as chaves VAPID das notificações no aparelho (Web Push) e grava no
.env do backend. Rode UMA vez no servidor:

    python manage.py gerar_chaves_push

A chave privada não aparece na tela. Se as chaves já existirem, o comando
não faz nada (trocar as chaves desliga as notificações de todos os
aparelhos, que teriam de ser ligadas de novo).
"""
import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def _b64(dados):
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def gerar_par():
    chave = ec.generate_private_key(ec.SECP256R1())
    privada = chave.private_numbers().private_value.to_bytes(32, "big")
    publica = chave.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64(publica), _b64(privada)


def _ja_tem_chave(texto):
    for linha in texto.splitlines():
        nome, _, valor = linha.strip().partition("=")
        if nome.strip() == "VAPID_PRIVATE_KEY" and valor.strip():
            return True
    return False


class Command(BaseCommand):
    help = "Gera as chaves VAPID (notificações no aparelho) e grava no .env."

    def add_arguments(self, parser):
        parser.add_argument(
            "--arquivo",
            default=str(Path(settings.BASE_DIR) / ".env"),
            help="Arquivo .env (padrão: o .env do backend).",
        )

    def handle(self, *args, **opcoes):
        arquivo = Path(opcoes["arquivo"])
        if not arquivo.exists():
            raise CommandError(f"Não encontrei o arquivo {arquivo}.")

        texto = arquivo.read_text(encoding="utf-8")
        if _ja_tem_chave(texto):
            self.stdout.write("As chaves já existem no .env. Nada foi alterado.")
            return

        publica, privada = gerar_par()
        with arquivo.open("a", encoding="utf-8") as saida:
            if texto and not texto.endswith("\n"):
                saida.write("\n")
            saida.write(
                "\n# Notificações no aparelho (Web Push). Geradas por gerar_chaves_push.\n"
                f"VAPID_PUBLIC_KEY={publica}\n"
                f"VAPID_PRIVATE_KEY={privada}\n"
            )

        self.stdout.write(self.style.SUCCESS(
            f"Chaves gravadas em {arquivo}. Reinicie a API para valerem."
        ))
