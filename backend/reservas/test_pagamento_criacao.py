from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from cupons.models import Cupom
from pagamentos.mercadopago import MercadoPagoErro, MercadoPagoNaoConfigurado
from reservas.apoio_testes import criar_login_do_cliente, postar_reserva
from reservas.models import Reserva, ReservaAdicional, StatusReserva
from reservas.views import CriarReservaThrottle

LINK = "https://www.mercadopago.com.br/checkout/v1/redirect?order_id=ORDTST1"
ORDER = {"order_id": "ORDTST1", "checkout_url": LINK, "status": "created"}


class BasePagamento(TestCase):
    def setUp(self):
        cache.clear()

        ConfiguracaoReserva.objects.create(
            valor_base=Decimal("700.00"),
            valor_hora_extra=Decimal("60.00"),
            # Sem taxa de serviço: aqui o foco é o resto do cálculo
            # (a taxa tem os próprios testes em test_taxa_servico.py).
            taxa_servico=Decimal("0"),
        )

        for nome in ("CONFIRMADA", "CANCELADA"):
            StatusReserva.objects.get_or_create(nome=nome)

        # AGUARDANDO_PAGAMENTO e EXPIRADA já vêm da migration
        self.data = date.today() + timedelta(days=45)

    def dados(self, **alteracoes):
        corpo = {
            "nome": "Maria Teste",
            "cpf": "12345678901",
            "telefone": "21999999999",
            "email": "maria@teste.com",
            "data": self.data.isoformat(),
            "hora_inicio": "18:00",
            "horas_extras": 0,
            "convidados": 30,
            "adicionais": [],
        }
        corpo.update(alteracoes)
        return corpo

    def reservar(self, cabecalho=None, **alteracoes):
        # Sem cabecalho, entra com a conta do cliente descrito em dados().
        return postar_reserva(
            self.client, self.dados(**alteracoes), **(cabecalho or {})
        )

    def criar_cupom(self, valor, tipo="fixo", codigo="PAGAMENTO"):
        return Cupom.objects.create(
            codigo=codigo,
            tipo_desconto=tipo,
            valor=Decimal(valor),
            uso_maximo=5,
            uso_atual=0,
            data_inicio=date.today() - timedelta(days=1),
            data_fim=date.today() + timedelta(days=60),
            validade=date.today() + timedelta(days=60),
            ativo=True,
        )


