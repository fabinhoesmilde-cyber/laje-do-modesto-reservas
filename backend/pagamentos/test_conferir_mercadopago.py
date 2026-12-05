"""Comando conferir_mercadopago (sem chamar o Mercado Pago de verdade)."""
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from pagamentos.mercadopago import MercadoPagoErro, conta_do_token

CONTA = {"id": 123, "nickname": "LAJEDOMODESTO", "email": "vendedor@exemplo.com", "site_id": "MLB"}


@override_settings(
    MERCADOPAGO_ACCESS_TOKEN="APP_USR-000-segredo",
    MERCADOPAGO_WEBHOOK_SECRET="assinatura",
    PAGAMENTO_ONLINE_ATIVO=True,
)
class TesteConferirMercadoPago(TestCase):
    def rodar(self):
        saida = StringIO()
        call_command("conferir_mercadopago", stdout=saida)
        return saida.getvalue()

    @mock.patch("pagamentos.mercadopago._enviar", return_value=CONTA)
    def test_mostra_a_conta_e_nao_mostra_o_token(self, enviar):
        texto = self.rodar()
        enviar.assert_called_once_with("GET", "/users/me")
        self.assertIn("vendedor@exemplo.com", texto)
        self.assertIn("LAJEDOMODESTO", texto)
        self.assertIn("Tudo certo", texto)
        self.assertNotIn("segredo", texto)

    @mock.patch("pagamentos.mercadopago._enviar",
                return_value={**CONTA, "nickname": "TESTUSER123", "email": "test_user_1@testuser.com"})
    def test_avisa_conta_de_teste(self, _):
        self.assertIn("conta de TESTE", self.rodar())

    @override_settings(MERCADOPAGO_WEBHOOK_SECRET="")
    @mock.patch("pagamentos.mercadopago._enviar", return_value=CONTA)
    def test_avisa_webhook_sem_assinatura(self, _):
        self.assertIn("MERCADOPAGO_WEBHOOK_SECRET está vazio", self.rodar())

    @override_settings(MERCADOPAGO_ACCESS_TOKEN="TEST-000")
    @mock.patch("pagamentos.mercadopago._enviar", return_value=CONTA)
    def test_avisa_token_de_teste(self, _):
        self.assertIn("TEST-", self.rodar())

    @override_settings(MERCADOPAGO_ACCESS_TOKEN="")
    def test_sem_token(self):
        with self.assertRaises(CommandError):
            self.rodar()

    @mock.patch("pagamentos.mercadopago._enviar", side_effect=MercadoPagoErro("recusou (HTTP 401)."))
    def test_token_recusado(self, _):
        with self.assertRaises(CommandError):
            self.rodar()

    @mock.patch("pagamentos.mercadopago._enviar", return_value=CONTA)
    def test_conta_do_token(self, _):
        self.assertEqual(conta_do_token()["pais"], "MLB")
