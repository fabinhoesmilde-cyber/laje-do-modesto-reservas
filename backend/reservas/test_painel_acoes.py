"""
Ações e consultas novas do painel: cancelar e editar pelo administrador,
devoluções manuais, histórico geral, indicadores, ficha do cliente e CSV.
A rede é sempre simulada.
"""
from datetime import time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.utils import timezone

from historico.models import Registro
from pagamentos.models import Pagamento
from reservas.models import PedidoAlteracao, Reserva, StatusReserva
from reservas.test_painel import BasePainel
from reservas.apoio_testes import contratada_ha

REEMBOLSO = {"order_id": "x", "status": "refunded", "status_detail": "refunded"}


class BaseAcoes(BasePainel):
    def setUp(self):
        super().setUp()
        for nome in ("ALTERACAO_SOLICITADA", "CANCELAMENTO_SOLICITADO", "EXPIRADA"):
            StatusReserva.objects.get_or_create(nome=nome)

    def pagar(self, reserva, valor, online=True):
        return Pagamento.objects.create(
            reserva=reserva, forma_pagamento="PIX" if online else "Dinheiro",
            status_pagamento="APROVADO" if online else "PAGO_POR_FORA",
            valor_pago=Decimal(valor), data_pagamento=timezone.now(),
            codigo_transacao="ORDP1" if online else None,
            mp_payment_id="PAYP1" if online else "",
        )

    def acao(self, reserva, nome, dados=None, cabecalho=None):
        return self.client.post(
            f"/api/painel/reservas/{reserva.codigo_reserva}/{nome}/",
            dados or {}, content_type="application/json",
            **(cabecalho or self.admin),
        )


@patch("pagamentos.mercadopago.reembolsar_order", return_value=REEMBOLSO)
class TesteCancelarPeloAdmin(BaseAcoes):
    def test_integral_devolve_tudo_pelo_mercado_pago(self, reembolsar):
        reserva = self.criar_reserva(dias=3)
        self.pagar(reserva, "900.00")

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.acao(reserva, "cancelar", {
                "devolucao": "INTEGRAL", "motivo": "Cliente ligou desistindo",
            })

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()["devolvido_automaticamente"], "900.00")
        reembolsar.assert_called_once()
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CANCELADA")
        self.assertEqual(reserva.valor_reembolso, Decimal("900.00"))
        self.assertIn("Cliente ligou", reserva.observacao)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("cancelada", mail.outbox[0].subject.lower())
        registro = Registro.objects.get(acao=Registro.RESERVA_CANCELADA)
        self.assertEqual(registro.origem, Registro.ADMIN)
        self.assertIn("integral", registro.descricao)

    def test_regra_do_prazo_cobra_a_taxa(self, reembolsar):
        reserva = self.criar_reserva(dias=3)  # menos de 7 dias: com taxa
        self.pagar(reserva, "900.00")
        contratada_ha(reserva)

        simulado = self.acao(reserva, "cancelar", {
            "devolucao": "REGRA", "simular": True,
        }).json()
        resposta = self.acao(reserva, "cancelar", {"devolucao": "REGRA"})

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(Decimal(simulado["taxa"]), Decimal(resposta.json()["taxa"]))
        self.assertGreater(Decimal(simulado["taxa"]), 0)
        self.assertEqual(
            Decimal(simulado["devolver"]),
            Decimal("900.00") - Decimal(simulado["taxa"]),
        )

    def test_simular_nao_muda_nada(self, reembolsar):
        reserva = self.criar_reserva()
        self.pagar(reserva, "900.00")

        self.acao(reserva, "cancelar", {"devolucao": "INTEGRAL", "simular": True})

        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")
        reembolsar.assert_not_called()

    def test_pago_por_fora_fica_como_devolucao_manual_pendente(self, reembolsar):
        reserva = self.criar_reserva()
        self.pagar(reserva, "900.00", online=False)

        resposta = self.acao(reserva, "cancelar", {"devolucao": "INTEGRAL"})

        self.assertEqual(resposta.json()["devolver_manualmente"], "900.00")
        reembolsar.assert_not_called()
        reserva.refresh_from_db()
        self.assertEqual(reserva.devolucao_manual_pendente, Decimal("900.00"))

    def test_sem_cobranca_nao_deixa_nada_a_devolver(self, reembolsar):
        reserva = self.criar_reserva()

        resposta = self.acao(reserva, "cancelar", {"devolucao": "INTEGRAL"})

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["devolver_manualmente"], "0.00")
        reserva.refresh_from_db()
        self.assertEqual(reserva.devolucao_manual_pendente, 0)

    def test_recusas(self, reembolsar):
        aguardando = self.criar_reserva(dias=11, status="AGUARDANDO_PAGAMENTO")
        passada = self.criar_reserva(dias=-2)
        ok = self.criar_reserva(dias=12)

        casos = [
            (aguardando, {"devolucao": "INTEGRAL"}, 400),
            (passada, {"devolucao": "INTEGRAL"}, 400),
            (ok, {"devolucao": "METADE"}, 400),
            (ok, {"devolucao": "INTEGRAL"}, 403, self.comum),
        ]
        for reserva, dados, esperado, *cab in casos:
            with self.subTest(status=reserva.status.nome, dados=dados):
                resposta = self.acao(reserva, "cancelar", dados, *cab)
                self.assertEqual(resposta.status_code, esperado)

        self.assertFalse(Registro.objects.exists())

    def test_falha_no_mercado_pago_nao_cancela(self, reembolsar):
        from pagamentos.mercadopago import MercadoPagoErro
        reembolsar.side_effect = MercadoPagoErro("fora do ar")
        reserva = self.criar_reserva()
        self.pagar(reserva, "900.00")

        resposta = self.acao(reserva, "cancelar", {"devolucao": "INTEGRAL"})

        self.assertEqual(resposta.status_code, 502)
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")
        self.assertFalse(Registro.objects.exists())


