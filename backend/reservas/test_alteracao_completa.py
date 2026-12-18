"""
Alteração completa pelo cliente: data, horário, horas extras e adicionais,
com diferença de valor paga ou devolvida pelo Mercado Pago.
A rede é sempre simulada.
"""
from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from adicionais.models import Adicional
from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from pagamentos import confirmacao, mercadopago
from pagamentos.models import Pagamento
from reservas.apoio_testes import criar_login_do_cliente
from reservas.disponibilidade import existe_conflito
from reservas.models import (
    PedidoAlteracao,
    Reserva,
    ReservaAdicional,
    StatusReserva,
)

REEMBOLSO = {"order_id": "x", "status": "refunded", "status_detail": "refunded"}
COBRANCA = {
    "order_id": "ORDALT01",
    "checkout_url": "https://mp.teste/pagar",
    "status": "created",
}


def order_paga(referencia, valor, order_id="ORDALT01", status="processed"):
    return mercadopago.interpretar_order({
        "id": order_id,
        "external_reference": referencia,
        "status": status,
        "status_detail": "accredited" if status == "processed" else status,
        "total_amount": valor,
        "total_paid_amount": valor if status == "processed" else "0.00",
        "transactions": {"payments": [
            {"id": "PAYALT01", "payment_method": {"type": "bank_transfer"}}
        ]},
    })


class BaseAlteracao(TestCase):
    def setUp(self):
        for nome in (
            "CONFIRMADA", "CANCELADA", "ALTERACAO_SOLICITADA",
            "CANCELAMENTO_SOLICITADO", "AGUARDANDO_PAGAMENTO", "EXPIRADA",
        ):
            StatusReserva.objects.get_or_create(nome=nome)

        ConfiguracaoReserva.objects.update_or_create(
            pk=1,
            defaults={
                "valor_base": Decimal("700.00"),
                "valor_hora_extra": Decimal("100.00"),
            },
        )

        self.cliente = Cliente.objects.create(
            nome="Maria Teste",
            cpf="529.982.247-25",
            telefone="21999999999",
            email="maria@teste.com",
        )
        self.cabecalho = criar_login_do_cliente(self.cliente)

        self.som = Adicional.objects.create(nome="Som", valor=Decimal("200.00"))
        self.bolo = Adicional.objects.create(nome="Bolo", valor=Decimal("150.00"))

        self.hoje = timezone.localdate()

        # Reserva paga: base 700 + 1 hora extra (80, preço antigo) + som 180
        self.reserva = Reserva.objects.create(
            cliente=self.cliente,
            status=StatusReserva.objects.get(nome="CONFIRMADA"),
            data_reserva=self.hoje + timedelta(days=30),
            hora_inicio=time(18, 0),
            hora_fim=time(3, 0),
            horas_extras=1,
            valor_base=Decimal("700.00"),
            valor_adicionais=Decimal("180.00"),
            valor_total=Decimal("960.00"),
        )
        ReservaAdicional.objects.create(
            reserva=self.reserva,
            adicional=self.som,
            quantidade=1,
            valor_unitario_momento=Decimal("180.00"),
            valor_total=Decimal("180.00"),
        )
        Pagamento.objects.create(
            reserva=self.reserva,
            forma_pagamento="PIX",
            status_pagamento="APROVADO",
            valor_pago=Decimal("960.00"),
            data_pagamento=timezone.now() - timedelta(days=1),
            codigo_transacao="ORDRES01",
            mp_payment_id="PAYRES01",
        )

    def url(self, final=""):
        return (
            f"/api/cliente/minhas-reservas/{self.reserva.codigo_reserva}"
            f"/alterar/{final}"
        )

    def previa(self, dados):
        return self.client.post(
            self.url("previa/"), dados,
            content_type="application/json", **self.cabecalho,
        )

    def pedir(self, dados):
        return self.client.post(
            self.url(), dados,
            content_type="application/json", **self.cabecalho,
        )

    def admin(self, acao, nome=None):
        usuario = get_user_model().objects.create_user(
            username=nome or f"chefe-{acao}", password="Senha-De-Teste-2026!",
            is_staff=True,
        )
        token = Token.objects.create(user=usuario)
        return self.client.post(
            f"/api/{acao}/",
            {"codigo_reserva": self.reserva.codigo_reserva},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )


