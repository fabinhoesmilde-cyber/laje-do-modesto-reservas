from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase

from clientes.models import Cliente
from reservas.models import Reserva, StatusReserva


class TesteConsultaPublica(TestCase):
    URL = "/api/consultar-reserva/"

    def setUp(self):
        cache.clear()

        self.status = StatusReserva.objects.create(nome="CONFIRMADA")
        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="123.456.789-00",
            telefone="21999999999",
            email="maria@teste.com",
        )
        self.reserva = Reserva.objects.create(
            cliente=self.cliente,
            status=self.status,
            data_reserva=date.today() + timedelta(days=20),
            hora_inicio="18:00",
            hora_fim="02:00",
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
        )

    def tearDown(self):
        cache.clear()

    def consultar(self, cpf, codigo):
        return self.client.post(
            self.URL,
            {"cpf": cpf, "codigo_reserva": codigo},
            content_type="application/json",
        )

    def test_encontra_com_cpf_pontuado(self):
        resposta = self.consultar("123.456.789-00", self.reserva.codigo_reserva)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["codigo_reserva"], self.reserva.codigo_reserva
        )
        self.assertEqual(resposta.json()["status"], "CONFIRMADA")

    def test_encontra_com_cpf_so_numeros(self):
        resposta = self.consultar("12345678900", self.reserva.codigo_reserva)

        self.assertEqual(resposta.status_code, 200)

    def test_resposta_nao_traz_dados_pessoais(self):
        resposta = self.consultar("123.456.789-00", self.reserva.codigo_reserva)

        self.assertEqual(
            set(resposta.json().keys()),
            {"codigo_reserva", "data_reserva", "hora_inicio", "hora_fim", "status"},
        )

    def test_cpf_errado_e_codigo_errado_dao_a_mesma_resposta(self):
        cpf_errado = self.consultar("999.999.999-99", self.reserva.codigo_reserva)
        codigo_errado = self.consultar("123.456.789-00", "LDM-00000000")

        self.assertEqual(cpf_errado.status_code, 404)
        self.assertEqual(codigo_errado.status_code, 404)
        self.assertEqual(cpf_errado.json(), codigo_errado.json())

    def test_sem_cpf_ou_sem_codigo_e_recusado(self):
        self.assertEqual(self.consultar("", "LDM-1").status_code, 400)
        self.assertEqual(self.consultar("123.456.789-00", "").status_code, 400)

    def test_valores_que_nao_sao_texto_sao_recusados(self):
        for valor in (12345678900, ["123.456.789-00"], {"a": 1}):
            with self.subTest(valor=valor):
                resposta = self.consultar(valor, self.reserva.codigo_reserva)
                self.assertEqual(resposta.status_code, 400)

    def test_cpf_com_tamanho_errado_nao_encontra(self):
        resposta = self.consultar("123", self.reserva.codigo_reserva)

        self.assertEqual(resposta.status_code, 404)

    def test_limite_de_tentativas_por_hora(self):
        for _ in range(30):
            resposta = self.consultar("999.999.999-99", "LDM-00000000")
            self.assertEqual(resposta.status_code, 404)

        bloqueada = self.consultar("999.999.999-99", "LDM-00000000")
        self.assertEqual(bloqueada.status_code, 429)

        # Depois de estourar o limite, nem a consulta certa passa
        certa = self.consultar("123.456.789-00", self.reserva.codigo_reserva)
        self.assertEqual(certa.status_code, 429)