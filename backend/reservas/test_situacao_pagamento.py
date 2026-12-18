"""
Testes da página de retorno do pagamento (situação da reserva pela chave
de acompanhamento) e da expiração automática das reservas não pagas.
"""
from datetime import date, time, timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from clientes.models import Cliente
from pagamentos import mercadopago
from pagamentos.mercadopago import MercadoPagoErro
from reservas.models import Reserva, StatusReserva
from reservas.pagamento_reserva import (
    chave_de_acompanhamento,
    expirar_vencidas,
    reserva_da_chave,
)
from reservas.test_pagamento_criacao import ORDER, BasePagamento

URL = "/api/situacao-pagamento/"
ORDER_ID = "ORD01RETORNO"


def order(status="action_required", detalhe="waiting_payment",
          referencia="LDM-RETORNO1"):
    return mercadopago.interpretar_order({
        "id": ORDER_ID,
        "external_reference": referencia,
        "status": status,
        "status_detail": detalhe,
        "total_amount": "700.00",
        "total_paid_amount": "700.00" if status == "processed" else "0.00",
        "transactions": {"payments": [{"payment_method": {"type": "credit_card"}}]},
    })


class BaseSituacao(TestCase):
    def setUp(self):
        cache.clear()

        for nome in ("CONFIRMADA", "CANCELADA"):
            StatusReserva.objects.get_or_create(nome=nome)

        self.aguardando = StatusReserva.objects.get(nome="AGUARDANDO_PAGAMENTO")
        self.confirmada = StatusReserva.objects.get(nome="CONFIRMADA")

        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="12345678901",
            telefone="21999999999",
            email="maria@teste.com",
        )

        self.reserva = self.nova_reserva("LDM-RETORNO1", ORDER_ID)

    def nova_reserva(self, codigo, order_id=None, status=None,
                     expira_em="padrao", dias=45):
        if expira_em == "padrao":
            expira_em = timezone.now() + timedelta(minutes=30)

        return Reserva.objects.create(
            cliente=self.cliente,
            status=status or self.aguardando,
            data_reserva=date.today() + timedelta(days=dias),
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
            codigo_reserva=codigo,
            pagamento_order_id=order_id,
            pagamento_link="https://www.mercadopago.com.br/checkout/teste",
            expira_em=expira_em,
        )

    def consultar(self, chave=None):
        if chave is None:
            chave = chave_de_acompanhamento(self.reserva)

        return self.client.get(URL, {"chave": chave})


class TesteChaveDeAcompanhamento(BaseSituacao):
    def test_chave_leva_a_reserva_certa(self):
        chave = chave_de_acompanhamento(self.reserva)

        self.assertEqual(reserva_da_chave(chave), self.reserva)

    def test_chave_alterada_nao_vale(self):
        chave = chave_de_acompanhamento(self.reserva)

        self.assertIsNone(reserva_da_chave(chave[:-2] + "xx"))

    def test_codigo_sem_assinatura_nao_vale(self):
        self.assertIsNone(reserva_da_chave("LDM-RETORNO1"))
        self.assertIsNone(reserva_da_chave(""))
        self.assertIsNone(reserva_da_chave(None))
        self.assertIsNone(reserva_da_chave("x" * 500))

    @patch("reservas.pagamento_reserva.VALIDADE_ACOMPANHAMENTO_SEGUNDOS", -1)
    def test_chave_vencida_nao_vale(self):
        chave = chave_de_acompanhamento(self.reserva)

        self.assertIsNone(reserva_da_chave(chave))


