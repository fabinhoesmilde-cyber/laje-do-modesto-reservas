"""
Painel do administrador: horários configuráveis, nova reserva sem
cobrança, pagamentos e relatório.
"""
from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from adicionais.models import Adicional
from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from pagamentos.models import Pagamento
from reservas.models import Reserva, ReservaAdicional, StatusReserva
from reservas.regras import horario_inicio_valido, horas_extras_maximas


class BasePainel(TestCase):
    def setUp(self):
        for nome in ("CONFIRMADA", "CANCELADA", "AGUARDANDO_PAGAMENTO"):
            StatusReserva.objects.get_or_create(nome=nome)

        ConfiguracaoReserva.objects.update_or_create(
            pk=1,
            defaults={
                "valor_base": Decimal("700.00"),
                "valor_hora_extra": Decimal("100.00"),
                # Sem taxa de serviço: a taxa tem os próprios testes
                # em test_taxa_servico.py.
                "taxa_servico": Decimal("0"),
            },
        )

        admin = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.admin = {
            "HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=admin).key}"
        }
        comum = get_user_model().objects.create_user(
            username="cliente", password="Senha-De-Teste-2026!"
        )
        self.comum = {
            "HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=comum).key}"
        }

        self.som = Adicional.objects.create(nome="Som", valor=Decimal("200.00"))
        self.hoje = timezone.localdate()

    def criar_reserva(self, dias=10, status="CONFIRMADA", valor="900.00"):
        cliente, _ = Cliente.objects.get_or_create(
            cpf="529.982.247-25",
            defaults=dict(nome="Maria", telefone="21999999999",
                          email="maria@teste.com"),
        )
        return Reserva.objects.create(
            cliente=cliente,
            status=StatusReserva.objects.get(nome=status),
            data_reserva=self.hoje + timedelta(days=dias),
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal("700.00"),
            valor_total=Decimal(valor),
        )


class TesteHorarios(BasePainel):
    def salvar(self, dados, cabecalho=None):
        return self.client.put(
            "/api/configuracao-laje/reserva/", dados,
            content_type="application/json", **(cabecalho or self.admin),
        )

    def test_padrao_continua_08_as_21_ate_05(self):
        self.assertTrue(horario_inicio_valido(time(8, 0)))
        self.assertTrue(horario_inicio_valido(time(21, 0)))
        self.assertFalse(horario_inicio_valido(time(22, 0)))
        self.assertEqual(horas_extras_maximas(self.hoje, time(18, 0)), 3)

    def test_admin_muda_os_horarios_e_as_regras_seguem(self):
        resposta = self.salvar({
            "hora_inicio_minima": "10:00",
            "hora_inicio_maxima": "18:00",
            "hora_limite_fim": "03:00",
        })

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertFalse(horario_inicio_valido(time(9, 0)))
        self.assertFalse(horario_inicio_valido(time(19, 0)))
        self.assertTrue(horario_inicio_valido(time(18, 0)))
        # 18:00 + 8h = 02:00; até 03:00 cabe 1 hora extra
        self.assertEqual(horas_extras_maximas(self.hoje, time(18, 0)), 1)

    def test_ultimo_inicio_precisa_caber_as_8_horas(self):
        resposta = self.salvar({
            "hora_inicio_maxima": "22:00", "hora_limite_fim": "05:00",
        })

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("hora_inicio_maxima", resposta.json())

    def test_somente_horas_cheias(self):
        resposta = self.salvar({"hora_inicio_minima": "08:30"})

        self.assertEqual(resposta.status_code, 400)

    def test_cliente_nao_muda_horarios(self):
        resposta = self.salvar({"hora_inicio_minima": "10:00"}, self.comum)

        self.assertEqual(resposta.status_code, 403)

    def test_site_le_os_horarios(self):
        corpo = self.client.get("/api/configuracao-laje/reserva/").json()

        self.assertEqual(corpo["hora_inicio_minima"][:5], "08:00")
        self.assertEqual(corpo["hora_limite_fim"][:5], "05:00")


