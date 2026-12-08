"""
Taxa de serviço: valor fixo por reserva, cobrado à parte.

- entra no total depois do cupom (o cupom não a desconta);
- volta inteira no cancelamento grátis e no arrependimento (art. 49 do CDC);
- fora do prazo grátis fica retida e a multa de 20% vale só sobre o resto;
- na reserva do painel é cobrada por padrão, com opção de tirar.
"""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from configuracao_laje.models import ConfiguracaoReserva
from cupons.models import Cupom
from reservas.apoio_testes import postar_reserva
from reservas.emails import _detalhes
from reservas.models import Reserva, StatusReserva
from reservas.regras import calcular_cancelamento
from reservas.test_painel import BasePainel


class TesteCancelamentoComTaxa(SimpleTestCase):
    total = Decimal("720.00")   # 700 da festa + 20 de taxa
    taxa = Decimal("20.00")

    def calcular(self, evento, hoje, contratado=None):
        return calcular_cancelamento(
            evento, self.total, hoje=hoje, contratado_em=contratado,
            taxa_servico=self.taxa,
        )

    def test_prazo_gratis_devolve_tudo_inclusive_a_taxa(self):
        r = self.calcular(date(2026, 12, 30), date(2026, 12, 1), date(2026, 11, 1))
        self.assertEqual(r["taxa"], Decimal("0.00"))
        self.assertEqual(r["taxa_servico_retida"], Decimal("0.00"))
        self.assertEqual(r["reembolso"], Decimal("720.00"))

    def test_arrependimento_devolve_tudo_inclusive_a_taxa(self):
        r = self.calcular(date(2026, 11, 30), date(2026, 11, 28), date(2026, 11, 25))
        self.assertTrue(r["arrependimento"])
        self.assertEqual(r["taxa_servico_retida"], Decimal("0.00"))
        self.assertEqual(r["reembolso"], Decimal("720.00"))

    def test_fora_do_prazo_retem_a_taxa_e_multa_so_sobre_o_resto(self):
        r = self.calcular(date(2026, 11, 30), date(2026, 11, 28), date(2026, 11, 1))
        self.assertFalse(r["dentro_do_prazo"])
        self.assertEqual(r["taxa_servico_retida"], Decimal("20.00"))
        self.assertEqual(r["multa"], Decimal("140.00"))     # 20% de 700
        self.assertEqual(r["taxa"], Decimal("160.00"))      # total retido
        self.assertEqual(r["reembolso"], Decimal("560.00"))

    def test_sem_taxa_a_regra_antiga_nao_muda(self):
        r = calcular_cancelamento(
            date(2026, 11, 30), Decimal("700.00"), hoje=date(2026, 11, 28)
        )
        self.assertEqual(r["taxa"], Decimal("140.00"))
        self.assertEqual(r["taxa_servico_retida"], Decimal("0.00"))


class TesteEmailMostraATaxa(SimpleTestCase):
    def reserva(self, taxa):
        from datetime import time
        return SimpleNamespace(
            codigo_reserva="ABC123", data_reserva=date(2026, 12, 20),
            hora_inicio=time(18, 0), hora_fim=time(2, 0),
            valor_total=Decimal("720.00"), valor_taxa_servico=taxa,
        )

    def test_com_taxa(self):
        self.assertIn("inclui taxa de serviço de R$ 20,00", _detalhes(self.reserva(Decimal("20.00"))))

    def test_sem_taxa(self):
        self.assertNotIn("taxa de serviço", _detalhes(self.reserva(Decimal("0"))))


