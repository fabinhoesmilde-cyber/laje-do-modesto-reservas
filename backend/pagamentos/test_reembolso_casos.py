"""
Devolução: casos de borda que mexem com dinheiro (rede sempre simulada).
"""
from decimal import Decimal
from unittest.mock import patch

from pagamentos import reembolso
from pagamentos.test_reembolso import REEMBOLSO, BaseReembolso


@patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
class TesteCasosDeDevolucao(BaseReembolso):
    def test_valor_zero_nao_chama_o_mercado_pago(self, reembolsar):
        reserva = self.reserva()
        self.pago(reserva, "1000.00")

        resultado = reembolso.devolver(reserva, Decimal("0"), "teste:0")

        self.assertEqual(resultado["automatico"], Decimal("0.00"))
        self.assertEqual(resultado["manual"], Decimal("0.00"))
        reembolsar.assert_not_called()

    def test_para_quando_o_valor_ja_foi_coberto(self, reembolsar):
        reserva = self.reserva()
        self.pago(reserva, "500.00", order="ORDANT", payment="PAYANT",
                  minutos_atras=60)
        self.pago(reserva, "500.00", order="ORDNOV", payment="PAYNOV",
                  minutos_atras=5)

        resultado = reembolso.devolver(reserva, Decimal("300.00"), "teste:2")

        self.assertEqual(resultado["automatico"], Decimal("300.00"))
        reembolsar.assert_called_once()
        self.assertEqual(reembolsar.call_args.args[0], "ORDNOV")

    def test_pula_pagamento_sem_saldo(self, reembolsar):
        reserva = self.reserva()
        esgotado = self.pago(reserva, "400.00", order="ORDESG", minutos_atras=5)
        esgotado.valor_reembolsado = Decimal("400.00")
        esgotado.status_pagamento = "REEMBOLSADO_PARCIAL"  # gravado assim por engano
        esgotado.save()
        self.pago(reserva, "600.00", order="ORDOK", minutos_atras=60)

        resultado = reembolso.devolver(reserva, Decimal("100.00"), "teste:3")

        self.assertEqual(resultado["automatico"], Decimal("100.00"))
        self.assertEqual(reembolsar.call_args.args[0], "ORDOK")

    def test_devolver_o_resto_de_um_pagamento_ja_devolvido_em_parte(
        self, reembolsar
    ):
        reserva = self.reserva()
        pagamento = self.pago(reserva, "960.00")
        pagamento.valor_reembolsado = Decimal("200.00")
        pagamento.status_pagamento = "REEMBOLSADO_PARCIAL"
        pagamento.save()

        devolvido = reembolso.devolver_pagamento(pagamento, "teste:4")

        self.assertEqual(devolvido, Decimal("760.00"))
        self.assertEqual(reembolsar.call_args.kwargs["valor"], Decimal("760.00"))
        self.assertEqual(reembolsar.call_args.kwargs["payment_id"], "PAY01A")
        pagamento.refresh_from_db()
        self.assertEqual(pagamento.status_pagamento, "REEMBOLSADO")
        self.assertEqual(pagamento.valor_reembolsado, Decimal("960.00"))

    def test_pagamento_ja_devolvido_por_inteiro_nao_devolve_de_novo(
        self, reembolsar
    ):
        reserva = self.reserva()
        pagamento = self.pago(reserva, "960.00")
        pagamento.valor_reembolsado = Decimal("960.00")
        pagamento.status_pagamento = "REEMBOLSADO"
        pagamento.save()

        self.assertEqual(
            reembolso.devolver_pagamento(pagamento, "teste:5"), Decimal("0.00")
        )
        reembolsar.assert_not_called()
