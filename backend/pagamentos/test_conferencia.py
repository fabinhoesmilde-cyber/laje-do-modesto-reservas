"""
Conferência periódica das cobranças (tarefas_periodicas).

A rede é sempre simulada: consultar_order é trocado por respostas prontas.
"""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from pagamentos import conferencia
from pagamentos.mercadopago import MercadoPagoErro
from pagamentos.models import Pagamento
from pagamentos.test_webhook import ORDER_ID, BaseWebhook, order
from reservas.models import Reserva

LIGADO = dict(PAGAMENTO_ONLINE_ATIVO=True, MERCADOPAGO_ACCESS_TOKEN="TEST-token")
CONSULTA = "pagamentos.mercadopago.consultar_order"


def envelhecer(reserva, minutos=10):
    """criado_em é auto_now_add: muda direto no banco."""
    Reserva.objects.filter(pk=reserva.pk).update(
        criado_em=timezone.now() - timedelta(minutes=minutos)
    )


@override_settings(**LIGADO)
class TesteQuaisOrdersConferir(BaseWebhook):
    def test_cobranca_recem_criada_espera(self):
        self.assertEqual(conferencia.orders_para_conferir(), [])

    def test_cobranca_pendente_entra(self):
        envelhecer(self.reserva)
        self.assertEqual(conferencia.orders_para_conferir(), [ORDER_ID])

    def test_expirada_recente_entra_e_antiga_nao(self):
        recente = self.nova_reserva(
            "LDM-TESTE02", order_id="ORD-RECENTE", status=self.expirada,
            expira_em=timezone.now() - timedelta(hours=2),
        )
        antiga = self.nova_reserva(
            "LDM-TESTE03", order_id="ORD-ANTIGA", status=self.expirada,
            expira_em=timezone.now() - timedelta(days=3),
        )
        envelhecer(recente, 200)
        envelhecer(antiga, 5000)

        ids = conferencia.orders_para_conferir()
        self.assertIn("ORD-RECENTE", ids)
        self.assertNotIn("ORD-ANTIGA", ids)

    def test_confirmada_nao_entra(self):
        self.reserva.status = self.confirmada
        self.reserva.save()
        envelhecer(self.reserva)
        self.assertEqual(conferencia.orders_para_conferir(), [])


@override_settings(**LIGADO)
class TesteConferencia(BaseWebhook):
    def setUp(self):
        super().setUp()
        envelhecer(self.reserva)

    def test_pagamento_que_o_webhook_perdeu_confirma_a_reserva(self):
        with patch(CONSULTA, return_value=order()):
            resultado = conferencia.conferir_pendentes()

        self.recarregar()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")
        self.assertEqual(resultado, {"confirmada": 1})
        self.assertEqual(Pagamento.objects.filter(reserva=self.reserva).count(), 1)

    def test_rodar_de_novo_nao_duplica(self):
        with patch(CONSULTA, return_value=order()):
            conferencia.conferir_pendentes()
            conferencia.conferir_pendentes()

        self.assertEqual(Pagamento.objects.filter(reserva=self.reserva).count(), 1)

    def test_mercado_pago_fora_do_ar_nao_muda_nada(self):
        with patch(CONSULTA, side_effect=MercadoPagoErro("fora do ar")):
            resultado = conferencia.conferir_pendentes()

        self.recarregar()
        self.assertEqual(self.reserva.status.nome, "AGUARDANDO_PAGAMENTO")
        self.assertEqual(resultado, {"erro": 1})

    def test_erro_numa_order_nao_para_as_outras(self):
        outra = self.nova_reserva("LDM-TESTE02", order_id="ORD-OUTRA")
        # Outro dia: no mesmo dia ela seguraria a data da primeira.
        Reserva.objects.filter(pk=outra.pk).update(
            data_reserva=self.data + timedelta(days=7)
        )
        envelhecer(outra, 20)  # mais antiga: é conferida primeiro

        def responder(order_id):
            if order_id == "ORD-OUTRA":
                raise MercadoPagoErro("falhou")
            return order()

        with patch(CONSULTA, side_effect=responder):
            resultado = conferencia.conferir_pendentes()

        self.recarregar()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")
        self.assertEqual(resultado, {"erro": 1, "confirmada": 1})

    @override_settings(PAGAMENTO_ONLINE_ATIVO=False)
    def test_sem_pagamento_online_nao_consulta(self):
        with patch(CONSULTA) as consulta:
            self.assertEqual(conferencia.conferir_pendentes(), {})
        consulta.assert_not_called()

    @override_settings(MERCADOPAGO_ACCESS_TOKEN="")
    def test_sem_token_nao_consulta(self):
        with patch(CONSULTA) as consulta:
            self.assertEqual(conferencia.conferir_pendentes(), {})
        consulta.assert_not_called()


@override_settings(**LIGADO)
class TesteComandoTarefasPeriodicas(BaseWebhook):
    def test_confere_antes_de_expirar(self):
        # Prazo vencido, mas o pagamento foi aprovado: confirma, não expira.
        self.reserva.expira_em = timezone.now() - timedelta(minutes=1)
        self.reserva.save()
        envelhecer(self.reserva, 40)

        saida = StringIO()
        with patch(CONSULTA, return_value=order()):
            call_command("tarefas_periodicas", stdout=saida)

        self.recarregar()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")
        self.assertIn("Pagamentos conferidos: 1", saida.getvalue())

    def test_sem_pagamento_expira(self):
        self.reserva.expira_em = timezone.now() - timedelta(minutes=1)
        self.reserva.save()
        envelhecer(self.reserva, 40)

        saida = StringIO()
        with patch(CONSULTA, return_value=order(status="action_required", detalhe="waiting_transfer")):
            call_command("tarefas_periodicas", stdout=saida)

        self.recarregar()
        self.assertEqual(self.reserva.status.nome, "EXPIRADA")
        self.assertIn("Reservas expiradas agora: 1", saida.getvalue())