class TesteReservaDoSiteComTaxa(TestCase):
    def setUp(self):
        cache.clear()
        ConfiguracaoReserva.objects.create(
            valor_base=Decimal("700.00"), valor_hora_extra=Decimal("60.00"),
            taxa_servico=Decimal("20.00"),
        )
        for nome in ("CONFIRMADA", "CANCELADA"):
            StatusReserva.objects.get_or_create(nome=nome)
        self.data = date.today() + timedelta(days=45)

    def reservar(self, **extra):
        corpo = {
            "nome": "Maria Teste", "cpf": "12345678901",
            "telefone": "21999999999", "email": "maria@teste.com",
            "data": self.data.isoformat(), "hora_inicio": "18:00",
            "horas_extras": 0, "convidados": 30, "adicionais": [],
        }
        corpo.update(extra)
        return postar_reserva(self.client, corpo)

    def test_taxa_entra_no_total_e_fica_gravada(self):
        resposta = self.reservar()
        self.assertEqual(resposta.status_code, 201, resposta.content)
        corpo = resposta.json()
        self.assertEqual(corpo["valores"]["valor_total"], "720.00")
        self.assertEqual(corpo["valores"]["valor_taxa_servico"], "20.00")
        reserva = Reserva.objects.get(codigo_reserva=corpo["codigo_reserva"])
        self.assertEqual(reserva.valor_taxa_servico, Decimal("20.00"))

    def test_cupom_nao_desconta_a_taxa(self):
        hoje = date.today()
        Cupom.objects.create(
            codigo="TUDO", tipo_desconto="percentual", valor=Decimal("100"),
            uso_maximo=5, uso_atual=0, data_inicio=hoje - timedelta(days=1),
            data_fim=hoje + timedelta(days=60), validade=hoje + timedelta(days=60),
            ativo=True,
        )
        resposta = self.reservar(cupom_codigo="TUDO")
        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(resposta.json()["valores"]["valor_total"], "20.00")

    def test_taxa_zero_nao_cobra(self):
        ConfiguracaoReserva.objects.update(taxa_servico=Decimal("0"))
        resposta = self.reservar()
        self.assertEqual(resposta.json()["valores"]["valor_total"], "700.00")


class TesteReservaDoPainelComTaxa(BasePainel):
    def setUp(self):
        super().setUp()
        ConfiguracaoReserva.objects.filter(pk=1).update(taxa_servico=Decimal("20.00"))

    def dados(self, **mudancas):
        dados = {
            "simular": True,
            "cliente": {
                "nome": "João Balcão", "cpf": "111.444.777-35",
                "telefone": "21988887777", "email": "joao@teste.com",
            },
            "data": (self.hoje + timedelta(days=20)).isoformat(),
            "hora_inicio": "18:00", "horas_extras": 0, "adicionais": [],
            "convidados": 40, "cobranca": "SEM_COBRANCA",
        }
        dados.update(mudancas)
        return dados

    def simular(self, **mudancas):
        return self.client.post(
            "/api/painel/nova-reserva/", self.dados(**mudancas),
            content_type="application/json", **self.admin,
        ).json()

    def test_cobra_por_padrao(self):
        d = self.simular()
        self.assertEqual(d["valor_taxa_servico"], "20.00")
        self.assertEqual(d["valor_total"], "720.00")

    def test_admin_pode_tirar_a_taxa(self):
        d = self.simular(cobrar_taxa_servico=False)
        self.assertEqual(d["valor_taxa_servico"], "0.00")
        self.assertEqual(d["valor_total"], "700.00")

    def test_desconto_do_admin_nao_alcanca_a_taxa(self):
        d = self.simular(desconto="5000")
        self.assertEqual(d["valor_total"], "20.00")


class TesteConfiguracaoDaTaxa(BasePainel):
    def test_taxa_negativa_e_recusada(self):
        resposta = self.client.put(
            "/api/configuracao-laje/reserva/", {"taxa_servico": "-1"},
            content_type="application/json", **self.admin,
        )
        self.assertEqual(resposta.status_code, 400)

    def test_admin_muda_a_taxa(self):
        resposta = self.client.put(
            "/api/configuracao-laje/reserva/", {"taxa_servico": "35.00"},
            content_type="application/json", **self.admin,
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(ConfiguracaoReserva.objects.get(pk=1).taxa_servico, Decimal("35.00"))
