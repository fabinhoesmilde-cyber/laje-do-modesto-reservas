"""
Testes da devolução automática pelo Mercado Pago (rede sempre simulada).
"""
from datetime import date, time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from pagamentos import reembolso
from pagamentos.mercadopago import MercadoPagoErro
from pagamentos.models import Pagamento
from reservas.apoio_testes import criar_login_do_cliente
from reservas.models import Reserva, StatusReserva
from reservas.apoio_testes import contratada_ha

REEMBOLSO = {"order_id": "x", "status": "refunded", "status_detail": "refunded"}


class BaseReembolso(TestCase):
    def setUp(self):
        self.status = {}
        for nome in (
            "CONFIRMADA", "CANCELADA", "CANCELAMENTO_SOLICITADO",
        ):
            self.status[nome], _ = StatusReserva.objects.get_or_create(nome=nome)

        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="529.982.247-25",
            telefone="21999999999",
            email="maria@teste.com",
        )

    def reserva(self, dias=30, valor="1000.00"):
        return Reserva.objects.create(
            cliente=self.cliente,
            status=self.status["CONFIRMADA"],
            data_reserva=date.today() + timedelta(days=dias),
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal(valor),
            valor_total=Decimal(valor),
        )

    def pago(self, reserva, valor, order="ORD01A", payment="PAY01A",
             minutos_atras=10):
        return Pagamento.objects.create(
            reserva=reserva,
            forma_pagamento="PIX",
            status_pagamento="APROVADO",
            valor_pago=Decimal(valor),
            data_pagamento=timezone.now() - timedelta(minutes=minutos_atras),
            codigo_transacao=order,
            mp_payment_id=payment,
        )


@patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
class TesteDevolver(BaseReembolso):
    def test_valor_total_devolve_a_order_inteira(self, reembolsar):
        reserva = self.reserva()
        pagamento = self.pago(reserva, "1000.00")

        resultado = reembolso.devolver(reserva, Decimal("1000.00"), "teste:1")

        reembolsar.assert_called_once_with("ORD01A", referencia="teste:1")
        self.assertEqual(resultado["automatico"], Decimal("1000.00"))
        self.assertEqual(resultado["manual"], Decimal("0.00"))

        pagamento.refresh_from_db()
        self.assertEqual(pagamento.status_pagamento, "REEMBOLSADO")
        self.assertEqual(pagamento.valor_reembolsado, Decimal("1000.00"))

    def test_parte_do_valor_usa_o_payment_id(self, reembolsar):
        reserva = self.reserva()
        pagamento = self.pago(reserva, "1000.00")

        reembolso.devolver(reserva, Decimal("800.00"), "teste:2")

        reembolsar.assert_called_once_with(
            "ORD01A",
            payment_id="PAY01A",
            valor=Decimal("800.00"),
            referencia="teste:2",
        )
        pagamento.refresh_from_db()
        self.assertEqual(pagamento.status_pagamento, "REEMBOLSADO_PARCIAL")
        self.assertEqual(pagamento.valor_reembolsado, Decimal("800.00"))

    def test_reparte_entre_pagamentos_do_mais_novo_ao_mais_antigo(
        self, reembolsar
    ):
        reserva = self.reserva(valor="1200.00")
        antigo = self.pago(reserva, "1000.00", "ORD01A", "PAY01A", 60)
        novo = self.pago(reserva, "200.00", "ORD01B", "PAY01B", 5)

        resultado = reembolso.devolver(reserva, Decimal("900.00"), "teste:3")

        self.assertEqual(resultado["automatico"], Decimal("900.00"))
        self.assertEqual(reembolsar.call_count, 2)
        self.assertEqual(reembolsar.call_args_list[0].args, ("ORD01B",))
        self.assertEqual(
            reembolsar.call_args_list[1].kwargs["valor"], Decimal("700.00")
        )

        antigo.refresh_from_db()
        novo.refresh_from_db()
        self.assertEqual(novo.status_pagamento, "REEMBOLSADO")
        self.assertEqual(antigo.valor_reembolsado, Decimal("700.00"))

    def test_nunca_devolve_mais_que_o_pago(self, reembolsar):
        reserva = self.reserva()
        self.pago(reserva, "600.00")

        resultado = reembolso.devolver(reserva, Decimal("1000.00"), "teste:4")

        self.assertEqual(resultado["automatico"], Decimal("600.00"))
        self.assertEqual(resultado["manual"], Decimal("400.00"))

    def test_sem_pagamento_online_tudo_fica_manual(self, reembolsar):
        reserva = self.reserva()

        resultado = reembolso.devolver(reserva, Decimal("1000.00"), "teste:5")

        reembolsar.assert_not_called()
        self.assertEqual(resultado["manual"], Decimal("1000.00"))

    def test_pagamento_ja_devolvido_nao_e_usado_de_novo(self, reembolsar):
        reserva = self.reserva()
        pagamento = self.pago(reserva, "1000.00")
        pagamento.status_pagamento = "REEMBOLSADO"
        pagamento.valor_reembolsado = Decimal("1000.00")
        pagamento.save()

        resultado = reembolso.devolver(reserva, Decimal("100.00"), "teste:6")

        reembolsar.assert_not_called()
        self.assertEqual(resultado["manual"], Decimal("100.00"))

    @patch("pagamentos.mercadopago.consultar_order")
    def test_sem_payment_id_consulta_a_order(self, consultar, reembolsar):
        consultar.return_value = {"payment_id": "PAY99"}
        reserva = self.reserva()
        pagamento = self.pago(reserva, "1000.00", payment="")

        reembolso.devolver(reserva, Decimal("100.00"), "teste:7")

        consultar.assert_called_once_with("ORD01A")
        self.assertEqual(reembolsar.call_args.kwargs["payment_id"], "PAY99")
        pagamento.refresh_from_db()
        self.assertEqual(pagamento.mp_payment_id, "PAY99")


