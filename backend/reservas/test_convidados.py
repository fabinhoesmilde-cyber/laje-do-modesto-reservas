from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from reservas.apoio_testes import criar_login_do_cliente, postar_reserva
from reservas.models import Reserva, StatusReserva
from reservas.regras import MAX_CONVIDADOS, convidados_validos


class TesteConvidadosValidos(SimpleTestCase):
    def test_limite_e_cem(self):
        self.assertEqual(MAX_CONVIDADOS, 100)

    def test_valores_dentro_do_limite_sao_aceitos(self):
        self.assertEqual(convidados_validos(1), 1)
        self.assertEqual(convidados_validos(100), 100)
        self.assertEqual(convidados_validos("50"), 50)
        self.assertEqual(convidados_validos(" 30 "), 30)

    def test_acima_do_limite_e_recusado(self):
        self.assertIsNone(convidados_validos(101))
        self.assertIsNone(convidados_validos("130"))

    def test_zero_negativo_e_vazio_sao_recusados(self):
        self.assertIsNone(convidados_validos(0))
        self.assertIsNone(convidados_validos(-5))
        self.assertIsNone(convidados_validos(""))
        self.assertIsNone(convidados_validos(None))

    def test_texto_decimal_e_booleano_sao_recusados(self):
        self.assertIsNone(convidados_validos("abc"))
        self.assertIsNone(convidados_validos("10.5"))
        self.assertIsNone(convidados_validos(10.5))
        self.assertIsNone(convidados_validos(True))


class BaseConvidados(TestCase):
    def setUp(self):
        ConfiguracaoReserva.objects.create(
            valor_base=Decimal("700.00"),
            valor_hora_extra=Decimal("60.00"),
        )
        StatusReserva.objects.get_or_create(nome="CONFIRMADA")[0]
        self.data = date.today() + timedelta(days=40)

    def corpo(self, **extra):
        dados = {
            "data": self.data.isoformat(),
            "hora_inicio": "18:00",
            "horas_extras": 0,
            "adicionais": [],
        }
        dados.update(extra)
        return dados

    def corpo_visitante(self, **extra):
        return self.corpo(
            nome="Visitante Teste",
            cpf="52998224725",
            telefone="21999999999",
            email="visitante@example.com",
            **extra,
        )

    def enviar(self, dados, **cabecalho):
        # Sem login no teste, entra com a conta do cliente de corpo_visitante.
        return postar_reserva(self.client, dados, **cabecalho)


class TesteConvidadosNaReserva(BaseConvidados):
    def test_cem_convidados_e_aceito_e_salvo(self):
        resposta = self.enviar(self.corpo_visitante(convidados=100))

        self.assertEqual(resposta.status_code, 201, resposta.content)
        reserva = Reserva.objects.get()
        self.assertEqual(reserva.quantidade_convidados, 100)

    def test_acima_de_cem_e_recusado(self):
        resposta = self.enviar(self.corpo_visitante(convidados=101))

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("100", resposta.json()["erro"])
        self.assertEqual(Reserva.objects.count(), 0)

    def test_zero_e_recusado(self):
        resposta = self.enviar(self.corpo_visitante(convidados=0))

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_sem_convidados_e_recusado(self):
        resposta = self.enviar(self.corpo_visitante())

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_texto_no_lugar_de_numero_e_recusado(self):
        resposta = self.enviar(self.corpo_visitante(convidados="muitos"))

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Reserva.objects.count(), 0)


class TesteReservaComCliente(BaseConvidados):
    def setUp(self):
        super().setUp()
        self.cliente = Cliente.objects.create(
            nome="Maria Conta",
            cpf="529.982.247-25",
            telefone="21988887777",
            email="maria@example.com",
        )
        self.cabecalho = criar_login_do_cliente(self.cliente)

    def test_cliente_logado_reserva_sem_enviar_dados_pessoais(self):
        resposta = self.enviar(
            self.corpo(convidados=40),
            **self.cabecalho,
        )

        self.assertEqual(resposta.status_code, 201, resposta.content)
        reserva = Reserva.objects.get()
        self.assertEqual(reserva.cliente, self.cliente)
        self.assertEqual(reserva.quantidade_convidados, 40)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_cliente_logado_ignora_cpf_enviado_no_corpo(self):
        # Mesmo mandando o CPF de outra pessoa, a reserva fica na conta
        # de quem está logado.
        resposta = self.enviar(
            self.corpo(
                convidados=40,
                cpf="11144477735",
                nome="Outra Pessoa",
                telefone="21911112222",
                email="outra@example.com",
            ),
            **self.cabecalho,
        )

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(Reserva.objects.get().cliente, self.cliente)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_cliente_logado_tambem_respeita_o_limite_de_convidados(self):
        resposta = self.enviar(
            self.corpo(convidados=101),
            **self.cabecalho,
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_login_invalido_e_recusado(self):
        resposta = self.enviar(
            self.corpo(convidados=10),
            HTTP_AUTHORIZATION="Token tokeninvalido",
        )

        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_sem_login_nao_reserva(self):
        resposta = self.client.post(
            "/api/criar-reserva/",
            self.corpo_visitante(convidados=10),
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 401)
        self.assertTrue(resposta.json()["login_necessario"])
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertFalse(Cliente.objects.filter(cpf="52998224725").exists())

    def test_admin_logado_nao_reserva_por_aqui(self):
        admin = get_user_model().objects.create_user(
            username="chefe",
            password="Senha-De-Teste-2026!",
            is_staff=True,
        )
        token = Token.objects.create(user=admin)

        resposta = self.enviar(
            self.corpo(convidados=10),
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )

        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_minhas_reservas_mostra_os_convidados(self):
        self.enviar(self.corpo(convidados=55), **self.cabecalho)

        resposta = self.client.get(
            "/api/cliente/minhas-reservas/",
            **self.cabecalho,
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()[0]["quantidade_convidados"], 55)