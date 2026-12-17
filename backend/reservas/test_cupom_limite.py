"""
Limite de usos do cupom: com pagamento online, quem ainda não pagou
também ocupa uma vaga, e cada cliente usa o mesmo cupom uma vez.
"""
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from reservas.models import Reserva, StatusReserva
from reservas.test_pagamento_criacao import ORDER, BasePagamento


def cliente(n):
    return {
        "nome": f"Cliente {n}",
        "cpf": f"1234567890{n}",
        "email": f"cliente{n}@teste.com",
    }


@override_settings(PAGAMENTO_ONLINE_ATIVO=True)
@patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
class TesteLimiteDoCupomComPagamento(BasePagamento):

    def setUp(self):
        super().setUp()
        self.cupom = self.criar_cupom("50.00")
        self.cupom.uso_maximo = 1
        self.cupom.save()

    def reservar_em(self, dias, n, **extra):
        self.data = timezone.localdate() + timedelta(days=dias)
        return self.reservar(cupom_codigo="PAGAMENTO", **cliente(n), **extra)

    def test_ultimo_uso_reservado_por_quem_ainda_nao_pagou(self, criar):
        self.assertEqual(self.reservar_em(40, 1).status_code, 201)

        resposta = self.reservar_em(41, 2)

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("limite", resposta.json()["erro"])
        self.assertEqual(Reserva.objects.count(), 1)

    def test_validar_cupom_tambem_conta_quem_nao_pagou(self, criar):
        self.reservar_em(40, 1)

        resposta = self.client.post(
            "/api/validar-cupom/",
            {"cupom_codigo": "PAGAMENTO", "subtotal": "700"},
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 400)

    def test_vaga_volta_quando_o_prazo_de_pagamento_vence(self, criar):
        self.reservar_em(40, 1)
        Reserva.objects.update(
            expira_em=timezone.now() - timedelta(minutes=1),
            pagamento_order_id="ORDANTIGA",
        )

        self.assertEqual(self.reservar_em(41, 2).status_code, 201)

    def test_mesmo_cliente_nao_usa_o_cupom_duas_vezes(self, criar):
        self.cupom.uso_maximo = 10
        self.cupom.save()
        self.reservar_em(40, 1)
        Reserva.objects.update(
            status=StatusReserva.objects.get(nome="CONFIRMADA"),
            expira_em=None,
            pagamento_order_id="ORDANTIGA",
        )

        resposta = self.reservar_em(41, 1)

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("já usou", resposta.json()["erro"])


@override_settings(PAGAMENTO_ONLINE_ATIVO=True)
@patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
class TesteUmaPendentePorCliente(BasePagamento):

    def test_segunda_reserva_devolve_a_pendente(self, criar):
        primeira = self.reservar()
        self.data = self.data + timedelta(days=7)

        segunda = self.reservar()

        self.assertEqual(segunda.status_code, 200)
        self.assertTrue(segunda.json()["reaproveitada"])
        self.assertEqual(
            segunda.json()["codigo_reserva"],
            primeira.json()["codigo_reserva"],
        )
        self.assertEqual(Reserva.objects.count(), 1)