class TestePrevia(BaseAlteracao):
    def test_mais_horas_e_adicional_novo_custam_o_preco_atual(self):
        resposta = self.previa({
            "horas_extras": 2,
            "adicionais": [self.som.id, self.bolo.id],
        })

        self.assertEqual(resposta.status_code, 200, resposta.content)
        corpo = resposta.json()
        # 960 + 1 hora (100 atual) + bolo 150
        self.assertEqual(corpo["valor_novo"], "1210.00")
        self.assertEqual(corpo["diferenca"], "250.00")
        self.assertEqual(corpo["novo_horario_fim"], "04:00")
        self.assertEqual(corpo["adicionais_incluidos"][0]["nome"], "Bolo")
        self.assertFalse(corpo["paga_diferenca_agora"])

    def test_tirar_hora_e_adicional_devolve_o_que_foi_pago(self):
        resposta = self.previa({"horas_extras": 0, "adicionais": []})

        corpo = resposta.json()
        # Devolve a hora pelo preço pago (80) e o som pelo valor pago (180)
        self.assertEqual(corpo["diferenca"], "-260.00")
        self.assertEqual(corpo["valor_novo"], "700.00")
        self.assertEqual(corpo["adicionais_removidos"][0]["nome"], "Som")

    def test_so_a_data_nao_muda_o_valor(self):
        nova = (self.hoje + timedelta(days=40)).isoformat()

        corpo = self.previa({"nova_data": nova}).json()

        self.assertEqual(corpo["diferenca"], "0.00")
        self.assertEqual(corpo["nova_data"], nova)

    def test_horas_demais_para_o_horario_sao_recusadas(self):
        resposta = self.previa({"horas_extras": 5})

        self.assertEqual(resposta.status_code, 400)

    def test_adicional_inativo_nao_pode_ser_incluido(self):
        self.bolo.ativo = False
        self.bolo.save()

        resposta = self.previa({"adicionais": [self.som.id, self.bolo.id]})

        self.assertEqual(resposta.status_code, 400)

    def test_data_ocupada_e_recusada(self):
        outra = Reserva.objects.create(
            cliente=self.cliente,
            status=StatusReserva.objects.get(nome="CONFIRMADA"),
            data_reserva=self.hoje + timedelta(days=40),
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
        )

        resposta = self.previa({"nova_data": outra.data_reserva.isoformat()})

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("reservada", resposta.json()["erro"])

    def test_previa_nao_grava_nada(self):
        self.previa({"horas_extras": 2})

        self.assertFalse(PedidoAlteracao.objects.exists())
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")


class TestePedidoSemPagamentoOnline(BaseAlteracao):
    def test_vai_direto_para_o_administrador(self):
        resposta = self.pedir({"horas_extras": 2})

        self.assertEqual(resposta.status_code, 200, resposta.content)
        pedido = PedidoAlteracao.objects.get()
        self.assertEqual(pedido.situacao, PedidoAlteracao.PENDENTE)
        self.assertEqual(pedido.diferenca, Decimal("100.00"))
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "ALTERACAO_SOLICITADA")

    def test_segundo_pedido_e_recusado(self):
        self.pedir({"horas_extras": 2})

        self.reserva.status = StatusReserva.objects.get(nome="CONFIRMADA")
        self.reserva.save()
        resposta = self.pedir({"horas_extras": 0})

        self.assertEqual(resposta.status_code, 400)

    def test_nova_data_fica_segura_na_agenda(self):
        nova = self.hoje + timedelta(days=40)

        self.pedir({"nova_data": nova.isoformat()})

        inicio = datetime.combine(nova, time(10, 0))
        self.assertTrue(existe_conflito(inicio, inicio + timedelta(hours=8)))

    def test_minha_conta_mostra_antes_e_depois(self):
        self.pedir({"horas_extras": 2, "adicionais": []})

        corpo = self.client.get(
            f"/api/cliente/minhas-reservas/{self.reserva.codigo_reserva}/",
            **self.cabecalho,
        ).json()

        alteracao = corpo["alteracao"]
        self.assertEqual(alteracao["antes"]["horas_extras"], 1)
        self.assertEqual(alteracao["depois"]["horas_extras"], 2)
        self.assertEqual(alteracao["adicionais_removidos"][0]["nome"], "Som")


