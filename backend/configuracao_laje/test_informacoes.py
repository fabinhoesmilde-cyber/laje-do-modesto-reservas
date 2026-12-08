"""Informações da laje (painel) e o contato no rodapé dos e-mails."""
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase

from config.autenticacao import novo_token
from configuracao_laje.contato import assinatura, com_assinatura
from configuracao_laje.models import ConfiguracaoReserva
from historico.models import Registro

URL = "/api/configuracao-laje/reserva/"


class TesteInformacoesDaLaje(TestCase):
    def setUp(self):
        admin = User.objects.create_user("admin", password="x", is_staff=True)
        self.token = novo_token(admin).key

    def salvar(self, dados, token=None):
        cabecalho = {"HTTP_AUTHORIZATION": f"Token {token or self.token}"} if token != "" else {}
        return self.client.put(URL, dados, content_type="application/json", **cabecalho)

    def test_admin_salva_e_le_as_informacoes(self):
        resposta = self.salvar({
            "nome_laje": "Laje do Modesto",
            "telefone": "(21) 99999-0000",
            "email_contato": "contato@laje.com",
            "endereco": "Rua A, 10",
        })
        self.assertEqual(resposta.status_code, 200)

        dados = self.client.get(URL).json()
        self.assertEqual(dados["telefone"], "(21) 99999-0000")
        self.assertEqual(dados["email_contato"], "contato@laje.com")

    def test_salvar_informacoes_nao_mexe_nos_valores(self):
        ConfiguracaoReserva.objects.create(valor_base="800.00")
        self.salvar({"telefone": "21 3333-3333"})
        config = ConfiguracaoReserva.objects.get(pk=1)
        self.assertEqual(str(config.valor_base), "800.00")

    def test_email_invalido_e_recusado(self):
        resposta = self.salvar({"email_contato": "nao-e-email"})
        self.assertEqual(resposta.status_code, 400)

    def test_sem_login_nao_salva(self):
        resposta = self.salvar({"telefone": "1"}, token="")
        self.assertIn(resposta.status_code, (401, 403))

    def test_historico_diz_informacoes_da_laje(self):
        self.salvar({"telefone": "(21) 98888-7777"})
        registro = Registro.objects.latest("id")
        self.assertEqual(registro.objeto, "Informações da laje")


class TesteAssinaturaDosEmails(TestCase):
    def test_sem_configuracao_fica_so_o_nome(self):
        self.assertTrue(assinatura().endswith("Laje do Modesto"))

    def test_campos_preenchidos_aparecem(self):
        ConfiguracaoReserva.objects.create(
            telefone="(21) 99999-0000", email_contato="contato@laje.com",
            endereco="Rua A, 10",
        )
        texto = com_assinatura("Olá!")
        self.assertIn("Telefone / WhatsApp: (21) 99999-0000", texto)
        self.assertIn("E-mail: contato@laje.com", texto)
        self.assertIn("Endereço: Rua A, 10", texto)
        self.assertTrue(texto.startswith("Olá!"))

    def test_campo_vazio_nao_aparece(self):
        ConfiguracaoReserva.objects.create(telefone="21 3333-3333")
        self.assertNotIn("E-mail:", assinatura())
        self.assertNotIn("Endereço:", assinatura())

    def test_email_de_cadastro_sai_com_o_contato(self):
        from users.servicos import enviar_email_confirmacao

        ConfiguracaoReserva.objects.create(telefone="(21) 97777-6666")
        enviar_email_confirmacao("cliente@teste.com", "Ana", "abc")
        self.assertIn("(21) 97777-6666", mail.outbox[0].body)
