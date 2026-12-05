"""
Desempenho: o número de consultas ao banco das rotas mais usadas não pode
crescer junto com o número de reservas.

Cada rota é chamada com poucas reservas e depois com muitas; a quantidade
de consultas tem de ser a mesma (ou quase: no máximo `FOLGA` a mais).
"""
from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.authtoken.models import Token

from adicionais.models import Adicional
from clientes.models import Cliente
from cupons.models import Cupom
from historico.models import Registro
from pagamentos.models import Pagamento
from reservas.apoio_testes import criar_login_do_cliente
from reservas.models import (
    PedidoAlteracao,
    Reserva,
    ReservaAdicional,
    StatusReserva,
)

FOLGA = 2


class TesteConsultasNaoCrescem(TestCase):
    def setUp(self):
        for nome in ("CONFIRMADA", "CANCELADA", "ALTERACAO_SOLICITADA"):
            StatusReserva.objects.get_or_create(nome=nome)

        admin = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.admin = {
            "HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=admin).key}"
        }

        self.cliente = Cliente.objects.create(
            nome="Maria", cpf="529.982.247-25",
            telefone="21999999999", email="maria@teste.com",
        )
        self.login = criar_login_do_cliente(self.cliente)

        self.som = Adicional.objects.create(nome="Som", valor=Decimal("200"))
        self.bolo = Adicional.objects.create(nome="Bolo", valor=Decimal("150"))
        self.cupom = Cupom.objects.create(
            codigo="PROMO", tipo_desconto="percentual", valor=Decimal("10"),
            uso_maximo=100, validade=timezone.localdate() + timedelta(days=400),
        )
        self.criadas = 0

    def criar(self, quantidade):
        """Reservas completas: cupom, adicionais, pagamento, pedido, histórico."""
        hoje = timezone.localdate()
        confirmada = StatusReserva.objects.get(nome="CONFIRMADA")

        for _ in range(quantidade):
            self.criadas += 1
            n = self.criadas
            cliente = Cliente.objects.create(
                nome=f"Cliente {n}", cpf=f"{n:011d}",
                telefone="21999999999", email=f"c{n}@teste.com",
            ) if n % 2 else self.cliente
            reserva = Reserva.objects.create(
                cliente=cliente, status=confirmada, cupom=self.cupom,
                data_reserva=hoje + timedelta(days=10 + n),
                hora_inicio=time(18, 0), hora_fim=time(2, 0),
                valor_base=Decimal("700"), valor_total=Decimal("900"),
            )
            for adicional in (self.som, self.bolo):
                ReservaAdicional.objects.create(
                    reserva=reserva, adicional=adicional, quantidade=1,
                    valor_unitario_momento=adicional.valor,
                    valor_total=adicional.valor,
                )
            Pagamento.objects.create(
                reserva=reserva, forma_pagamento="PIX",
                status_pagamento="APROVADO", valor_pago=Decimal("900"),
                data_pagamento=timezone.now(), codigo_transacao=f"ORD{n}",
            )
            PedidoAlteracao.objects.create(
                reserva=reserva, situacao=PedidoAlteracao.REJEITADO,
                data_anterior=reserva.data_reserva, inicio_anterior=time(18),
                fim_anterior=time(2), nova_data=reserva.data_reserva,
                novo_inicio=time(19), novo_fim=time(3),
                valor_anterior=Decimal("900"), valor_novo=Decimal("900"),
                diferenca=Decimal("0"), decidido_em=timezone.now(),
            )
            Registro.objects.create(
                origem=Registro.SISTEMA, acao=Registro.RESERVA_CRIADA,
                descricao="teste", reserva=reserva,
            )

    def consultas(self, rota, cabecalho):
        with CaptureQueriesContext(connection) as contexto:
            resposta = self.client.get(rota, **cabecalho)
        self.assertEqual(resposta.status_code, 200, resposta.content[:300])
        return len(contexto.captured_queries)

    def conferir(self, rota, cabecalho):
        self.criar(3)
        poucas = self.consultas(rota, cabecalho)
        self.criar(15)
        muitas = self.consultas(rota, cabecalho)

        self.assertLessEqual(
            muitas, poucas + FOLGA,
            f"{rota}: {poucas} consultas com 3 reservas, {muitas} com 18",
        )

    def test_lista_de_reservas_do_painel(self):
        self.conferir("/api/reservas/", self.admin)

    def test_lista_de_clientes(self):
        self.conferir("/api/clientes/", self.admin)

    def test_pagamentos_do_painel(self):
        self.conferir("/api/painel/pagamentos/", self.admin)

    def test_relatorio_do_painel(self):
        hoje = timezone.localdate()
        self.conferir(
            f"/api/painel/relatorio/?inicio={hoje}&fim={hoje + timedelta(days=60)}",
            self.admin,
        )

    def test_lista_de_pagamentos(self):
        self.conferir("/api/pagamentos/", self.admin)

    def test_minhas_reservas_do_cliente(self):
        self.conferir("/api/cliente/minhas-reservas/", self.login)

    def test_disponibilidade_publica(self):
        self.conferir("/api/disponibilidade/", {})
