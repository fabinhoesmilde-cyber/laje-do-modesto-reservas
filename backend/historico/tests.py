"""
Histórico (quem fez o quê) e rotas de reserva e pagamento só de leitura.

A rede é sempre simulada: o Mercado Pago nunca é chamado de verdade.
"""
from datetime import time, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from adicionais.models import Adicional
from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from cupons.models import Cupom
from historico.models import Registro
from pagamentos import confirmacao, mercadopago
from pagamentos.models import Pagamento
from reservas.apoio_testes import criar_login_do_cliente, postar_reserva
from reservas.models import PedidoAlteracao, Reserva, StatusReserva
from reservas.pagamento_reserva import expirar_vencidas
from reservas.apoio_testes import contratada_ha

STATUS = (
    "CONFIRMADA", "CANCELADA", "ALTERACAO_SOLICITADA",
    "CANCELAMENTO_SOLICITADO", "AGUARDANDO_PAGAMENTO", "EXPIRADA",
)


def order(referencia, valor="700.00", status="processed", order_id="ORDH1"):
    return mercadopago.interpretar_order({
        "id": order_id,
        "external_reference": referencia,
        "status": status,
        "status_detail": "accredited" if status == "processed" else status,
        "total_amount": valor,
        "total_paid_amount": valor if status == "processed" else "0.00",
        "transactions": {"payments": [
            {"id": "PAYH1", "payment_method": {"type": "bank_transfer"}}
        ]},
    })


class BaseHistorico(TestCase):
    def setUp(self):
        for nome in STATUS:
            StatusReserva.objects.get_or_create(nome=nome)

        ConfiguracaoReserva.objects.update_or_create(
            pk=1,
            defaults={
                "valor_base": Decimal("700.00"),
                "valor_hora_extra": Decimal("100.00"),
            },
        )

        self.admin_user = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.admin = {
            "HTTP_AUTHORIZATION":
                f"Token {Token.objects.create(user=self.admin_user).key}"
        }

        self.cliente = Cliente.objects.create(
            nome="Maria Teste", cpf="529.982.247-25",
            telefone="21999999999", email="maria@teste.com",
        )
        self.login = criar_login_do_cliente(self.cliente)
        self.hoje = timezone.localdate()

    def reserva(self, dias=20, status="CONFIRMADA", **extra):
        return Reserva.objects.create(
            cliente=self.cliente,
            status=StatusReserva.objects.get(nome=status),
            data_reserva=self.hoje + timedelta(days=dias),
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
            **extra,
        )

    def ultimo(self, **filtro):
        return Registro.objects.filter(**filtro).order_by("-id").first()


class TesteRotasSoLeitura(BaseHistorico):
    def test_reservas_pagamentos_e_status_nao_aceitam_escrita(self):
        reserva = self.reserva()
        pagamento = Pagamento.objects.create(
            reserva=reserva, forma_pagamento="PIX",
            status_pagamento="APROVADO", valor_pago=Decimal("700.00"),
            data_pagamento=timezone.now(),
        )
        status_id = reserva.status_id

        rotas = [
            ("/api/reservas/", f"/api/reservas/{reserva.id}/"),
            ("/api/pagamentos/", f"/api/pagamentos/{pagamento.id}/"),
            ("/api/status-reserva/", f"/api/status-reserva/{status_id}/"),
        ]

        for lista, item in rotas:
            with self.subTest(rota=lista):
                self.assertEqual(
                    self.client.get(lista, **self.admin).status_code, 200
                )
                self.assertEqual(
                    self.client.get(item, **self.admin).status_code, 200
                )
                self.assertEqual(self.client.post(
                    lista, {}, content_type="application/json", **self.admin
                ).status_code, 405)
                for metodo in ("put", "patch"):
                    self.assertEqual(getattr(self.client, metodo)(
                        item, {"valor_total": "1.00"},
                        content_type="application/json", **self.admin,
                    ).status_code, 405)
                self.assertEqual(
                    self.client.delete(item, **self.admin).status_code, 405
                )

        reserva.refresh_from_db()
        self.assertEqual(reserva.valor_total, Decimal("700.00"))
        self.assertTrue(Pagamento.objects.filter(pk=pagamento.pk).exists())