@patch("reservas.alteracao.pagamento_online_ativo", return_value=True)
class TestePedidoComDiferencaAPagar(BaseAlteracao):
    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    def test_cobra_so_a_diferenca(self, criar, online):
        resposta = self.pedir({"horas_extras": 2})

        self.assertEqual(resposta.status_code, 200, resposta.content)
        corpo = resposta.json()
        self.assertEqual(
            corpo["alteracao"]["pagamento"]["link"], "https://mp.teste/pagar"
        )
        self.assertIn("acompanhamento", corpo)
        self.assertEqual(criar.call_args.kwargs["valor"], Decimal("100.00"))

        pedido = PedidoAlteracao.objects.get()
        self.assertEqual(
            criar.call_args.kwargs["referencia"], pedido.codigo_cobranca
        )
        self.assertEqual(pedido.situacao, PedidoAlteracao.AGUARDANDO_PAGAMENTO)
        # Ainda não foi ao administrador
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")

    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    def test_painel_mostra_o_pedido_que_espera_pagamento(self, criar, online):
        self.pedir({"horas_extras": 2})
        rota = f"/api/reservas/{self.reserva.id}/"

        usuario = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        token = Token.objects.create(user=usuario)
        chefe = {"HTTP_AUTHORIZATION": f"Token {token.key}"}

        dados = self.client.get(rota, **chefe).json()
        self.assertEqual(dados["status_nome"], "CONFIRMADA")
        self.assertEqual(dados["alteracao"]["situacao"], "AGUARDANDO_PAGAMENTO")
        # O link de pagamento é só do cliente.
        self.assertNotIn("pagamento", dados["alteracao"])
        # Sem pagamento não há o que aprovar.
        resposta = self.client.post(
            "/api/aprovar-alteracao/",
            {"codigo_reserva": self.reserva.codigo_reserva},
            content_type="application/json", **chefe,
        )
        self.assertEqual(resposta.status_code, 400, resposta.content)

        # Prazo vencido: o pedido some.
        PedidoAlteracao.objects.update(
            expira_em=timezone.now() - timedelta(minutes=1)
        )
        dados = self.client.get(rota, **chefe).json()
        self.assertIsNone(dados["alteracao"])

    @patch(
        "pagamentos.mercadopago.criar_order",
        side_effect=mercadopago.MercadoPagoErro("fora do ar"),
    )
    def test_falha_do_mercado_pago_nao_grava_nada(self, criar, online):
        resposta = self.pedir({"horas_extras": 2})

        self.assertEqual(resposta.status_code, 502)
        self.assertFalse(PedidoAlteracao.objects.exists())

    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    def test_pedido_novo_substitui_o_que_nao_foi_pago(self, criar, online):
        self.pedir({"horas_extras": 2})
        criar.return_value = dict(COBRANCA, order_id="ORDALT02")

        resposta = self.pedir({"horas_extras": 3})

        self.assertEqual(resposta.status_code, 200, resposta.content)
        situacoes = list(
            PedidoAlteracao.objects.order_by("id").values_list(
                "situacao", flat=True
            )
        )
        self.assertEqual(
            situacoes,
            [PedidoAlteracao.CANCELADO, PedidoAlteracao.AGUARDANDO_PAGAMENTO],
        )

    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    def test_pagamento_aprovado_envia_ao_administrador(self, criar, online):
        self.pedir({"horas_extras": 2})
        pedido = PedidoAlteracao.objects.get()

        with patch(
            "pagamentos.mercadopago.consultar_order",
            return_value=order_paga(pedido.codigo_cobranca, "100.00"),
        ):
            resultado = confirmacao.processar_order("ORDALT01")
            repetido = confirmacao.processar_order("ORDALT01")

        self.assertEqual(resultado, "alteracao_paga")
        self.assertEqual(repetido, "ja_processada")
        pedido.refresh_from_db()
        self.assertEqual(pedido.situacao, PedidoAlteracao.PENDENTE)
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "ALTERACAO_SOLICITADA")
        self.assertEqual(
            Pagamento.objects.filter(codigo_transacao="ORDALT01").count(), 1
        )

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    def test_link_antigo_pago_depois_de_substituido_e_devolvido(
        self, criar, reembolsar, online
    ):
        self.pedir({"horas_extras": 2})
        antigo = PedidoAlteracao.objects.get()
        criar.return_value = dict(COBRANCA, order_id="ORDALT02")
        self.pedir({"horas_extras": 3})

        with patch(
            "pagamentos.mercadopago.consultar_order",
            return_value=order_paga(antigo.codigo_cobranca, "100.00"),
        ):
            resultado = confirmacao.processar_order("ORDALT01")

        self.assertEqual(resultado, "reembolsada")
        reembolsar.assert_called_once()
        self.assertEqual(
            Pagamento.objects.get(codigo_transacao="ORDALT01").status_pagamento,
            "REEMBOLSADO",
        )

    @patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA)
    def test_cobranca_expirada_libera_a_data(self, criar, online):
        nova = self.hoje + timedelta(days=40)
        self.pedir({"nova_data": nova.isoformat(), "horas_extras": 2})
        pedido = PedidoAlteracao.objects.get()

        with patch(
            "pagamentos.mercadopago.consultar_order",
            return_value=order_paga(
                pedido.codigo_cobranca, "100.00", status="expired"
            ),
        ):
            resultado = confirmacao.processar_order("ORDALT01")

        self.assertEqual(resultado, "expirada")
        inicio = datetime.combine(nova, time(10, 0))
        self.assertFalse(existe_conflito(inicio, inicio + timedelta(hours=8)))


