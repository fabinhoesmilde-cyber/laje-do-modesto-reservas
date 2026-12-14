"""Comando testar_emails: prévia e envio de um exemplo de cada e-mail."""
import os
import tempfile
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from configuracao_laje.models import ConfiguracaoReserva
from reservas.models import Reserva


class TesteTestarEmails(TestCase):
    def rodar(self, *args):
        saida = StringIO()
        call_command("testar_emails", *args, stdout=saida)
        return saida.getvalue()

    def test_previa_mostra_todos_sem_enviar(self):
        texto = self.rodar()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("Confirme seu cadastro", texto)
        self.assertIn("Nova senha", texto)
        self.assertIn("Reserva confirmada", texto)
        self.assertIn("Reserva cancelada", texto)
        self.assertIn("Reserva alterada", texto)
        self.assertIn("Cancelamento confirmado", texto)
        self.assertEqual(texto.count("====="), 28)  # 14 e-mails

    def test_previa_traz_o_rodape_da_configuracao(self):
        ConfiguracaoReserva.objects.create(telefone="(21) 95555-4444")
        self.assertIn("Telefone / WhatsApp: (21) 95555-4444", self.rodar())

    def test_envia_um_de_cada_para_o_endereco(self):
        texto = self.rodar("--para", "teste@exemplo.com")
        self.assertEqual(len(mail.outbox), 14)
        com_pdf = [m for m in mail.outbox if m.attachments]
        self.assertEqual(len(com_pdf), 1)
        self.assertTrue(com_pdf[0].attachments[0][1].startswith(b"%PDF"))
        for msg in mail.outbox:
            self.assertEqual(msg.to, ["teste@exemplo.com"])
            self.assertTrue(msg.subject.startswith("[TESTE] "))
        self.assertIn("Pronto", texto)

    def test_endereco_invalido(self):
        with self.assertRaises(CommandError):
            self.rodar("--para", "nao-e-email")
        self.assertEqual(len(mail.outbox), 0)

    def test_grava_previa_html(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "previa.html")
            self.rodar("--html", caminho)
            with open(caminho, encoding="utf-8") as arquivo:
                conteudo = arquivo.read()
        self.assertIn("Prévia dos e-mails", conteudo)
        self.assertEqual(conteudo.count("<section>"), 14)
        self.assertIn("Anexo:</b> comprovante-LM-EXEMPLO.pdf", conteudo)

    def test_nao_grava_nada_no_banco(self):
        self.rodar("--para", "teste@exemplo.com")
        self.assertEqual(Reserva.objects.count(), 0)