class TesteNovaReservaDoAdmin(BasePainel):
    def dados(self, **mudancas):
        dados = {
            "cliente": {
                "nome": "João Balcão",
                "cpf": "111.444.777-35",
                "telefone": "21988887777",
                "email": "joao@teste.com",
            },
            "data": (self.hoje + timedelta(days=20)).isoformat(),
            "hora_inicio": "18:00",
            "horas_extras": 1,
            "adicionais": [self.som.id],
            "convidados": 40,
            "cobranca": "SEM_COBRANCA",
        }
        dados.update(mudancas)
        return dados

    def criar(self, dados, cabecalho=None):
        return self.client.post(
            "/api/painel/nova-reserva/", dados,
            content_type="application/json", **(cabecalho or self.admin),
        )

    def test_cria_confirmada_com_cliente_novo(self):
        resposta = self.criar(self.dados())

        self.assertEqual(resposta.status_code, 201, resposta.content)
        reserva = Reserva.objects.get(
            codigo_reserva=resposta.json()["codigo_reserva"]
        )
        self.assertEqual(reserva.status.nome, "CONFIRMADA")
        self.assertEqual(reserva.valor_total, Decimal("1000.00"))
        self.assertEqual(reserva.hora_fim, time(3, 0))
        self.assertEqual(reserva.cliente.nome, "João Balcão")
        self.assertIsNone(reserva.cliente.user)
        self.assertTrue(
            ReservaAdicional.objects.filter(reserva=reserva).exists()
        )
        self.assertFalse(Pagamento.objects.exists())
        self.assertIn("administrador", reserva.observacao)

    def test_envia_email_de_confirmacao(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.criar(self.dados())

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["joao@teste.com"])

    def test_reaproveita_cliente_pelo_cpf(self):
        existente = Cliente.objects.create(
            nome="João Antigo", cpf="111.444.777-35",
            telefone="21900000000", email="antigo@teste.com",
        )

        resposta = self.criar(self.dados())

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertEqual(
            Reserva.objects.get().cliente_id, existente.id
        )

    def test_pago_por_fora_registra_pagamento_que_nao_volta_sozinho(self):
        resposta = self.criar(self.dados(
            cobranca="PAGO_POR_FORA", forma_pagamento="DINHEIRO",
            desconto="100.00",
        ))

        self.assertEqual(resposta.status_code, 201, resposta.content)
        pagamento = Pagamento.objects.get()
        self.assertEqual(pagamento.status_pagamento, "PAGO_POR_FORA")
        self.assertEqual(pagamento.valor_pago, Decimal("900.00"))
        self.assertFalse(pagamento.codigo_transacao)

    def test_simular_nao_grava(self):
        resposta = self.criar(self.dados(simular=True))

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()["valor_total"], "1000.00")
        self.assertFalse(Reserva.objects.exists())
        self.assertFalse(Cliente.objects.exists())

    def test_data_ocupada_e_recusada(self):
        ocupada = self.criar_reserva(dias=20)

        resposta = self.criar(self.dados(data=ocupada.data_reserva.isoformat()))

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Reserva.objects.count(), 1)

    def test_cpf_invalido_e_recusado(self):
        dados = self.dados()
        dados["cliente"]["cpf"] = "123.456.789-00"

        resposta = self.criar(dados)

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Reserva.objects.exists())

    def test_email_de_outro_cliente_e_recusado(self):
        Cliente.objects.create(
            nome="Outra", cpf="529.982.247-25",
            telefone="21900000000", email="joao@teste.com",
        )

        resposta = self.criar(self.dados())

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Reserva.objects.exists())

    def test_somente_admin(self):
        resposta = self.criar(self.dados(), self.comum)

        self.assertEqual(resposta.status_code, 403)