class TesteDecisaoDoAdministrador(BaseAlteracao):
    def test_aprovar_aplica_horas_adicionais_e_valor(self):
        self.pedir({"horas_extras": 2, "adicionais": [self.bolo.id]})

        resposta = self.admin("aprovar-alteracao")

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")
        self.assertEqual(self.reserva.horas_extras, 2)
        self.assertEqual(self.reserva.hora_fim, time(4, 0))
        # 960 + 100 (hora) + 150 (bolo) - 180 (som)
        self.assertEqual(self.reserva.valor_total, Decimal("1030.00"))
        self.assertEqual(self.reserva.valor_adicionais, Decimal("150.00"))
        nomes = list(
            ReservaAdicional.objects.filter(reserva=self.reserva)
            .values_list("adicional__nome", flat=True)
        )
        self.assertEqual(nomes, ["Bolo"])
        self.assertEqual(
            PedidoAlteracao.objects.get().situacao, PedidoAlteracao.APROVADO
        )

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_aprovar_mais_barata_devolve_a_diferenca(self, reembolsar):
        self.pedir({"horas_extras": 0, "adicionais": []})

        resposta = self.admin("aprovar-alteracao")

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(reembolsar.call_args.kwargs["valor"], Decimal("260.00"))
        self.assertEqual(
            resposta.json()["devolucao"]["devolvido_automaticamente"], "260.00"
        )
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.valor_total, Decimal("700.00"))

    @patch(
        "pagamentos.mercadopago.reembolsar_order",
        side_effect=mercadopago.MercadoPagoErro("fora do ar"),
    )
    def test_falha_na_devolucao_nao_aprova(self, reembolsar):
        self.pedir({"horas_extras": 0})

        resposta = self.admin("aprovar-alteracao")

        self.assertEqual(resposta.status_code, 502)
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.horas_extras, 1)
        self.assertEqual(
            PedidoAlteracao.objects.get().situacao, PedidoAlteracao.PENDENTE
        )

    @patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
    def test_rejeitar_devolve_a_diferenca_paga(self, reembolsar):
        with patch(
            "reservas.alteracao.pagamento_online_ativo", return_value=True
        ), patch("pagamentos.mercadopago.criar_order", return_value=COBRANCA):
            self.pedir({"horas_extras": 2})

        pedido = PedidoAlteracao.objects.get()
        with patch(
            "pagamentos.mercadopago.consultar_order",
            return_value=order_paga(pedido.codigo_cobranca, "100.00"),
        ):
            confirmacao.processar_order("ORDALT01")

        resposta = self.admin("rejeitar-alteracao")

        self.assertEqual(resposta.status_code, 200, resposta.content)
        reembolsar.assert_called_once_with(
            "ORDALT01", referencia=f"alteracao-rejeitada:{pedido.id}"
        )
        self.assertEqual(resposta.json()["diferenca_devolvida"], "100.00")
        self.reserva.refresh_from_db()
        self.assertEqual(self.reserva.status.nome, "CONFIRMADA")
        self.assertEqual(self.reserva.horas_extras, 1)
        pedido.refresh_from_db()
        self.assertEqual(pedido.situacao, PedidoAlteracao.REJEITADO)

    def test_painel_mostra_antes_e_depois(self):
        self.pedir({"horas_extras": 2})
        usuario = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        token = Token.objects.create(user=usuario)

        corpo = self.client.get(
            f"/api/reservas/{self.reserva.id}/",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        ).json()

        self.assertEqual(corpo["alteracao"]["antes"]["horas_extras"], 1)
        self.assertEqual(corpo["alteracao"]["depois"]["horas_extras"], 2)
        self.assertEqual(corpo["alteracao"]["diferenca"], "100.00")
        self.assertEqual(corpo["pagamentos"][0]["valor_pago"], "960.00")
