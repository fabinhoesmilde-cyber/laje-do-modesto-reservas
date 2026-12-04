"""
Testes do aviso (webhook) do Mercado Pago.

A rede é sempre simulada: consultar_order e reembolsar_order são trocados
por respostas prontas, no mesmo formato que o Mercado Pago devolve.
"""
from datetime import date, time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from clientes.models import Cliente
from cupons.models import Cupom
from pagamentos import mercadopago
from pagamentos.assinatura import (
    assinatura_valida,
    calcular_assinatura,
    montar_texto_assinado,
)
from pagamentos.mercadopago import MercadoPagoErro
from pagamentos.models import Pagamento
from reservas.models import Reserva, StatusReserva

SEGREDO = "segredo-de-teste"
ORDER_ID = "ORD01TESTE123"
URL = "/api/pagamentos/webhook/"


def order(
    status="processed",
    detalhe="accredited",
    valor="700.00",
    referencia="LDM-TESTE01",
    tipo="bank_transfer",
    order_id=ORDER_ID,
):
    """Resposta do Mercado Pago já interpretada, como consultar_order dá."""
    pago = valor if status == "processed" else "0.00"

    return mercadopago.interpretar_order(
        {
            "id": order_id,
            "external_reference": referencia,
            "status": status,
            "status_detail": detalhe,
            "total_amount": "700.00",
            "total_paid_amount": pago,
            "transactions": {
                "payments": [
                    {
                        "id": "PAY01TESTE",
                        "payment_method": {"type": tipo},
                    }
                ]
            },
        }
    )


@override_settings(MERCADOPAGO_WEBHOOK_SECRET=SEGREDO)
class BaseWebhook(TestCase):
    def setUp(self):
        for nome in ("CONFIRMADA", "CANCELADA"):
            StatusReserva.objects.get_or_create(nome=nome)

        self.aguardando = StatusReserva.objects.get(nome="AGUARDANDO_PAGAMENTO")
        self.expirada = StatusReserva.objects.get(nome="EXPIRADA")
        self.confirmada = StatusReserva.objects.get(nome="CONFIRMADA")

        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="12345678901",
            telefone="21999999999",
            email="maria@teste.com",
        )

        self.data = date.today() + timedelta(days=45)

        self.cupom = Cupom.objects.create(
            codigo="PAGAMENTO",
            tipo_desconto="fixo",
            valor=Decimal("50.00"),
            uso_maximo=5,
            uso_atual=0,
            validade=date.today() + timedelta(days=60),
            ativo=True,
        )

        self.reserva = self.nova_reserva(
            codigo="LDM-TESTE01",
            order_id=ORDER_ID,
            cupom=self.cupom,
        )

    def nova_reserva(self, codigo, order_id=None, status=None, cupom=None,
                     expira_em="padrao"):
        if expira_em == "padrao":
            expira_em = timezone.now() + timedelta(minutes=30)

        return Reserva.objects.create(
            cliente=self.cliente,
            status=status or self.aguardando,
            cupom=cupom,
            data_reserva=self.data,
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal("750.00"),
            valor_desconto=Decimal("50.00"),
            valor_total=Decimal("700.00"),
            codigo_reserva=codigo,
            pagamento_order_id=order_id,
            pagamento_link="https://www.mercadopago.com.br/checkout/teste",
            expira_em=expira_em,
        )

    def avisar(self, order_id=ORDER_ID, tipo="order", segredo=SEGREDO,
               request_id="req-123", assinar=True):
        cabecalhos = {"HTTP_X_REQUEST_ID": request_id}

        if assinar:
            ts = "1764790000"
            v1 = calcular_assinatura(segredo, order_id, request_id, ts)
            cabecalhos["HTTP_X_SIGNATURE"] = f"ts={ts},v1={v1}"

        return self.client.post(
            f"{URL}?data.id={order_id}&type={tipo}",
            {"action": "order.processed", "type": tipo, "data": {"id": order_id}},
            content_type="application/json",
            **cabecalhos,
        )

    def recarregar(self):
        self.reserva.refresh_from_db()
        self.cupom.refresh_from_db()