class TesteSituacaoPagamento(BaseSituacao):
    def test_sem_chave_ou_chave_falsa_responde_404(self):
        self.assertEqual(self.client.get(URL).status_code, 404)
        self.assertEqual(self.consultar("inventada").status_code, 404)

    def test_somente_get(self):
        self.assertEqual(self.client.post(URL).status_code, 405)

    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_aguardando_mostra_link_e_prazo(self, consultar):
        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo_reserva"], "LDM-RETORNO1")
        self.assertEqual(corpo["status"], "AGUARDANDO_PAGAMENTO")
        self.assertTrue(corpo["pagamento"]["necessario"])
        self.assertEqual(
            corpo["pagamento"]["link"],
            "https://www.mercadopago.com.br/checkout/teste",
        )
        self.assertNotIn("acompanhamento", corpo["pagamento"])
        consultar.assert_called_once_with(ORDER_ID)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="processed", detalhe="accredited"),
    )
    def test_confere_no_mercado_pago_e_confirma(self, consultar):
        corpo = self.consultar().json()

        self.assertEqual(corpo["status"], "CONFIRMADA")
        self.assertFalse(corpo["pagamento"]["necessario"])

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status, self.confirmada)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        side_effect=MercadoPagoErro("fora do ar"),
    )
    def test_mercado_pago_fora_do_ar_ainda_responde(self, consultar):
        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["status"], "AGUARDANDO_PAGAMENTO")

    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_prazo_vencido_aparece_como_expirada(self, consultar):
        self.reserva.expira_em = timezone.now() - timedelta(minutes=1)
        self.reserva.save(update_fields=["expira_em"])

        corpo = self.consultar().json()

        self.assertEqual(corpo["status"], "EXPIRADA")
        self.assertFalse(corpo["pagamento"]["necessario"])

    @patch("pagamentos.mercadopago.consultar_order")
    def test_reserva_confirmada_nao_consulta_o_mercado_pago(self, consultar):
        self.reserva.status = self.confirmada
        self.reserva.expira_em = None
        self.reserva.save(update_fields=["status", "expira_em"])

        corpo = self.consultar().json()

        self.assertEqual(corpo["status"], "CONFIRMADA")
        consultar.assert_not_called()

    @patch("pagamentos.mercadopago.consultar_order")
    def test_confirmada_traz_detalhes_sem_dados_pessoais(self, consultar):
        self.reserva.status = self.confirmada
        self.reserva.expira_em = None
        self.reserva.quantidade_convidados = 60
        self.reserva.save(
            update_fields=["status", "expira_em", "quantidade_convidados"]
        )

        corpo = self.consultar().json()
        detalhes = corpo["confirmacao"]

        self.assertEqual(detalhes["convidados"], 60)
        self.assertTrue(detalhes["itens"])
        self.assertIn("laje", detalhes)
        texto = str(detalhes)
        for dado in ("Maria", "12345678901", "maria@teste.com", "21999999999"):
            self.assertNotIn(dado, texto)

    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_aguardando_nao_traz_detalhes_da_confirmacao(self, consultar):
        self.assertNotIn("confirmacao", self.consultar().json())

    @patch("pagamentos.mercadopago.consultar_order")
    def test_resposta_nao_traz_dados_pessoais(self, consultar):
        consultar.return_value = order()

        corpo = self.consultar().json()

        for campo in ("cpf", "email", "telefone", "nome", "cliente"):
            self.assertNotIn(campo, corpo)


class TesteExpiracaoAutomatica(BaseSituacao):
    def test_marca_somente_as_vencidas(self):
        vencida = self.nova_reserva(
            "LDM-VENCIDA1",
            expira_em=timezone.now() - timedelta(minutes=1),
            dias=50,
        )
        confirmada = self.nova_reserva(
            "LDM-CONFIRM1", status=self.confirmada, expira_em=None, dias=55
        )

        self.assertEqual(expirar_vencidas(), 1)

        vencida.refresh_from_db()
        confirmada.refresh_from_db()
        self.reserva.refresh_from_db()

        self.assertEqual(vencida.status.nome, "EXPIRADA")
        self.assertEqual(confirmada.status, self.confirmada)
        self.assertEqual(self.reserva.status, self.aguardando)

    def test_comando_expirar_reservas(self):
        self.nova_reserva(
            "LDM-VENCIDA2",
            expira_em=timezone.now() - timedelta(minutes=1),
            dias=50,
        )
        saida = StringIO()

        call_command("expirar_reservas", stdout=saida)

        self.assertIn("Reservas expiradas agora: 1", saida.getvalue())


@override_settings(PAGAMENTO_ONLINE_ATIVO=True)
class TesteCriacaoDevolveChave(BasePagamento):
    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_criar_reserva_devolve_chave_de_acompanhamento(self, criar_order):
        resposta = self.reservar()

        self.assertEqual(resposta.status_code, 201)
        corpo = resposta.json()
        chave = corpo["pagamento"]["acompanhamento"]

        reserva = reserva_da_chave(chave)
        self.assertEqual(reserva.codigo_reserva, corpo["codigo_reserva"])