@override_settings(PAGAMENTO_ONLINE_ATIVO=True)
class TesteReservaComPagamentoOnline(BasePagamento):
    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_reserva_nasce_aguardando_pagamento_com_link(self, criar_order):
        antes = timezone.now()

        resposta = self.reservar()

        self.assertEqual(resposta.status_code, 201, resposta.content)

        corpo = resposta.json()

        self.assertEqual(corpo["status"], "AGUARDANDO_PAGAMENTO")
        self.assertTrue(corpo["pagamento"]["necessario"])
        self.assertEqual(corpo["pagamento"]["link"], LINK)
        self.assertEqual(corpo["valores"]["valor_total"], "700.00")

        reserva = Reserva.objects.get(codigo_reserva=corpo["codigo_reserva"])

        self.assertEqual(reserva.status.nome, "AGUARDANDO_PAGAMENTO")
        self.assertEqual(reserva.pagamento_order_id, "ORDTST1")
        self.assertEqual(reserva.pagamento_link, LINK)

        # prazo de 30 minutos
        self.assertGreaterEqual(
            reserva.expira_em, antes + timedelta(minutes=29)
        )
        self.assertLessEqual(
            reserva.expira_em, timezone.now() + timedelta(minutes=31)
        )

        criar_order.assert_called_once()

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_valor_cobrado_vem_do_servidor(self, criar_order):
        # o navegador tenta mandar um valor menor: é ignorado
        resposta = self.reservar(valor_total="1.00", horas_extras=2)

        self.assertEqual(resposta.status_code, 201, resposta.content)

        reserva_enviada = criar_order.call_args[0][0]

        self.assertEqual(reserva_enviada.valor_total, Decimal("820.00"))

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_cupom_nao_gasta_uso_enquanto_nao_paga(self, criar_order):
        cupom = self.criar_cupom("60.00")

        resposta = self.reservar(cupom_codigo="PAGAMENTO")

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(resposta.json()["valores"]["valor_total"], "640.00")

        cupom.refresh_from_db()

        self.assertEqual(cupom.uso_atual, 0)
        self.assertEqual(Reserva.objects.get().cupom, cupom)

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_valor_zero_confirma_direto_sem_mercado_pago(self, criar_order):
        cupom = self.criar_cupom("700.00", codigo="GRATIS")

        resposta = self.reservar(cupom_codigo="GRATIS")

        self.assertEqual(resposta.status_code, 201, resposta.content)

        corpo = resposta.json()

        self.assertEqual(corpo["status"], "CONFIRMADA")
        self.assertFalse(corpo["pagamento"]["necessario"])

        criar_order.assert_not_called()

        cupom.refresh_from_db()
        self.assertEqual(cupom.uso_atual, 1)
        self.assertIsNone(Reserva.objects.get().expira_em)

    @patch(
        "pagamentos.mercadopago.criar_order",
        side_effect=MercadoPagoErro("falhou"),
    )
    def test_erro_do_mercado_pago_nao_cria_reserva(self, criar_order):
        cupom = self.criar_cupom("60.00")

        resposta = self.reservar(cupom_codigo="PAGAMENTO")

        self.assertEqual(resposta.status_code, 502)
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertEqual(ReservaAdicional.objects.count(), 0)

        cupom.refresh_from_db()
        self.assertEqual(cupom.uso_atual, 0)

        # a data continua livre para uma nova tentativa
        with patch("pagamentos.mercadopago.criar_order", return_value=ORDER):
            nova = self.reservar()

        self.assertEqual(nova.status_code, 201, nova.content)

    @patch(
        "pagamentos.mercadopago.criar_order",
        side_effect=MercadoPagoNaoConfigurado("sem token"),
    )
    def test_sem_token_responde_indisponivel_e_nao_cria_reserva(
        self, criar_order
    ):
        resposta = self.reservar()

        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertNotIn("sem token", resposta.content.decode())

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_reserva_pendente_segura_o_dia(self, criar_order):
        self.assertEqual(self.reservar().status_code, 201)

        outra = self.reservar(
            nome="Outro Cliente", cpf="98765432100", email="outro@teste.com"
        )

        self.assertEqual(outra.status_code, 400)
        self.assertIn("Já existe uma reserva", outra.json()["erro"])
        self.assertEqual(Reserva.objects.count(), 1)

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_pendente_vencida_libera_o_dia(self, criar_order):
        self.assertEqual(self.reservar().status_code, 201)

        Reserva.objects.update(expira_em=timezone.now() - timedelta(minutes=1))

        orders = iter(
            [{"order_id": "ORDTST2", "checkout_url": LINK, "status": "created"}]
        )

        with patch(
            "pagamentos.mercadopago.criar_order",
            side_effect=lambda reserva: next(orders),
        ):
            outra = self.reservar(
                nome="Outro Cliente",
                cpf="98765432100",
                email="outro@teste.com",
            )

        self.assertEqual(outra.status_code, 201, outra.content)