class TesteSegurancaDoWebhook(BaseWebhook):
    @override_settings(MERCADOPAGO_WEBHOOK_SECRET="")
    @patch("pagamentos.mercadopago.consultar_order")
    def test_sem_assinatura_secreta_configurada_recusa(self, consultar):
        resposta = self.avisar()

        self.assertEqual(resposta.status_code, 503)
        consultar.assert_not_called()

    @patch("pagamentos.mercadopago.consultar_order")
    def test_assinatura_feita_com_outro_segredo_recusa(self, consultar):
        resposta = self.avisar(segredo="segredo-errado")

        self.assertEqual(resposta.status_code, 401)
        consultar.assert_not_called()
        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)

    @patch("pagamentos.mercadopago.consultar_order")
    def test_sem_cabecalho_de_assinatura_recusa(self, consultar):
        resposta = self.avisar(assinar=False)

        self.assertEqual(resposta.status_code, 401)
        consultar.assert_not_called()

    @patch("pagamentos.mercadopago.consultar_order")
    def test_assinatura_de_outra_order_recusa(self, consultar):
        ts = "1764790000"
        v1 = calcular_assinatura(SEGREDO, "ORD01OUTRA", "req-123", ts)

        resposta = self.client.post(
            f"{URL}?data.id={ORDER_ID}&type=order",
            {"type": "order", "data": {"id": ORDER_ID}},
            content_type="application/json",
            HTTP_X_REQUEST_ID="req-123",
            HTTP_X_SIGNATURE=f"ts={ts},v1={v1}",
        )

        self.assertEqual(resposta.status_code, 401)
        consultar.assert_not_called()

    @patch("pagamentos.mercadopago.consultar_order")
    def test_id_com_simbolos_recusa(self, consultar):
        resposta = self.avisar(order_id="ORD1/../x")

        self.assertEqual(resposta.status_code, 401)
        consultar.assert_not_called()

    @patch("pagamentos.mercadopago.consultar_order")
    def test_aviso_de_outro_tipo_e_ignorado(self, consultar):
        resposta = self.avisar(tipo="payment")

        self.assertEqual(resposta.status_code, 200)
        consultar.assert_not_called()

    def test_somente_post(self):
        self.assertEqual(self.client.get(URL).status_code, 405)


class TesteConfirmacaoDoPagamento(BaseWebhook):
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_pagamento_aprovado_confirma_a_reserva(self, consultar):
        resposta = self.avisar()

        self.assertEqual(resposta.status_code, 200)
        consultar.assert_called_once_with(ORDER_ID)

        self.recarregar()
        self.assertEqual(self.reserva.status, self.confirmada)
        self.assertIsNone(self.reserva.expira_em)

        pagamento = Pagamento.objects.get(reserva=self.reserva)
        self.assertEqual(pagamento.status_pagamento, "APROVADO")
        self.assertEqual(pagamento.forma_pagamento, "PIX")
        self.assertEqual(pagamento.valor_pago, Decimal("700.00"))
        self.assertEqual(pagamento.codigo_transacao, ORDER_ID)

    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_cupom_so_conta_uso_na_aprovacao(self, consultar):
        self.assertEqual(self.cupom.uso_atual, 0)

        self.avisar()

        self.recarregar()
        self.assertEqual(self.cupom.uso_atual, 1)

    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_aviso_repetido_nao_confirma_duas_vezes(self, consultar):
        self.avisar()
        segunda = self.avisar(request_id="req-456")

        self.assertEqual(segunda.status_code, 200)
        self.recarregar()
        self.assertEqual(Pagamento.objects.count(), 1)
        self.assertEqual(self.cupom.uso_atual, 1)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(tipo="credit_card"),
    )
    def test_forma_de_pagamento_cartao(self, consultar):
        self.avisar()

        pagamento = Pagamento.objects.get(reserva=self.reserva)
        self.assertEqual(pagamento.forma_pagamento, "CARTAO_CREDITO")

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(valor="10.00"),
    )
    def test_valor_pago_menor_nao_confirma(self, consultar):
        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)
        self.assertFalse(Pagamento.objects.exists())
        self.assertEqual(self.cupom.uso_atual, 0)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(referencia="LDM-OUTRA99"),
    )
    def test_order_de_outra_reserva_nao_confirma(self, consultar):
        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)
        self.assertFalse(Pagamento.objects.exists())

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(order_id="ORD01NAOEXISTE", referencia="LDM-X"),
    )
    def test_order_desconhecida_responde_ok_sem_mudar_nada(self, consultar):
        resposta = self.avisar(order_id="ORD01NAOEXISTE")

        self.assertEqual(resposta.status_code, 200)
        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)
        self.assertFalse(Pagamento.objects.exists())

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="action_required", detalhe="waiting_payment"),
    )
    def test_pagamento_em_andamento_nao_muda_a_reserva(self, consultar):
        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)
        self.assertIsNotNone(self.reserva.expira_em)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="failed", detalhe="rejected"),
    )
    def test_pagamento_recusado_mantem_o_prazo(self, consultar):
        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="canceled", detalhe="canceled"),
    )
    def test_order_cancelada_expira_a_reserva(self, consultar):
        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.expirada)
        self.assertEqual(self.cupom.uso_atual, 0)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="expired", detalhe="expired"),
    )
    def test_order_expirada_expira_a_reserva(self, consultar):
        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.expirada)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        return_value=order(status="canceled", detalhe="canceled"),
    )
    def test_order_cancelada_nao_mexe_em_reserva_confirmada(self, consultar):
        self.reserva.status = self.confirmada
        self.reserva.save(update_fields=["status"])

        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.confirmada)

    @patch(
        "pagamentos.mercadopago.consultar_order",
        side_effect=MercadoPagoErro("fora do ar"),
    )
    def test_mercado_pago_fora_do_ar_pede_nova_tentativa(self, consultar):
        resposta = self.avisar()

        self.assertEqual(resposta.status_code, 500)
        self.recarregar()
        self.assertEqual(self.reserva.status, self.aguardando)


