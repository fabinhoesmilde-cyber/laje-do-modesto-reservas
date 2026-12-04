from datetime import date, datetime, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from reservas.disponibilidade import (
    existe_conflito,
    reservas_que_ocupam_a_agenda,
)
from reservas.models import Reserva, StatusReserva
from reservas.regras import (
    PRAZO_PAGAMENTO_MINUTOS,
    calcular_expiracao,
)


class BaseExpiracao(TestCase):
    def setUp(self):
        cache.clear()

        ConfiguracaoReserva.objects.create(
            valor_base=Decimal("700.00"),
            valor_hora_extra=Decimal("60.00"),
        )

        # Os status de pagamento já nascem com a migration; os demais o
        # teste cria. get_or_create evita duplicar nos dois casos.
        self.confirmada, _ = StatusReserva.objects.get_or_create(
            nome="CONFIRMADA"
        )
        self.cancelada, _ = StatusReserva.objects.get_or_create(
            nome="CANCELADA"
        )
        self.aguardando, _ = StatusReserva.objects.get_or_create(
            nome="AGUARDANDO_PAGAMENTO"
        )
        self.expirada, _ = StatusReserva.objects.get_or_create(
            nome="EXPIRADA"
        )

        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="123.456.789-00",
            telefone="21999999999",
            email="maria@teste.com",
        )
        self.data = date.today() + timedelta(days=40)

    def criar_reserva(self, status, expira_em=None, data=None):
        return Reserva.objects.create(
            cliente=self.cliente,
            status=status,
            data_reserva=data or self.data,
            hora_inicio="18:00",
            hora_fim="02:00",
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
            expira_em=expira_em,
        )

    def momento(self, hora=18):
        return datetime(self.data.year, self.data.month, self.data.day, hora)


class TesteBaseDoPagamento(BaseExpiracao):
    def test_migration_cria_os_status_de_pagamento(self):
        nomes = set(StatusReserva.objects.values_list("nome", flat=True))

        self.assertIn("AGUARDANDO_PAGAMENTO", nomes)
        self.assertIn("EXPIRADA", nomes)

    def test_prazo_de_pagamento_e_de_30_minutos(self):
        self.assertEqual(PRAZO_PAGAMENTO_MINUTOS, 30)

        agora = timezone.now()

        self.assertEqual(
            calcular_expiracao(agora), agora + timedelta(minutes=30)
        )

    def test_reserva_nova_nao_tem_expiracao(self):
        reserva = self.criar_reserva(self.confirmada)

        self.assertIsNone(reserva.expira_em)
        self.assertFalse(reserva.pagamento_vencido())

    def test_pagamento_vencido_so_vale_para_aguardando_pagamento(self):
        passado = timezone.now() - timedelta(minutes=1)
        futuro = timezone.now() + timedelta(minutes=10)

        vencida = self.criar_reserva(self.aguardando, expira_em=passado)
        dentro_do_prazo = self.criar_reserva(
            self.aguardando, expira_em=futuro,
            data=self.data + timedelta(days=1),
        )
        confirmada = self.criar_reserva(
            self.confirmada, expira_em=passado,
            data=self.data + timedelta(days=2),
        )

        self.assertTrue(vencida.pagamento_vencido())
        self.assertFalse(dentro_do_prazo.pagamento_vencido())
        self.assertFalse(confirmada.pagamento_vencido())


class TesteConflitoComPagamento(BaseExpiracao):
    def test_reserva_aguardando_dentro_do_prazo_ocupa_o_dia(self):
        self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() + timedelta(minutes=20),
        )

        self.assertTrue(
            existe_conflito(self.momento(18), self.momento(23))
        )

    def test_reserva_aguardando_com_prazo_vencido_libera_o_dia(self):
        self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() - timedelta(seconds=1),
        )

        self.assertFalse(
            existe_conflito(self.momento(18), self.momento(23))
        )

    def test_reserva_expirada_libera_o_dia(self):
        self.criar_reserva(self.expirada)

        self.assertFalse(
            existe_conflito(self.momento(18), self.momento(23))
        )

    def test_aguardando_sem_prazo_registrado_continua_ocupando(self):
        # Por segurança: sem data de expiração, o dia não é liberado.
        self.criar_reserva(self.aguardando, expira_em=None)

        self.assertTrue(
            existe_conflito(self.momento(18), self.momento(23))
        )

    def test_reserva_confirmada_continua_ocupando_o_dia(self):
        self.criar_reserva(self.confirmada)

        self.assertTrue(
            existe_conflito(self.momento(18), self.momento(23))
        )

    def test_cancelada_continua_liberando_o_dia(self):
        self.criar_reserva(self.cancelada)

        self.assertFalse(
            existe_conflito(self.momento(18), self.momento(23))
        )

    def test_helper_lista_so_reservas_que_ocupam(self):
        ocupa = self.criar_reserva(self.confirmada)
        espera = self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() + timedelta(minutes=5),
            data=self.data + timedelta(days=1),
        )
        self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() - timedelta(minutes=5),
            data=self.data + timedelta(days=2),
        )
        self.criar_reserva(self.expirada, data=self.data + timedelta(days=3))
        self.criar_reserva(self.cancelada, data=self.data + timedelta(days=4))

        ids = set(reservas_que_ocupam_a_agenda().values_list("id", flat=True))

        self.assertEqual(ids, {ocupa.id, espera.id})


class TesteDisponibilidadePublicaComPagamento(BaseExpiracao):
    def datas(self):
        resposta = self.client.get("/api/disponibilidade/")

        self.assertEqual(resposta.status_code, 200)

        return resposta.json()["datas_indisponiveis"]

    def test_data_com_pagamento_pendente_aparece_indisponivel(self):
        self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() + timedelta(minutes=15),
        )

        self.assertIn(self.data.isoformat(), self.datas())

    def test_data_com_pagamento_vencido_volta_a_ficar_livre(self):
        self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() - timedelta(minutes=1),
        )

        self.assertNotIn(self.data.isoformat(), self.datas())

    def test_data_de_reserva_expirada_fica_livre(self):
        self.criar_reserva(self.expirada)

        self.assertNotIn(self.data.isoformat(), self.datas())

    def test_resposta_nao_revela_dados_da_reserva(self):
        self.criar_reserva(
            self.aguardando,
            expira_em=timezone.now() + timedelta(minutes=15),
        )

        corpo = self.client.get("/api/disponibilidade/").json()

        self.assertEqual(list(corpo.keys()), ["datas_indisponiveis"])
