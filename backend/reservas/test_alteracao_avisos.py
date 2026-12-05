"""
Avisos da alteração: e-mail ao cliente quando o administrador decide e
a página de retorno do Mercado Pago acompanhando o pagamento da diferença.
A rede é sempre simulada.
"""
from decimal import Decimal
from unittest.mock import patch

from django.core import mail

from pagamentos import mercadopago
from reservas.models import PedidoAlteracao
from reservas.test_alteracao_completa import (
    COBRANCA,
    REEMBOLSO,
    BaseAlteracao,
    order_paga,
)


class TesteEmailDaDecisao(BaseAlteracao):
    def decidir(self, acao):
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.admin(acao)
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(len(mail.outbox), 1)
        return mail.outbox[0]

    def test_aprovada_avisa_o_cliente(self):
        self.pedir({"horas_extras": 2})

        email = self.decidir("aprovar-alteracao")

        self.assertEqual(email.to, ["maria@teste.com"])
        self.assertIn("aprovada", email.subject)
        self.assertIn("APROVADO", email.body)
        self.assertIn("Maria", email.body)
        self.assertNotIn("devolvida", email.body)

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_aprovada_mais_barata_avisa_a_devolucao(self, reembolsar):
        self.pedir({"horas_extras": 0, "adicionais": []})

        email = self.decidir("aprovar-alteracao")

        self.assertIn("R$ 260,00", email.body)
        self.assertIn("será devolvida", email.body)

    def test_rejeitada_avisa_que_nada_mudou(self):
        self.pedir({"horas_extras": 2})

        email = self.decidir("rejeitar-alteracao")

        self.assertIn("não aprovada", email.subject)
        self.assertIn("continua como estava", email.body)
        self.assertNotIn("devolvida", email.body)

    @patch("reservas.alteracao.pagamento_online_ativo", return_value=True)
    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_rejeitada_depois_de_pagar_avisa_a_devolucao(self, *_):
        self.pedir({"horas_extras": 2})
        pedido = PedidoAlteracao.objects.get()
        from pagamentos import confirmacao

        with patch.object(
            mercadopago, "consultar_order",
            return_value=order_paga(pedido.codigo_cobranca, "100.00"),
        ):
            confirmacao.processar_order("ORDALT01")

        email = self.decidir("rejeitar-alteracao")

        self.assertIn("R$ 100,00", email.body)
        self.assertIn("devolvida pelo Mercado Pago", email.body)


@patch("reservas.alteracao.pagamento_online_ativo", return_value=True)
@patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
class TestePaginaDeRetornoDaDiferenca(BaseAlteracao):
    def consultar(self, chave):
        return self.client.get(f"/api/situacao-pagamento/?chave={chave}")

    def test_pagamento_aprovado_aparece_e_vai_ao_administrador(self, *_):
        chave = self.pedir({"horas_extras": 2}).json()["acompanhamento"]
        pedido = PedidoAlteracao.objects.get()

        with patch.object(
            mercadopago, "consultar_order",
            return_value=order_paga(pedido.codigo_cobranca, "100.00"),
        ) as consultar:
            resposta = self.consultar(chave)

        self.assertEqual(resposta.status_code, 200, resposta.content)
        consultar.assert_called_once_with("ORDALT01")
        corpo = resposta.json()
        self.assertEqual(corpo["alteracao"]["situacao"], PedidoAlteracao.PENDENTE)
        self.assertTrue(corpo["alteracao"]["diferenca_paga"])
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "ALTERACAO_SOLICITADA")

    def test_mercado_pago_fora_do_ar_ainda_responde(self, *_):
        chave = self.pedir({"horas_extras": 2}).json()["acompanhamento"]

        with patch.object(
            mercadopago, "consultar_order",
            side_effect=mercadopago.MercadoPagoErro("fora do ar"),
        ):
            resposta = self.consultar(chave)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["alteracao"]["situacao"],
            PedidoAlteracao.AGUARDANDO_PAGAMENTO,
        )

    def test_pedido_ja_decidido_nao_consulta_de_novo(self, *_):
        chave = self.pedir({"horas_extras": 2}).json()["acompanhamento"]
        PedidoAlteracao.objects.update(situacao=PedidoAlteracao.REJEITADO)

        with patch.object(mercadopago, "consultar_order") as consultar:
            resposta = self.consultar(chave)

        self.assertEqual(resposta.status_code, 200)
        consultar.assert_not_called()
