"""
Testes dos e-mails da reserva: confirmação após o pagamento aprovado e
aviso de devolução quando o pagamento chega depois do prazo.

Os e-mails saem só depois que a transação termina (on_commit); por isso os
testes usam captureOnCommitCallbacks(execute=True).
"""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from pagamentos.mercadopago import MercadoPagoErro
from pagamentos.test_webhook import ORDER_ID, BaseWebhook, order
from reservas.emails import _reais
from reservas.test_pagamento_criacao import ORDER, BasePagamento


class TesteEmailAposPagamento(BaseWebhook):
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_pagamento_aprovado_envia_confirmacao(self, consultar):
        with self.captureOnCommitCallbacks(execute=True):
            self.avisar()

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]

        self.assertEqual(email.to, ["maria@teste.com"])
        self.assertIn("confirmada", email.subject.lower())
        self.assertIn("LDM-TESTE01", email.body)
        self.assertIn(self.data.strftime("%d/%m/%Y"), email.body)
        self.assertIn("18:00 às 02:00", email.body)
        self.assertIn("R$ 700,00", email.body)
        self.assertIn("minha-conta.html", email.body)

    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_aviso_repetido_nao_envia_dois_emails(self, consultar):
        with self.captureOnCommitCallbacks(execute=True):
            self.avisar()

        with self.captureOnCommitCallbacks(execute=True):
            self.avisar(request_id="req-999")

        self.assertEqual(len(mail.outbox), 1)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="action_required", detalhe="waiting_payment"),
    )
    def test_pagamento_em_andamento_nao_envia_email(self, consultar):
        with self.captureOnCommitCallbacks(execute=True):
            self.avisar()

        self.assertEqual(len(mail.outbox), 0)

    @patch("reservas.emails.EmailMessage.send", side_effect=OSError("smtp fora"))
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_falha_no_email_nao_desfaz_a_confirmacao(self, consultar, enviar):
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.avisar()

        self.assertEqual(resposta.status_code, 200)
        enviar.assert_called_once()
        self.recarregar()
        self.assertEqual(self.reserva.status, self.confirmada)

    @patch("pagamentos.mercadopago.reembolsar_order")
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_pagamento_devolvido_avisa_o_cliente(self, consultar, reembolsar):
        self.reserva.expira_em = timezone.now() - timedelta(minutes=5)
        self.reserva.save(update_fields=["expira_em"])
        self.nova_reserva(
            codigo="LDM-OUTRA01",
            status=self.confirmada,
            expira_em=None,
        )

        with self.captureOnCommitCallbacks(execute=True):
            self.avisar()

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]

        self.assertIn("devolvido", email.subject.lower())
        self.assertIn("LDM-TESTE01", email.body)
        self.assertIn("R$ 700,00", email.body)


class TesteEmailNaCriacao(BasePagamento):
    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_sem_pagamento_online_confirma_e_envia_email(self, criar_order):
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.reservar()

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["maria@teste.com"])
        self.assertIn(resposta.json()["codigo_reserva"], mail.outbox[0].body)

    @override_settings(PAGAMENTO_ONLINE_ATIVO=True)
    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_aguardando_pagamento_ainda_nao_envia_email(self, criar_order):
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.reservar()

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(PAGAMENTO_ONLINE_ATIVO=True)
    @patch(
        "pagamentos.mercadopago.criar_order",
        side_effect=MercadoPagoErro("falhou"),
    )
    def test_reserva_desfeita_nao_envia_email(self, criar_order):
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.reservar()

        self.assertEqual(resposta.status_code, 502)
        self.assertEqual(len(mail.outbox), 0)


class TesteFormatoDosValores(SimpleTestCase):
    def test_reais_no_formato_brasileiro(self):
        self.assertEqual(_reais(Decimal("1140")), "R$ 1.140,00")
        self.assertEqual(_reais(Decimal("700.5")), "R$ 700,50")
        self.assertEqual(_reais(Decimal("12345678.9")), "R$ 12.345.678,90")