class TesteEditarPeloAdmin(BaseAcoes):
    def test_muda_data_e_horario_sem_mudar_valor(self):
        reserva = self.criar_reserva(dias=10)
        nova = (self.hoje + timedelta(days=15)).isoformat()

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.acao(reserva, "editar", {
                "nova_data": nova, "novo_horario_inicio": "19:00",
                "horas_extras": 3,  # ignorado: mudaria o valor
            })

        self.assertEqual(resposta.status_code, 200, resposta.content)
        reserva.refresh_from_db()
        self.assertEqual(reserva.data_reserva.isoformat(), nova)
        self.assertEqual(reserva.hora_inicio, time(19, 0))
        self.assertEqual(reserva.hora_fim, time(3, 0))
        self.assertEqual(reserva.valor_total, Decimal("900.00"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("alterada", mail.outbox[0].subject.lower())
        self.assertIn("→", Registro.objects.get(
            acao=Registro.RESERVA_EDITADA).descricao)

    def test_data_ocupada_e_recusada(self):
        reserva = self.criar_reserva(dias=10)
        outra = self.criar_reserva(dias=15)

        resposta = self.acao(reserva, "editar", {
            "nova_data": outra.data_reserva.isoformat(),
        })

        self.assertEqual(resposta.status_code, 400)
        reserva.refresh_from_db()
        self.assertEqual(reserva.data_reserva, self.hoje + timedelta(days=10))

    def test_pedido_do_cliente_em_andamento_bloqueia(self):
        reserva = self.criar_reserva(dias=10)
        PedidoAlteracao.objects.create(
            reserva=reserva, situacao=PedidoAlteracao.AGUARDANDO_PAGAMENTO,
            data_anterior=reserva.data_reserva, inicio_anterior=time(18),
            fim_anterior=time(2), nova_data=reserva.data_reserva,
            novo_inicio=time(18), novo_fim=time(3), novas_horas_extras=1,
            valor_anterior=Decimal("900"), valor_novo=Decimal("1000"),
            diferenca=Decimal("100"),
            expira_em=timezone.now() + timedelta(minutes=30),
        )

        resposta = self.acao(reserva, "editar", {
            "nova_data": (self.hoje + timedelta(days=15)).isoformat(),
        })

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("pedido", resposta.json()["erro"])

    def test_sem_mudanca_e_recusado(self):
        reserva = self.criar_reserva(dias=10)

        resposta = self.acao(reserva, "editar", {})

        self.assertEqual(resposta.status_code, 400)


class TesteDevolucaoManual(BaseAcoes):
    def test_marcar_como_feita(self):
        reserva = self.criar_reserva(status="CANCELADA")
        pagamento = self.pagar(reserva, "900.00", online=False)
        Reserva.objects.filter(pk=reserva.pk).update(
            devolucao_manual_pendente=Decimal("900.00")
        )

        pendentes = self.client.get(
            "/api/painel/devolucoes-pendentes/", **self.admin
        ).json()
        resposta = self.acao(reserva, "devolucao-manual-feita", {"como": "PIX"})

        self.assertEqual(len(pendentes), 1)
        self.assertEqual(pendentes[0]["valor"], "900.00")
        self.assertEqual(resposta.status_code, 200, resposta.content)
        reserva.refresh_from_db()
        self.assertEqual(reserva.devolucao_manual_pendente, 0)
        pagamento.refresh_from_db()
        self.assertEqual(pagamento.valor_reembolsado, Decimal("900.00"))
        self.assertIn("PIX", Registro.objects.get(
            acao=Registro.DEVOLUCAO_MANUAL_FEITA).descricao)
        self.assertEqual(
            self.client.get("/api/painel/devolucoes-pendentes/", **self.admin).json(),
            [],
        )

    def test_sem_pendencia_e_recusado(self):
        reserva = self.criar_reserva()

        resposta = self.acao(reserva, "devolucao-manual-feita")

        self.assertEqual(resposta.status_code, 400)


class TesteConsultasDoPainel(BaseAcoes):
    def test_historico_geral_com_filtros(self):
        reserva = self.criar_reserva()
        Registro.objects.create(origem=Registro.ADMIN, acao=Registro.CRIADO,
                                descricao="Cupom NATAL criado.", objeto="Cupom NATAL")
        Registro.objects.create(origem=Registro.CLIENTE,
                                acao=Registro.CANCELAMENTO_PEDIDO,
                                descricao="pedido", reserva=reserva,
                                codigo_reserva=reserva.codigo_reserva)

        def get(extra=""):
            return self.client.get(f"/api/painel/historico/?{extra}", **self.admin).json()

        self.assertEqual(get()["total"], 2)
        self.assertEqual(get("tipo=cadastros")["itens"][0]["objeto"], "Cupom NATAL")
        self.assertEqual(get("tipo=reservas")["total"], 1)
        self.assertEqual(get("origem=CLIENTE")["total"], 1)
        self.assertEqual(get("busca=natal")["total"], 1)

    def test_indicadores(self):
        reserva = self.criar_reserva(dias=1)
        self.pagar(reserva, "900.00")
        self.criar_reserva(dias=3, status="CANCELAMENTO_SOLICITADO")
        Reserva.objects.filter(pk=reserva.pk).update(
            devolucao_manual_pendente=Decimal("50.00")
        )

        corpo = self.client.get("/api/painel/indicadores/", **self.admin).json()

        self.assertEqual(corpo["receita"], "900.00")
        self.assertEqual(corpo["proximas"], 2)
        self.assertEqual(corpo["pendencias"]["cancelamentos"], 1)
        self.assertEqual(corpo["pendencias"]["devolucoes_manuais"], 1)
        self.assertEqual(corpo["pendencias"]["devolucoes_manuais_valor"], "50.00")
        self.assertIn(corpo["fins_de_semana"]["total"], range(8, 11))

    def test_ficha_do_cliente(self):
        reserva = self.criar_reserva()
        self.pagar(reserva, "900.00")
        self.criar_reserva(dias=20, status="CANCELADA")

        corpo = self.client.get(
            f"/api/painel/clientes/{reserva.cliente_id}/", **self.admin
        ).json()

        self.assertEqual(corpo["nome"], "Maria")
        self.assertEqual(corpo["resumo"]["reservas"], 2)
        self.assertEqual(corpo["resumo"]["canceladas"], 1)
        self.assertEqual(corpo["resumo"]["total_pago"], "900.00")
        self.assertEqual(corpo["pagamentos"][0]["codigo_reserva"], reserva.codigo_reserva)

    def test_exportar_csv(self):
        reserva = self.criar_reserva(dias=2)
        self.pagar(reserva, "900.00")
        periodo = f"?inicio={self.hoje}&fim={self.hoje + timedelta(days=10)}"

        reservas = self.client.get(f"/api/painel/exportar/reservas/{periodo}", **self.admin)
        pagamentos = self.client.get(f"/api/painel/exportar/pagamentos/{periodo}", **self.admin)
        outro = self.client.get(f"/api/painel/exportar/senhas/{periodo}", **self.admin)

        self.assertEqual(reservas.status_code, 200)
        self.assertIn("attachment", reservas["Content-Disposition"])
        texto = reservas.content.decode("utf-8-sig")
        self.assertIn(reserva.codigo_reserva, texto)
        self.assertIn("900,00", texto)
        self.assertIn("Código;Data", texto)
        self.assertIn("ORDP1", pagamentos.content.decode("utf-8-sig"))
        self.assertEqual(outro.status_code, 404)

    def test_somente_admin(self):
        reserva = self.criar_reserva()
        for rota in (
            "/api/painel/historico/", "/api/painel/indicadores/",
            "/api/painel/devolucoes-pendentes/",
            f"/api/painel/clientes/{reserva.cliente_id}/",
            "/api/painel/exportar/reservas/",
        ):
            with self.subTest(rota=rota):
                self.assertEqual(
                    self.client.get(rota, **self.comum).status_code, 403
                )