class TesteCancelamentoDoCliente(BaseReembolso):
    def setUp(self):
        super().setUp()
        self.cabecalho = criar_login_do_cliente(self.cliente)

    def cancelar(self, reserva):
        return self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **self.cabecalho,
        )

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_dentro_do_prazo_devolve_tudo_na_hora(self, reembolsar):
        reserva = self.reserva(dias=30)
        self.pago(reserva, "1000.00")

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 200, resposta.content)
        reembolsar.assert_called_once()
        corpo = resposta.json()
        self.assertEqual(corpo["status"], "CANCELADA")
        self.assertEqual(
            corpo["devolucao"]["devolvido_automaticamente"], "1000.00"
        )
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CANCELADA")

    @patch(
        "pagamentos.mercadopago.reembolsar_order",
        side_effect=MercadoPagoErro("fora do ar"),
    )
    def test_falha_na_devolucao_nao_cancela(self, reembolsar):
        reserva = self.reserva(dias=30)
        self.pago(reserva, "1000.00")

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 502)
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")
        self.assertIsNone(reserva.taxa_cancelamento)
        self.assertEqual(
            Pagamento.objects.get(reserva=reserva).status_pagamento,
            "APROVADO",
        )

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_fora_do_prazo_so_devolve_quando_o_adm_aprovar(self, reembolsar):
        reserva = self.reserva(dias=3)
        self.pago(reserva, "1000.00")
        contratada_ha(reserva)

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()["status"], "CANCELAMENTO_SOLICITADO")
        reembolsar.assert_not_called()


class TesteAprovacaoDoAdministrador(BaseReembolso):
    def setUp(self):
        super().setUp()
        admin = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.token = Token.objects.create(user=admin)

    def aprovar(self, reserva):
        return self.client.post(
            "/api/aprovar-cancelamento/",
            {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {self.token.key}",
        )

    def pedido_com_taxa(self):
        reserva = self.reserva(dias=3)
        reserva.status = self.status["CANCELAMENTO_SOLICITADO"]
        reserva.taxa_cancelamento = Decimal("200.00")
        reserva.valor_reembolso = Decimal("800.00")
        reserva.save()
        return reserva

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_aprovar_devolve_80_por_cento(self, reembolsar):
        reserva = self.pedido_com_taxa()
        self.pago(reserva, "1000.00")

        resposta = self.aprovar(reserva)

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(reembolsar.call_args.kwargs["valor"], Decimal("800.00"))
        self.assertEqual(
            resposta.json()["devolucao"]["devolvido_automaticamente"], "800.00"
        )
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CANCELADA")

    @patch("pagamentos.mercadopago.reembolsar_order")
    def test_reserva_sem_pagamento_online_avisa_devolucao_manual(
        self, reembolsar
    ):
        reserva = self.pedido_com_taxa()

        resposta = self.aprovar(reserva)

        self.assertEqual(resposta.status_code, 200)
        reembolsar.assert_not_called()
        self.assertIn("manualmente", resposta.json()["mensagem"])
        reserva.refresh_from_db()
        self.assertIn("Devolver manualmente", reserva.observacao)

    @patch(
        "pagamentos.mercadopago.reembolsar_order",
        side_effect=MercadoPagoErro("fora do ar"),
    )
    def test_falha_na_devolucao_mantem_o_pedido(self, reembolsar):
        reserva = self.pedido_com_taxa()
        self.pago(reserva, "1000.00")

        resposta = self.aprovar(reserva)

        self.assertEqual(resposta.status_code, 502)
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CANCELAMENTO_SOLICITADO")