class TesteHistoricoDaReserva(BaseHistorico):
    def test_cliente_cria_reserva(self):
        resposta = postar_reserva(self.client, {
            "data": (self.hoje + timedelta(days=30)).isoformat(),
            "hora_inicio": "18:00",
            "convidados": 30,
        }, **self.login)

        self.assertEqual(resposta.status_code, 201, resposta.content)
        registro = self.ultimo(acao=Registro.RESERVA_CRIADA)
        self.assertEqual(registro.origem, Registro.CLIENTE)
        self.assertEqual(registro.usuario, self.cliente.user)
        self.assertEqual(
            registro.reserva.codigo_reserva, resposta.json()["codigo_reserva"]
        )
        self.assertEqual(registro.codigo_reserva, registro.reserva.codigo_reserva)

    def test_admin_cria_reserva(self):
        resposta = self.client.post("/api/painel/nova-reserva/", {
            "cliente": {
                "nome": "João", "cpf": "111.444.777-35",
                "telefone": "21988887777", "email": "joao@teste.com",
            },
            "data": (self.hoje + timedelta(days=40)).isoformat(),
            "hora_inicio": "18:00",
            "convidados": 20,
            "cobranca": "PAGO_POR_FORA",
            "forma_pagamento": "DINHEIRO",
        }, content_type="application/json", **self.admin)

        self.assertEqual(resposta.status_code, 201, resposta.content)
        registro = self.ultimo(acao=Registro.RESERVA_CRIADA)
        self.assertEqual(registro.origem, Registro.ADMIN)
        self.assertEqual(registro.usuario_nome, "chefe")
        self.assertIn("administrador", registro.descricao)

    def test_pagamento_aprovado_pelo_mercado_pago(self):
        reserva = self.reserva(
            status="AGUARDANDO_PAGAMENTO", pagamento_order_id="ORDH1",
            expira_em=timezone.now() + timedelta(minutes=30),
        )

        with patch.object(
            mercadopago, "consultar_order",
            return_value=order(reserva.codigo_reserva),
        ):
            confirmacao.processar_order("ORDH1")

        registro = self.ultimo(acao=Registro.PAGAMENTO_APROVADO)
        self.assertEqual(registro.origem, Registro.MERCADO_PAGO)
        self.assertIsNone(registro.usuario)
        self.assertEqual(registro.reserva, reserva)
        self.assertIn("700,00", registro.descricao)

    def test_aviso_repetido_nao_duplica_o_registro(self):
        reserva = self.reserva(
            status="AGUARDANDO_PAGAMENTO", pagamento_order_id="ORDH1",
            expira_em=timezone.now() + timedelta(minutes=30),
        )

        with patch.object(
            mercadopago, "consultar_order",
            return_value=order(reserva.codigo_reserva),
        ):
            confirmacao.processar_order("ORDH1")
            confirmacao.processar_order("ORDH1")

        self.assertEqual(
            Registro.objects.filter(acao=Registro.PAGAMENTO_APROVADO).count(), 1
        )

    def test_prazo_de_pagamento_vencido(self):
        reserva = self.reserva(
            status="AGUARDANDO_PAGAMENTO",
            expira_em=timezone.now() - timedelta(minutes=1),
        )

        expirar_vencidas()

        registro = self.ultimo(acao=Registro.RESERVA_EXPIRADA)
        self.assertEqual(registro.origem, Registro.SISTEMA)
        self.assertEqual(registro.reserva, reserva)

    def test_cliente_cancela_dentro_do_prazo(self):
        reserva = self.reserva(dias=20)

        self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **self.login,
        )

        registro = self.ultimo(acao=Registro.RESERVA_CANCELADA)
        self.assertEqual(registro.origem, Registro.CLIENTE)
        self.assertEqual(registro.reserva, reserva)

    def test_cancelamento_pedido_e_aprovado_pelo_admin(self):
        reserva = contratada_ha(self.reserva(dias=3))

        self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **self.login,
        )
        resposta = self.client.post(
            "/api/aprovar-cancelamento/",
            {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json", **self.admin,
        )

        self.assertEqual(resposta.status_code, 200, resposta.content)
        pedido = self.ultimo(acao=Registro.CANCELAMENTO_PEDIDO)
        self.assertEqual(pedido.origem, Registro.CLIENTE)
        aprovado = self.ultimo(acao=Registro.CANCELAMENTO_APROVADO)
        self.assertEqual(aprovado.usuario, self.admin_user)

    def test_cancelamento_rejeitado_pelo_admin(self):
        reserva = self.reserva(dias=3, status="CANCELAMENTO_SOLICITADO")

        self.client.post(
            "/api/rejeitar-cancelamento/",
            {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json", **self.admin,
        )

        registro = self.ultimo(acao=Registro.CANCELAMENTO_REJEITADO)
        self.assertEqual(registro.origem, Registro.ADMIN)

    def test_alteracao_pedida_e_aprovada(self):
        reserva = self.reserva(dias=20)
        nova = (self.hoje + timedelta(days=25)).isoformat()

        pedido = self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/alterar/",
            {"nova_data": nova, "novo_horario_inicio": "18:00"},
            content_type="application/json", **self.login,
        )
        self.assertEqual(pedido.status_code, 200, pedido.content)

        aprovado = self.client.post(
            "/api/aprovar-alteracao/",
            {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json", **self.admin,
        )
        self.assertEqual(aprovado.status_code, 200, aprovado.content)

        registro = self.ultimo(acao=Registro.ALTERACAO_PEDIDA)
        self.assertEqual(registro.origem, Registro.CLIENTE)
        self.assertIn("→", registro.descricao)
        registro = self.ultimo(acao=Registro.ALTERACAO_APROVADA)
        self.assertEqual(registro.usuario, self.admin_user)

    def test_alteracao_rejeitada(self):
        reserva = self.reserva(dias=20)
        self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/alterar/",
            {
                "nova_data": (self.hoje + timedelta(days=25)).isoformat(),
                "novo_horario_inicio": "18:00",
            },
            content_type="application/json", **self.login,
        )

        self.client.post(
            "/api/rejeitar-alteracao/",
            {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json", **self.admin,
        )

        self.assertIsNotNone(self.ultimo(acao=Registro.ALTERACAO_REJEITADA))

    def test_diferenca_da_alteracao_paga(self):
        reserva = self.reserva(dias=20)
        pedido = PedidoAlteracao.objects.create(
            reserva=reserva, situacao=PedidoAlteracao.AGUARDANDO_PAGAMENTO,
            data_anterior=reserva.data_reserva, inicio_anterior=time(18, 0),
            fim_anterior=time(2, 0), nova_data=reserva.data_reserva,
            novo_inicio=time(18, 0), novo_fim=time(3, 0),
            novas_horas_extras=1, valor_anterior=Decimal("700.00"),
            valor_novo=Decimal("800.00"), diferenca=Decimal("100.00"),
            pagamento_order_id="ORDALT9",
        )

        with patch.object(
            mercadopago, "consultar_order",
            return_value=order(
                pedido.codigo_cobranca, "100.00", order_id="ORDALT9"
            ),
        ):
            confirmacao.processar_order("ORDALT9")

        registro = self.ultimo(acao=Registro.ALTERACAO_PAGA)
        self.assertEqual(registro.origem, Registro.MERCADO_PAGO)
        self.assertEqual(registro.reserva, reserva)

    def test_acao_recusada_nao_deixa_registro(self):
        reserva = self.reserva(dias=-2)  # data passada: não cancela

        resposta = self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **self.login,
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Registro.objects.exists())


class TesteRotaDoHistorico(BaseHistorico):
    def test_admin_ve_o_historico_da_reserva_do_mais_novo_ao_mais_antigo(self):
        reserva = contratada_ha(self.reserva(dias=3))
        self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **self.login,
        )
        self.client.post(
            "/api/rejeitar-cancelamento/",
            {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json", **self.admin,
        )

        resposta = self.client.get(
            f"/api/reservas/{reserva.id}/historico/", **self.admin
        )

        self.assertEqual(resposta.status_code, 200)
        itens = resposta.json()
        self.assertEqual(
            [item["acao"] for item in itens],
            [Registro.CANCELAMENTO_REJEITADO, Registro.CANCELAMENTO_PEDIDO],
        )
        self.assertEqual(itens[0]["quem"], "chefe")
        self.assertEqual(itens[1]["quem"], "Maria Teste")
        self.assertIn("quando", itens[0])
        self.assertIn("descricao", itens[0])

    def test_somente_admin_ve(self):
        reserva = self.reserva()

        resposta = self.client.get(
            f"/api/reservas/{reserva.id}/historico/", **self.login
        )

        self.assertEqual(resposta.status_code, 403)


class TesteHistoricoDoCadastro(BaseHistorico):
    def test_cupom_criado_alterado_e_excluido(self):
        criado = self.client.post("/api/cupons/", {
            "codigo": "PROMO10", "tipo_desconto": "percentual",
            "valor": "10.00", "uso_maximo": 5, "ativo": True,
            "data_inicio": self.hoje.isoformat(),
            "data_fim": (self.hoje + timedelta(days=60)).isoformat(),
            "validade": (self.hoje + timedelta(days=90)).isoformat(),
        }, content_type="application/json", **self.admin)
        self.assertEqual(criado.status_code, 201, criado.content)
        cupom_id = criado.json()["id"]

        self.client.patch(
            f"/api/cupons/{cupom_id}/", {"valor": "15.00"},
            content_type="application/json", **self.admin,
        )
        self.client.delete(f"/api/cupons/{cupom_id}/", **self.admin)

        acoes = list(
            Registro.objects.filter(objeto__icontains="PROMO10")
            .order_by("id").values_list("acao", flat=True)
        )
        self.assertEqual(
            acoes, [Registro.CRIADO, Registro.ALTERADO, Registro.EXCLUIDO]
        )
        alterado = self.ultimo(acao=Registro.ALTERADO)
        self.assertIn("10.00", alterado.descricao)
        self.assertIn("15.00", alterado.descricao)
        self.assertEqual(alterado.usuario, self.admin_user)

    def test_adicional_e_dia_bloqueado(self):
        adicional = Adicional.objects.create(nome="Som", valor=Decimal("200"))

        self.client.patch(
            f"/api/adicionais/{adicional.id}/", {"ativo": False},
            content_type="application/json", **self.admin,
        )
        self.client.post("/api/dias-bloqueados/", {
            "data": (self.hoje + timedelta(days=60)).isoformat(),
            "motivo": "Manutenção",
        }, content_type="application/json", **self.admin)

        self.assertTrue(Registro.objects.filter(
            acao=Registro.ALTERADO, objeto__icontains="Som"
        ).exists())
        self.assertTrue(Registro.objects.filter(
            acao=Registro.CRIADO, objeto__icontains="bloque"
        ).exists())

    def test_alterar_sem_mudar_nada_nao_registra(self):
        adicional = Adicional.objects.create(nome="Som", valor=Decimal("200"))

        self.client.patch(
            f"/api/adicionais/{adicional.id}/", {"nome": "Som"},
            content_type="application/json", **self.admin,
        )

        self.assertFalse(Registro.objects.exists())

    def test_configuracao_de_valores_e_horarios(self):
        self.client.put("/api/configuracao-laje/reserva/", {
            "valor_base": "750.00",
        }, content_type="application/json", **self.admin)

        registro = self.ultimo(acao=Registro.ALTERADO)
        self.assertIn("700.00", registro.descricao)
        self.assertIn("750.00", registro.descricao)

    def test_cupom_recusado_nao_registra(self):
        Cupom.objects.create(
            codigo="DUP", tipo_desconto="percentual",
            valor=Decimal("5"), uso_maximo=1,
            validade=self.hoje + timedelta(days=90),
        )

        resposta = self.client.post("/api/cupons/", {
            "codigo": "DUP", "tipo_desconto": "percentual",
            "valor": "5.00", "uso_maximo": 1,
            "data_inicio": self.hoje.isoformat(),
            "data_fim": (self.hoje + timedelta(days=60)).isoformat(),
            "validade": (self.hoje + timedelta(days=90)).isoformat(),
        }, content_type="application/json", **self.admin)

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Registro.objects.exists())


class TesteRegistroNaoSeMexe(BaseHistorico):
    def test_admin_do_django_so_le(self):
        from django.contrib import admin as django_admin

        modelo_admin = django_admin.site._registry[Registro]
        pedido = type("Pedido", (), {"user": self.admin_user})()

        self.assertFalse(modelo_admin.has_add_permission(pedido))
        self.assertFalse(modelo_admin.has_change_permission(pedido))
        self.assertFalse(modelo_admin.has_delete_permission(pedido))