class TestePagamentoDepoisDoPrazo(BaseWebhook):
    def vencer_prazo(self, marcar_expirada=False):
        self.reserva.expira_em = timezone.now() - timedelta(minutes=5)
        if marcar_expirada:
            self.reserva.status = self.expirada
        self.reserva.save(update_fields=["expira_em", "status"])

    @patch("pagamentos.mercadopago.reembolsar_order")
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_dia_ainda_livre_confirma(self, consultar, reembolsar):
        self.vencer_prazo(marcar_expirada=True)

        self.avisar()

        self.recarregar()
        self.assertEqual(self.reserva.status, self.confirmada)
        self.assertIsNone(self.reserva.expira_em)
        reembolsar.assert_not_called()

    @patch("pagamentos.mercadopago.reembolsar_order")
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_dia_ocupado_devolve_o_dinheiro(self, consultar, reembolsar):
        self.vencer_prazo()
        self.nova_reserva(
            codigo="LDM-OUTRA01",
            status=self.confirmada,
            expira_em=None,
        )

        resposta = self.avisar()

        self.assertEqual(resposta.status_code, 200)
        reembolsar.assert_called_once_with(ORDER_ID)

        self.recarregar()
        self.assertEqual(self.reserva.status.nome, "CANCELADA")
        self.assertEqual(self.reserva.valor_reembolso, Decimal("700.00"))
        self.assertEqual(self.reserva.taxa_cancelamento, Decimal("0.00"))
        self.assertIsNotNone(self.reserva.cancelado_em)
        self.assertEqual(self.cupom.uso_atual, 0)

        pagamento = Pagamento.objects.get(reserva=self.reserva)
        self.assertEqual(pagamento.status_pagamento, "REEMBOLSADO")

    @patch(
        "pagamentos.mercadopago.reembolsar_order",
        side_effect=MercadoPagoErro("falhou"),
    )
    @patch("pagamentos.mercadopago.consultar_order", return_value=order())
    def test_reembolso_com_falha_desfaz_e_pede_nova_tentativa(
        self, consultar, reembolsar
    ):
        self.vencer_prazo(marcar_expirada=True)
        self.nova_reserva(
            codigo="LDM-OUTRA01",
            status=self.confirmada,
            expira_em=None,
        )

        resposta = self.avisar()

        self.assertEqual(resposta.status_code, 500)
        self.recarregar()
        self.assertEqual(self.reserva.status, self.expirada)
        self.assertFalse(Pagamento.objects.exists())


class TesteAssinatura(SimpleTestCase):
    def test_texto_assinado_usa_id_em_minusculas(self):
        self.assertEqual(
            montar_texto_assinado("ORD01ABC", "req-1", "123"),
            "id:ord01abc;request-id:req-1;ts:123;",
        )

    def test_texto_assinado_sem_request_id(self):
        self.assertEqual(
            montar_texto_assinado("ORD01ABC", None, "123"),
            "id:ord01abc;ts:123;",
        )

    def test_assinatura_correta_e_aceita(self):
        v1 = calcular_assinatura(SEGREDO, "ORD01ABC", "req-1", "123")

        self.assertTrue(
            assinatura_valida(SEGREDO, f"ts=123,v1={v1}", "req-1", "ORD01ABC")
        )

    def test_cabecalho_com_espacos_e_aceito(self):
        v1 = calcular_assinatura(SEGREDO, "ORD01ABC", "req-1", "123")

        self.assertTrue(
            assinatura_valida(
                SEGREDO, f" ts=123 , v1={v1} ", "req-1", "ORD01ABC"
            )
        )

    def test_ts_alterado_e_recusado(self):
        v1 = calcular_assinatura(SEGREDO, "ORD01ABC", "req-1", "123")

        self.assertFalse(
            assinatura_valida(SEGREDO, f"ts=999,v1={v1}", "req-1", "ORD01ABC")
        )

    def test_cabecalho_incompleto_e_recusado(self):
        self.assertFalse(assinatura_valida(SEGREDO, "ts=123", "r", "ORD1"))
        self.assertFalse(assinatura_valida(SEGREDO, "lixo", "r", "ORD1"))
        self.assertFalse(assinatura_valida(SEGREDO, "", "r", "ORD1"))
        self.assertFalse(assinatura_valida("", "ts=1,v1=a", "r", "ORD1"))
