"""
Alteração de reserva paga com cupom: tirar itens não pode devolver mais
do que o cliente pagou por eles.
"""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from cupons.models import Cupom
from reservas.models import PedidoAlteracao
from reservas.test_alteracao_completa import REEMBOLSO, BaseAlteracao


class TesteAlteracaoComCupom(BaseAlteracao):
    """Reserva do setUp: base 700 + 1 hora (80) + som (180) = 960 bruto."""

    def com_cupom(self, tipo, valor, desconto, maximo=None):
        hoje = date.today()
        cupom = Cupom.objects.create(
            codigo=f"C{tipo}{valor}".upper().replace(".", ""),
            tipo_desconto=tipo, valor=Decimal(valor),
            desconto_maximo=maximo, uso_maximo=10, uso_atual=1,
            data_inicio=hoje - timedelta(days=1),
            data_fim=hoje + timedelta(days=30),
            validade=hoje + timedelta(days=30),
        )
        self.reserva.cupom = cupom
        self.reserva.valor_desconto = Decimal(desconto)
        self.reserva.valor_total = Decimal("960.00") - Decimal(desconto)
        self.reserva.save()

    def test_cupom_de_50_por_cento_nao_devolve_tudo(self):
        self.com_cupom("percentual", "50", "480.00")

        corpo = self.previa({"horas_extras": 0, "adicionais": []}).json()

        # Fica a base com o mesmo cupom: 700 - 50% = 350.
        self.assertEqual(corpo["valor_novo"], "350.00")
        self.assertEqual(corpo["diferenca"], "-130.00")

    def test_cupom_de_10_por_cento(self):
        self.com_cupom("percentual", "10", "96.00")

        corpo = self.previa({"adicionais": []}).json()

        # Tira o som (180): 780 - 10% = 702.
        self.assertEqual(corpo["valor_novo"], "702.00")
        self.assertEqual(corpo["diferenca"], "-162.00")

    def test_cupom_de_valor_fixo_devolve_o_preco_do_item(self):
        self.com_cupom("fixo", "100", "100.00")

        corpo = self.previa({"horas_extras": 0, "adicionais": []}).json()

        self.assertEqual(corpo["valor_novo"], "600.00")
        self.assertEqual(corpo["diferenca"], "-260.00")

    def test_cupom_com_teto_continua_no_teto(self):
        self.com_cupom("percentual", "50", "200.00", maximo=Decimal("200"))

        corpo = self.previa({"adicionais": []}).json()

        # 780 com 50% daria 390, mas o teto do cupom é 200.
        self.assertEqual(corpo["valor_novo"], "580.00")

    def test_cupom_vale_tambem_para_item_novo(self):
        self.com_cupom("percentual", "50", "480.00")

        corpo = self.previa(
            {"adicionais": [self.som.id, self.bolo.id]}
        ).json()

        self.assertEqual(corpo["diferenca"], "75.00")

    def test_trocar_item_segue_a_regra_do_cupom(self):
        self.com_cupom("percentual", "50", "480.00")

        corpo = self.previa({"adicionais": [self.bolo.id]}).json()

        # 700 + 80 + bolo 150 = 930, com 50% = 465.
        self.assertEqual(corpo["valor_novo"], "465.00")

    def test_so_mudar_a_data_mantem_o_desconto(self):
        self.com_cupom("percentual", "50", "480.00")
        Cupom.objects.update(valor=Decimal("10"))

        nova = (self.hoje + timedelta(days=40)).isoformat()
        corpo = self.previa({"nova_data": nova}).json()

        self.assertEqual(corpo["diferenca"], "0.00")

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_aprovar_grava_o_desconto_novo_e_o_pedido_seguinte_bate(
        self, reembolsar
    ):
        self.com_cupom("percentual", "50", "480.00")
        self.pedir({"horas_extras": 0, "adicionais": []})

        resposta = self.admin("aprovar-alteracao")

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(reembolsar.call_args.kwargs["valor"], Decimal("130.00"))
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.valor_total, Decimal("350.00"))
        self.assertEqual(self.reserva.valor_desconto, Decimal("350.00"))

        # Incluir o bolo e depois tirá-lo devolve só os 75 pagos por ele.
        PedidoAlteracao.objects.all().delete()
        self.pedir({"adicionais": [self.bolo.id]})
        self.admin("aprovar-alteracao", "outro-chefe")
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.valor_total, Decimal("425.00"))

        PedidoAlteracao.objects.all().delete()
        corpo = self.previa({"adicionais": []}).json()
        self.assertEqual(corpo["diferenca"], "-75.00")

    def test_pedido_antigo_sem_desconto_gravado_nao_muda_o_desconto(self):
        self.com_cupom("percentual", "50", "480.00")
        self.pedir({"horas_extras": 0, "adicionais": []})
        PedidoAlteracao.objects.update(novo_valor_desconto=None)

        with patch(
            "pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO
        ):
            self.admin("aprovar-alteracao")

        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.valor_desconto, Decimal("480.00"))
