"""Comando zerar_dados_de_teste."""
from datetime import date, time, timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from adicionais.models import Adicional
from clientes.models import Cliente
from config.autenticacao import novo_token
from configuracao_laje.models import ConfiguracaoReserva
from cupons.models import Cupom
from dias_bloqueados.models import DiaBloqueado
from historico.models import Registro
from pagamentos.models import Pagamento
from reservas.models import PedidoAlteracao, Reserva, ReservaAdicional, StatusReserva
from users.models import CadastroPendente, ReinicioSenha


class TesteZerarDados(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="x", is_staff=True)
        self.super = User.objects.create_superuser("dono", password="x")
        novo_token(self.admin)

        self.conta = User.objects.create_user("cliente@teste.com", password="x")
        novo_token(self.conta)
        ReinicioSenha.objects.create(
            user=self.conta, token_hash="a" * 64,
            expira_em=timezone.now() + timedelta(hours=1),
        )
        CadastroPendente.objects.create(
            email="novo@teste.com", nome="Novo", cpf="1", telefone="2",
            token_hash="b" * 64, expira_em=timezone.now() + timedelta(hours=1),
        )

        self.config = ConfiguracaoReserva.objects.create(telefone="(21) 9999-0000")
        self.adicional = Adicional.objects.create(nome="Som", valor=Decimal("100"))
        self.cupom = Cupom.objects.create(
            codigo="LAJE10", tipo_desconto="fixo", valor=Decimal("10"),
            uso_maximo=5, uso_atual=3, validade=date.today() + timedelta(days=30),
        )
        self.dia = DiaBloqueado.objects.create(data=date.today() + timedelta(days=9), motivo="Obra")

        cliente = Cliente.objects.create(
            nome="Maria", cpf="12345678901", telefone="21999999999",
            email="cliente@teste.com", user=self.conta,
        )
        status, _ = StatusReserva.objects.get_or_create(nome="CONFIRMADA")
        reserva = Reserva.objects.create(
            cliente=cliente, status=status, cupom=self.cupom,
            data_reserva=date.today() + timedelta(days=20),
            hora_inicio=time(14, 0), hora_fim=time(22, 0),
            valor_base=Decimal("700"), valor_total=Decimal("790"),
            codigo_reserva="LDM-ZERAR1",
        )
        ReservaAdicional.objects.create(reserva=reserva, adicional=self.adicional, valor_unitario_momento=Decimal("100"), valor_total=Decimal("100"))
        Pagamento.objects.create(
            reserva=reserva, forma_pagamento="PIX", status_pagamento="APROVADO",
            valor_pago=Decimal("790"), data_pagamento=timezone.now(),
        )
        PedidoAlteracao.objects.create(
            reserva=reserva, situacao="REJEITADO",
            data_anterior=reserva.data_reserva, inicio_anterior=time(14, 0), fim_anterior=time(22, 0),
            nova_data=reserva.data_reserva, novo_inicio=time(15, 0), novo_fim=time(23, 0),
            valor_anterior=Decimal("790"), valor_novo=Decimal("790"), diferenca=Decimal("0"),
        )
        Registro.objects.create(origem="SISTEMA", acao="RESERVA_CRIADA", reserva=reserva)

    def rodar(self, *args):
        saida = StringIO()
        call_command("zerar_dados_de_teste", *args, stdout=saida)
        return saida.getvalue()

    def test_sem_confirmar_nao_apaga_nada(self):
        texto = self.rodar()
        self.assertIn("Reservas: 1", texto)
        self.assertIn("Contas de cliente (login): 1", texto)
        self.assertIn("--confirmar", texto)
        self.assertEqual(Reserva.objects.count(), 1)
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(Cupom.objects.get().uso_atual, 3)

    def test_confirmar_apaga_reservas_clientes_e_contas(self):
        self.rodar("--confirmar")
        for modelo in (Reserva, ReservaAdicional, Pagamento, PedidoAlteracao,
                       Cliente, CadastroPendente, ReinicioSenha, Registro):
            self.assertEqual(modelo.objects.count(), 0, modelo.__name__)
        self.assertFalse(User.objects.filter(username="cliente@teste.com").exists())

    def test_confirmar_mantem_configuracoes_e_administradores(self):
        self.rodar("--confirmar")
        self.assertTrue(User.objects.filter(username="admin").exists())
        self.assertTrue(User.objects.filter(username="dono").exists())
        self.assertEqual(ConfiguracaoReserva.objects.get().telefone, "(21) 9999-0000")
        self.assertTrue(Adicional.objects.filter(pk=self.adicional.pk).exists())
        self.assertTrue(DiaBloqueado.objects.filter(pk=self.dia.pk).exists())
        self.assertTrue(StatusReserva.objects.filter(nome="CONFIRMADA").exists())

    def test_cupom_fica_com_contador_zerado(self):
        self.rodar("--confirmar")
        cupom = Cupom.objects.get()
        self.assertEqual(cupom.codigo, "LAJE10")
        self.assertEqual(cupom.uso_atual, 0)

    def test_rodar_duas_vezes_nao_da_erro(self):
        self.rodar("--confirmar")
        self.assertIn("Reservas: 0", self.rodar("--confirmar"))

    def test_apaga_aceites_e_mantem_documentos(self):
        from documentos.models import Aceite, Documento

        documento = Documento.objects.create(
            tipo=Documento.LOCACAO, versao=1, titulo="Termos", conteudo="Texto"
        ).publicar()
        Aceite.objects.create(
            documento=documento, cliente=Cliente.objects.get(), reserva=Reserva.objects.get(),
            natureza=Aceite.ACEITE, origem=Aceite.RESERVA_ONLINE,
        )
        self.assertIn("Aceites de documentos: 1", self.rodar())
        self.rodar("--confirmar")
        self.assertEqual(Aceite.objects.count(), 0)
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertTrue(Documento.objects.filter(pk=documento.pk).exists())