class TestePagamentosERelatorio(BasePainel):
    def setUp(self):
        super().setUp()
        reserva = self.criar_reserva(dias=5)
        Pagamento.objects.create(
            reserva=reserva, forma_pagamento="PIX",
            status_pagamento="REEMBOLSADO_PARCIAL",
            valor_pago=Decimal("900.00"), valor_reembolsado=Decimal("200.00"),
            data_pagamento=timezone.now(), codigo_transacao="ORD1",
        )
        Pagamento.objects.create(
            reserva=reserva, forma_pagamento="Dinheiro",
            status_pagamento="PAGO_POR_FORA",
            valor_pago=Decimal("100.00"), data_pagamento=timezone.now(),
        )
        ReservaAdicional.objects.create(
            reserva=reserva, adicional=self.som, quantidade=1,
            valor_unitario_momento=Decimal("200.00"),
            valor_total=Decimal("200.00"),
        )
        self.criar_reserva(dias=6, status="CANCELADA")
        self.reserva = reserva

    def periodo(self):
        inicio = self.hoje.isoformat()
        fim = (self.hoje + timedelta(days=30)).isoformat()
        return f"?inicio={inicio}&fim={fim}"

    def test_totais_de_pagamentos(self):
        resposta = self.client.get(
            "/api/painel/pagamentos/" + self.periodo(), **self.admin
        )

        self.assertEqual(resposta.status_code, 200, resposta.content)
        totais = resposta.json()["totais"]
        self.assertEqual(totais["recebido"], "1000.00")
        self.assertEqual(totais["devolvido"], "200.00")
        self.assertEqual(totais["liquido"], "800.00")
        self.assertEqual(totais["pelo_mercado_pago"], "900.00")
        self.assertEqual(totais["por_fora"], "100.00")

    def test_filtro_por_situacao(self):
        corpo = self.client.get(
            "/api/painel/pagamentos/" + self.periodo()
            + "&status=PAGO_POR_FORA",
            **self.admin,
        ).json()

        self.assertEqual(len(corpo["pagamentos"]), 1)

    def test_relatorio_do_periodo(self):
        corpo = self.client.get(
            "/api/painel/relatorio/" + self.periodo(), **self.admin
        ).json()

        self.assertEqual(corpo["resumo"]["reservas"], 1)
        self.assertEqual(corpo["resumo"]["canceladas"], 1)
        self.assertEqual(corpo["resumo"]["faturamento"], "900.00")
        self.assertEqual(corpo["adicionais"][0]["nome"], "Som")
        self.assertEqual(corpo["por_status"]["CANCELADA"], 1)

    def test_periodo_invalido(self):
        resposta = self.client.get(
            "/api/painel/relatorio/?inicio=2026-05-10&fim=2026-05-01",
            **self.admin,
        )

        self.assertEqual(resposta.status_code, 400)

    def test_somente_admin(self):
        for rota in ("pagamentos", "relatorio"):
            resposta = self.client.get(f"/api/painel/{rota}/", **self.comum)
            self.assertEqual(resposta.status_code, 403)


class TesteNovaReservaRecusada(BasePainel):
    """Cada dado inválido é recusado com mensagem e nada é gravado."""
    dados = TesteNovaReservaDoAdmin.dados
    criar = TesteNovaReservaDoAdmin.criar

    def test_dados_invalidos(self):
        ontem = (self.hoje - timedelta(days=1)).isoformat()
        sem_email = self.dados()
        sem_email["cliente"]["email"] = ""
        casos = {
            "cliente ausente": self.dados(cliente="Maria"),
            "cliente novo sem e-mail": sem_email,
            "data inválida": self.dados(data="2026-13-40"),
            "data no passado": self.dados(data=ontem),
            "horário fora da faixa": self.dados(hora_inicio="23:00"),
            "horas extras booleanas": self.dados(horas_extras=True),
            "horas extras em texto": self.dados(horas_extras="muitas"),
            "horas extras demais": self.dados(horas_extras=9),
            "sem convidados": self.dados(convidados=0),
            "adicionais não é lista": self.dados(adicionais="som"),
            "adicional em texto": self.dados(adicionais=["som"]),
            "adicional inexistente": self.dados(adicionais=[99999]),
            "desconto em texto": self.dados(desconto="abc"),
            "desconto negativo": self.dados(desconto="-5"),
            "cobrança desconhecida": self.dados(cobranca="FIADO"),
            "pago por fora sem forma": self.dados(cobranca="PAGO_POR_FORA"),
        }

        for nome, dados in casos.items():
            with self.subTest(caso=nome):
                resposta = self.criar(dados)
                self.assertEqual(resposta.status_code, 400, resposta.content)
                self.assertIn("erro", resposta.json())

        self.assertFalse(Reserva.objects.exists())
        self.assertFalse(Cliente.objects.exists())

    def test_adicional_inativo_e_recusado(self):
        self.som.ativo = False
        self.som.save()

        resposta = self.criar(self.dados())

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("inativos", resposta.json()["erro"])