@override_settings(PAGAMENTO_ONLINE_ATIVO=True)
class TesteUmaPendentePorPessoa(BasePagamento):
    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_sem_login_nao_cria_reserva_nem_cobranca(self, criar_order):
        resposta = self.client.post(
            "/api/criar-reserva/",
            self.dados(),
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 401)
        self.assertTrue(resposta.json()["login_necessario"])
        self.assertEqual(Reserva.objects.count(), 0)
        criar_order.assert_not_called()

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_outra_pessoa_com_o_mesmo_cpf_no_corpo_nao_ve_a_pendente(
        self, criar_order
    ):
        primeira = self.reservar()
        self.assertEqual(primeira.status_code, 201)

        # Outra conta mandando o CPF da Maria no corpo: o servidor ignora o
        # corpo e usa a conta de quem está logado.
        outro = Cliente.objects.create(
            nome="Outra Pessoa",
            cpf="98765432100",
            telefone="21977776666",
            email="outra@teste.com",
        )
        segunda_order = {
            "order_id": "ORDTST3", "checkout_url": LINK, "status": "created"
        }

        with patch(
            "pagamentos.mercadopago.criar_order", return_value=segunda_order
        ):
            segunda = self.reservar(
                cabecalho=criar_login_do_cliente(outro),
                cpf="12345678901",
                data=(self.data + timedelta(days=3)).isoformat(),
            )

        self.assertEqual(segunda.status_code, 201, segunda.content)

        self.assertNotIn(primeira.json()["codigo_reserva"], segunda.content.decode())
        self.assertEqual(Reserva.objects.filter(cliente=outro).count(), 1)

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_cliente_logado_recebe_a_mesma_reserva_pendente(
        self, criar_order
    ):
        cliente = Cliente.objects.create(
            nome="Maria Logada",
            cpf="111.222.333-44",
            telefone="21988887777",
            email="logada@teste.com",
        )
        cabecalho = criar_login_do_cliente(cliente)

        primeira = self.reservar(cabecalho=cabecalho)
        self.assertEqual(primeira.status_code, 201, primeira.content)

        segunda = self.reservar(
            cabecalho=cabecalho,
            data=(self.data + timedelta(days=3)).isoformat(),
        )

        self.assertEqual(segunda.status_code, 200, segunda.content)

        corpo = segunda.json()

        self.assertTrue(corpo["reaproveitada"])
        self.assertEqual(
            corpo["codigo_reserva"], primeira.json()["codigo_reserva"]
        )
        self.assertEqual(corpo["pagamento"]["link"], LINK)
        self.assertEqual(Reserva.objects.count(), 1)
        criar_order.assert_called_once()

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_pendente_vencida_nao_impede_nova_reserva(self, criar_order):
        self.assertEqual(self.reservar().status_code, 201)

        Reserva.objects.update(expira_em=timezone.now() - timedelta(minutes=1))

        orders = iter(
            [{"order_id": "ORDTST9", "checkout_url": LINK, "status": "created"}]
        )

        with patch(
            "pagamentos.mercadopago.criar_order",
            side_effect=lambda reserva: next(orders),
        ):
            nova = self.reservar()

        self.assertEqual(nova.status_code, 201, nova.content)


class TesteSemPagamentoOnline(BasePagamento):
    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_desligado_a_reserva_nasce_confirmada(self, criar_order):
        resposta = self.reservar()

        self.assertEqual(resposta.status_code, 201, resposta.content)

        corpo = resposta.json()

        self.assertEqual(corpo["status"], "CONFIRMADA")
        self.assertFalse(corpo["pagamento"]["necessario"])
        criar_order.assert_not_called()

    @patch("pagamentos.mercadopago.criar_order", return_value=ORDER)
    def test_desligado_cupom_continua_contando_na_hora(self, criar_order):
        cupom = self.criar_cupom("60.00")

        self.assertEqual(
            self.reservar(cupom_codigo="PAGAMENTO").status_code, 201
        )

        cupom.refresh_from_db()
        self.assertEqual(cupom.uso_atual, 1)


class TesteLimiteDeReservasIniciadas(BasePagamento):
    def setUp(self):
        super().setUp()

        padrao = patch.object(CriarReservaThrottle, "rate", "2/hour")
        padrao.start()
        self.addCleanup(padrao.stop)

    @override_settings(PAGAMENTO_ONLINE_ATIVO=True)
    def test_ligado_limita_as_tentativas_por_endereco(self):
        # dados inválidos também contam como tentativa
        codigos = [self.reservar(convidados="x").status_code for _ in range(3)]

        self.assertEqual(codigos, [400, 400, 429])

    def test_desligado_nao_limita(self):
        codigos = [self.reservar(convidados="x").status_code for _ in range(5)]

        self.assertEqual(codigos, [400] * 5)
