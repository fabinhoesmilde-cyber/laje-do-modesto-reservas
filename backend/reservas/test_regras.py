from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase

from reservas.regras import calcular_cancelamento


class TesteCalcularCancelamento(SimpleTestCase):
    def setUp(self):
        self.hoje = date(2026, 11, 13)
        self.total = Decimal("700.00")

    def calcular(self, dias_ate_o_evento):
        data_evento = date.fromordinal(
            self.hoje.toordinal() + dias_ate_o_evento
        )
        return calcular_cancelamento(data_evento, self.total, self.hoje)

    def test_muito_antes_do_evento_nao_cobra_taxa(self):
        resultado = self.calcular(30)
        self.assertTrue(resultado["dentro_do_prazo"])
        self.assertEqual(resultado["taxa"], Decimal("0.00"))
        self.assertEqual(resultado["reembolso"], Decimal("700.00"))

    def test_exatamente_7_dias_antes_ainda_e_gratis(self):
        resultado = self.calcular(7)
        self.assertTrue(resultado["dentro_do_prazo"])
        self.assertEqual(resultado["taxa"], Decimal("0.00"))

    def test_6_dias_antes_cobra_20_por_cento(self):
        resultado = self.calcular(6)
        self.assertFalse(resultado["dentro_do_prazo"])
        self.assertEqual(resultado["taxa"], Decimal("140.00"))
        self.assertEqual(resultado["reembolso"], Decimal("560.00"))

    def test_no_dia_do_evento_cobra_taxa(self):
        resultado = self.calcular(0)
        self.assertFalse(resultado["dentro_do_prazo"])
        self.assertEqual(resultado["taxa"], Decimal("140.00"))

    def test_sem_informar_hoje_usa_a_data_local(self):
        with patch(
            "reservas.regras.timezone.localdate",
            return_value=date(2026, 11, 13),
        ):
            gratis = calcular_cancelamento(
                date(2026, 11, 20), self.total
            )
            com_taxa = calcular_cancelamento(
                date(2026, 11, 19), self.total
            )

        self.assertTrue(gratis["dentro_do_prazo"])
        self.assertFalse(com_taxa["dentro_do_prazo"])

    def test_taxa_arredonda_para_centavos(self):
        self.total = Decimal("333.33")
        resultado = self.calcular(3)
        self.assertEqual(resultado["taxa"], Decimal("66.67"))
        self.assertEqual(resultado["reembolso"], Decimal("266.66"))

class TesteDireitoDeArrependimento(SimpleTestCase):
    """Art. 49 do CDC: em até 7 dias da contratação, cancelamento grátis."""

    total = Decimal("700.00")

    def calcular(self, evento, hoje, contratado):
        return calcular_cancelamento(
            evento, self.total, hoje=hoje, contratado_em=contratado
        )

    def test_tabela_dos_exemplos(self):
        # Festa no dia 30. (contratou, cancelou) -> taxa
        casos = [
            (1, 5, "0.00"),     # longe do evento: grátis (regra de sempre)
            (1, 26, "140.00"),  # perto do evento e fora dos 7 dias: 20%
            (20, 25, "0.00"),   # perto do evento, 5 dias da contratação: grátis
            (26, 29, "0.00"),   # perto do evento, 3 dias da contratação: grátis
        ]
        for contratou, cancelou, taxa in casos:
            with self.subTest(contratou=contratou, cancelou=cancelou):
                r = self.calcular(
                    date(2026, 11, 30), date(2026, 11, cancelou), date(2026, 11, contratou)
                )
                self.assertEqual(r["taxa"], Decimal(taxa))
                self.assertEqual(r["reembolso"], self.total - Decimal(taxa))

    def test_setimo_dia_ainda_vale_e_o_oitavo_nao(self):
        evento = date(2026, 11, 30)
        setimo = self.calcular(evento, date(2026, 11, 27), date(2026, 11, 20))
        oitavo = self.calcular(evento, date(2026, 11, 28), date(2026, 11, 20))
        self.assertTrue(setimo["arrependimento"])
        self.assertEqual(setimo["taxa"], Decimal("0.00"))
        self.assertFalse(oitavo["arrependimento"])
        self.assertEqual(oitavo["taxa"], Decimal("140.00"))

    def test_marca_arrependimento_so_quando_e_ele_que_isenta(self):
        longe = self.calcular(date(2026, 12, 30), date(2026, 11, 2), date(2026, 11, 1))
        self.assertTrue(longe["dentro_do_prazo"])
        self.assertFalse(longe["arrependimento"])

    def test_sem_data_de_contratacao_vale_so_a_antecedencia(self):
        r = calcular_cancelamento(date(2026, 11, 30), self.total, hoje=date(2026, 11, 28))
        self.assertFalse(r["arrependimento"])
        self.assertEqual(r["taxa"], Decimal("140.00"))
