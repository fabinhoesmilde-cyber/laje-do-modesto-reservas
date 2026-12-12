from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from clientes.models import Cliente
from reservas.apoio_testes import criar_login_do_cliente
from reservas.models import Reserva, StatusReserva
from reservas.apoio_testes import contratada_ha


class BaseCancelamento(TestCase):
    def setUp(self):
        self.confirmada = StatusReserva.objects.get_or_create(nome="CONFIRMADA")[0]
        StatusReserva.objects.get_or_create(nome="CANCELAMENTO_SOLICITADO")[0]
        StatusReserva.objects.get_or_create(nome="CANCELADA")[0]

        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="123.456.789-00",
            telefone="21999999999",
            email="maria@teste.com",
        )
        self.login = criar_login_do_cliente(self.cliente)

    def criar_reserva(self, dias_ate_o_evento):
        return Reserva.objects.create(
            cliente=self.cliente,
            status=self.confirmada,
            data_reserva=date.today() + timedelta(days=dias_ate_o_evento),
            hora_inicio="18:00",
            hora_fim="02:00",
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
        )

    def cancelar(self, reserva, com_login=True):
        cabecalho = self.login if com_login else {}
        return self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **cabecalho,
        )


class TesteSolicitarCancelamento(BaseCancelamento):
    def test_dentro_do_prazo_cancela_automaticamente(self):
        reserva = self.criar_reserva(10)

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["status"], "CANCELADA")
        self.assertEqual(resposta.json()["taxa_cancelamento"], "0.00")
        self.assertEqual(resposta.json()["valor_reembolso"], "700.00")

        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CANCELADA")
        self.assertEqual(reserva.taxa_cancelamento, Decimal("0.00"))
        self.assertEqual(reserva.valor_reembolso, Decimal("700.00"))
        self.assertIsNotNone(reserva.cancelado_em)

    def test_exatamente_7_dias_antes_ainda_cancela_automaticamente(self):
        reserva = self.criar_reserva(7)

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.json()["status"], "CANCELADA")

    def test_fora_do_prazo_cobra_taxa_e_aguarda_aprovacao(self):
        reserva = contratada_ha(self.criar_reserva(3))

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["status"], "CANCELAMENTO_SOLICITADO"
        )
        self.assertEqual(resposta.json()["taxa_cancelamento"], "140.00")
        self.assertEqual(resposta.json()["valor_reembolso"], "560.00")

        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CANCELAMENTO_SOLICITADO")
        self.assertEqual(reserva.taxa_cancelamento, Decimal("140.00"))
        self.assertEqual(reserva.valor_reembolso, Decimal("560.00"))
        self.assertIsNone(reserva.cancelado_em)

    def test_reserva_de_data_passada_nao_pode_ser_cancelada(self):
        reserva = self.criar_reserva(-2)

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 400)
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")

    def test_reserva_de_outro_cliente_retorna_404(self):
        outro = Cliente.objects.create(
            nome="Outra Pessoa",
            cpf="111.444.777-35",
            telefone="21988887777",
            email="outra@teste.com",
        )
        alheia = Reserva.objects.create(
            cliente=outro,
            status=self.confirmada,
            data_reserva=date.today() + timedelta(days=10),
            hora_inicio="18:00",
            hora_fim="02:00",
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
        )

        resposta = self.cancelar(alheia)

        self.assertEqual(resposta.status_code, 404)
        alheia.refresh_from_db()
        self.assertEqual(alheia.status.nome, "CONFIRMADA")

    def test_sem_login_nao_cancela(self):
        reserva = self.criar_reserva(10)

        resposta = self.cancelar(reserva, com_login=False)

        self.assertIn(resposta.status_code, (401, 403))
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")

    def test_rotas_publicas_antigas_foram_removidas(self):
        for rota in ("solicitar-cancelamento", "solicitar-alteracao"):
            resposta = self.client.post(
                f"/api/{rota}/",
                {"cpf": "123.456.789-00", "codigo_reserva": "LDM-QUALQUER"},
                content_type="application/json",
            )

            self.assertEqual(resposta.status_code, 404, rota)

    def test_reserva_ja_cancelada_nao_cancela_de_novo(self):
        reserva = self.criar_reserva(10)
        self.cancelar(reserva)

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 400)

class TesteArrependimentoNoCancelamento(BaseCancelamento):
    """Art. 49 do CDC aplicado ao cancelamento pela conta do cliente."""

    def test_reserva_recente_perto_do_evento_cancela_sem_taxa(self):
        reserva = self.criar_reserva(3)  # contratada agora

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()["status"], "CANCELADA")
        self.assertEqual(resposta.json()["taxa_cancelamento"], "0.00")
        self.assertEqual(resposta.json()["valor_reembolso"], "700.00")
        reserva.refresh_from_db()
        self.assertIsNotNone(reserva.cancelado_em)

    def test_contratada_ha_7_dias_ainda_sem_taxa(self):
        reserva = contratada_ha(self.criar_reserva(3), dias=7)
        self.assertEqual(self.cancelar(reserva).json()["status"], "CANCELADA")

    def test_contratada_ha_8_dias_cobra_taxa(self):
        reserva = contratada_ha(self.criar_reserva(3), dias=8)
        resposta = self.cancelar(reserva).json()
        self.assertEqual(resposta["status"], "CANCELAMENTO_SOLICITADO")
        self.assertEqual(resposta["taxa_cancelamento"], "140.00")

    def test_previa_avisa_o_arrependimento(self):
        self.criar_reserva(3)
        previa = self.client.get(
            "/api/cliente/minhas-reservas/", **self.login
        ).json()[0]["previa_cancelamento"]
        self.assertTrue(previa["dentro_do_prazo"])
        self.assertTrue(previa["arrependimento"])
        self.assertEqual(previa["taxa"], "0.00")


class TesteCancelamentoDepoisDoInicio(BaseCancelamento):
    """Depois do horário de início o espaço já está em uso: sem cancelamento."""

    def reserva_de_hoje(self, hora_inicio):
        reserva = self.criar_reserva(0)
        Reserva.objects.filter(pk=reserva.pk).update(hora_inicio=hora_inicio)
        reserva.refresh_from_db()
        return reserva

    def test_festa_que_ja_comecou_nao_cancela(self):
        reserva = self.reserva_de_hoje("00:00")

        resposta = self.cancelar(reserva)

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("já começou", resposta.json()["erro"])
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")

    def test_conta_nao_oferece_cancelar_depois_do_inicio(self):
        self.reserva_de_hoje("00:00")

        dados = self.client.get("/api/cliente/minhas-reservas/", **self.login).json()[0]

        self.assertFalse(dados["pode_cancelar"])
        self.assertNotIn("previa_cancelamento", dados)

    def test_regra_do_horario(self):
        from datetime import datetime, time

        from django.utils import timezone

        from reservas.regras import festa_ja_comecou

        reserva = Reserva(data_reserva=date(2026, 12, 10), hora_inicio=time(18, 0))
        fuso = timezone.get_current_timezone()
        antes = timezone.make_aware(datetime(2026, 12, 10, 17, 59), fuso)
        no_inicio = timezone.make_aware(datetime(2026, 12, 10, 18, 0), fuso)
        self.assertFalse(festa_ja_comecou(reserva, antes))
        self.assertTrue(festa_ja_comecou(reserva, no_inicio))
