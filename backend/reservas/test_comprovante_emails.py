"""
Comprovante em PDF no e-mail de confirmação e e-mail de cancelamento
feito pelo cliente, sem envios duplicados.
"""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from adicionais.models import Adicional
from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from cupons.models import Cupom
from pagamentos.models import Pagamento
from reservas import comprovante, emails
from reservas.apoio_testes import contratada_ha, criar_login_do_cliente
from reservas.models import Reserva, ReservaAdicional, StatusReserva


class Base(TestCase):
    def setUp(self):
        self.confirmada = StatusReserva.objects.get_or_create(nome="CONFIRMADA")[0]
        self.solicitado = StatusReserva.objects.get_or_create(nome="CANCELAMENTO_SOLICITADO")[0]
        StatusReserva.objects.get_or_create(nome="CANCELADA")
        ConfiguracaoReserva.objects.update_or_create(pk=1, defaults={
            "nome_laje": "Laje do Modesto",
            "telefone": "(21) 99999-0000",
            "email_contato": "contato@exemplo.com",
            "endereco": "Rua de Exemplo, 10",
        })
        self.cliente = Cliente.objects.create(
            nome="Maria Teste", cpf="123.456.789-00",
            telefone="21999999999", email="maria@exemplo.com",
        )

    def reserva(self, dias=20, **extra):
        valores = {
            "cliente": self.cliente,
            "status": self.confirmada,
            "data_reserva": date.today() + timedelta(days=dias),
            "hora_inicio": "18:00",
            "hora_fim": "04:00",
            "valor_base": Decimal("700.00"),
            "valor_total": Decimal("700.00"),
        }
        valores.update(extra)
        reserva = Reserva.objects.create(**valores)
        reserva.refresh_from_db()  # horários e datas como objetos, como no sistema
        return reserva

    def pagar(self, reserva, valor, status="APROVADO", forma="PIX"):
        return Pagamento.objects.create(
            reserva=reserva, forma_pagamento=forma, status_pagamento=status,
            valor_pago=valor, data_pagamento=timezone.now(),
        )


class TesteDadosDoComprovante(Base):
    def test_discrimina_locacao_horas_extras_adicionais_cupom_e_taxa(self):
        som = Adicional.objects.create(nome="Som Ambiente", valor=Decimal("200.00"))
        hoje = date.today()
        cupom = Cupom.objects.create(
            codigo="FESTA10", tipo_desconto="fixo", valor=Decimal("50.00"),
            uso_maximo=5, uso_atual=0, data_inicio=hoje - timedelta(days=1),
            data_fim=hoje + timedelta(days=30), validade=hoje + timedelta(days=30), ativo=True,
        )
        # 700 + 2 horas extras (120) + som (200) - 50 + taxa 20 = 990
        r = self.reserva(
            horas_extras=2, valor_adicionais=Decimal("200.00"),
            valor_desconto=Decimal("50.00"), valor_taxa_servico=Decimal("20.00"),
            valor_total=Decimal("990.00"), cupom=cupom,
        )
        ReservaAdicional.objects.create(
            reserva=r, adicional=som, quantidade=1,
            valor_unitario_momento=Decimal("200.00"), valor_total=Decimal("200.00"),
        )

        dados = comprovante.dados_do_comprovante(r)
        itens = dict(dados["itens"])

        self.assertEqual(itens["Locação do espaço (8 horas)"], Decimal("700.00"))
        self.assertEqual(itens["2 horas extras"], Decimal("120.00"))
        self.assertEqual(itens["Som Ambiente"], Decimal("200.00"))
        self.assertEqual(itens["Taxa de serviço"], Decimal("20.00"))
        self.assertEqual(itens["Desconto do cupom (FESTA10)"], Decimal("-50.00"))
        self.assertEqual(sum(v for _, v in dados["itens"]), dados["total"])
        self.assertEqual(dados["cliente"], "Maria Teste")
        self.assertEqual(dados["contato"]["telefone"], "(21) 99999-0000")

    def test_situacao_do_pagamento(self):
        r = self.reserva()
        self.assertEqual(comprovante.situacao_do_pagamento(r),
                         "Pagamento a combinar com a Laje do Modesto")

        self.pagar(r, Decimal("300.00"))
        self.assertIn("Pago parcialmente", comprovante.situacao_do_pagamento(r))

        self.pagar(r, Decimal("400.00"), status="PAGO_POR_FORA", forma="Dinheiro")
        self.assertEqual(comprovante.situacao_do_pagamento(r), "Pago (Pix, Dinheiro)")

        gratis = self.reserva(dias=30, valor_base=Decimal("0"), valor_total=Decimal("0"))
        self.assertEqual(comprovante.situacao_do_pagamento(gratis), "Sem valor a pagar")

    def test_reembolsado_nao_conta_como_pago(self):
        r = self.reserva()
        self.pagar(r, Decimal("700.00"), status="REEMBOLSADO")
        self.assertEqual(comprovante.valor_recebido(r), Decimal("0"))

    def test_gera_um_pdf_valido(self):
        r = self.reserva()
        self.pagar(r, Decimal("700.00"))

        nome, pdf = comprovante.comprovante_da_reserva(r)

        self.assertEqual(nome, f"comprovante-{r.codigo_reserva}.pdf")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 1000)

    def test_o_arquivo_do_logotipo_existe(self):
        # Sem o arquivo, o PDF sai sem logotipo e sem erro: só o teste avisa.
        self.assertTrue(comprovante.LOGO.exists())
        self.assertIsNotNone(comprovante._logo(3.2))

    def test_pdf_sem_dados_de_contato_e_sem_logotipo(self):
        ConfiguracaoReserva.objects.filter(pk=1).update(
            telefone="", email_contato="", endereco="")
        r = self.reserva()
        with mock.patch.object(comprovante, "LOGO", comprovante.LOGO.with_name("nao-existe.png")):
            _, pdf = comprovante.comprovante_da_reserva(r)
        self.assertTrue(pdf.startswith(b"%PDF"))


class TesteEmailDeConfirmacao(Base):
    def test_anexa_o_comprovante_e_marca_o_envio(self):
        r = self.reserva()
        self.pagar(r, Decimal("700.00"))

        emails.enviar_reserva_confirmada(r)

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["maria@exemplo.com"])
        self.assertIn("comprovante da reserva está anexado", email.body)
        nome, conteudo, tipo = email.attachments[0]
        self.assertEqual(nome, f"comprovante-{r.codigo_reserva}.pdf")
        self.assertEqual(tipo, "application/pdf")
        self.assertTrue(conteudo.startswith(b"%PDF"))
        r.refresh_from_db()
        self.assertIsNotNone(r.comprovante_enviado_em)

    def test_nao_envia_duas_vezes(self):
        r = self.reserva()

        emails.enviar_reserva_confirmada(r)
        emails.enviar_reserva_confirmada(r)
        emails.enviar_reserva_confirmada(Reserva.objects.get(pk=r.pk))

        self.assertEqual(len(mail.outbox), 1)

    def test_falha_no_envio_libera_um_novo_envio(self):
        r = self.reserva()

        with mock.patch("reservas.emails.EmailMessage.send", side_effect=OSError("smtp")), \
                self.assertLogs("reservas.emails", level="ERROR"):
            emails.enviar_reserva_confirmada(r)

        r.refresh_from_db()
        self.assertIsNone(r.comprovante_enviado_em)
        emails.enviar_reserva_confirmada(r)
        self.assertEqual(len(mail.outbox), 1)

    def test_falha_no_pdf_ainda_envia_o_email(self):
        r = self.reserva()

        with mock.patch("reservas.comprovante.gerar_pdf", side_effect=ValueError("pdf")), \
                self.assertLogs("reservas.emails", level="ERROR"):
            emails.enviar_reserva_confirmada(r)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].attachments, [])
        self.assertNotIn("anexado", mail.outbox[0].body)

    def test_reserva_pelo_painel_envia_o_comprovante(self):
        admin = get_user_model().objects.create_user(
            username="admin_teste", password="senha-de-teste-123",
            is_staff=True, email="admin@exemplo.com",
        )
        token = Token.objects.create(user=admin)
        ConfiguracaoReserva.objects.filter(pk=1).update(
            valor_base=Decimal("700.00"), valor_hora_extra=Decimal("60.00"),
            taxa_servico=Decimal("0"),
        )

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(
                "/api/painel/nova-reserva/",
                {
                    "cliente": {
                        "nome": "João Balcão", "cpf": "111.444.777-35",
                        "telefone": "21988887777", "email": "joao@exemplo.com",
                    },
                    "data": (date.today() + timedelta(days=40)).isoformat(),
                    "hora_inicio": "14:00",
                    "horas_extras": 0,
                    "convidados": 40,
                    "cobranca": "PAGO_POR_FORA",
                    "forma_pagamento": "PIX",
                },
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Token {token.key}",
            )

        self.assertEqual(resposta.status_code, 201, resposta.content)
        para_o_cliente = [m for m in mail.outbox if m.to == ["joao@exemplo.com"]]
        self.assertEqual(len(para_o_cliente), 1)
        self.assertEqual(len(para_o_cliente[0].attachments), 1)


class TesteEmailDeCancelamento(Base):
    def cancelar(self, reserva):
        return self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            **criar_login_do_cliente(self.cliente),
        )

    def emails_de_cancelamento(self):
        return [m for m in mail.outbox if m.subject.startswith("Cancelamento confirmado")]

    def test_cancelamento_no_prazo_envia_a_confirmacao(self):
        r = contratada_ha(self.reserva(dias=20))
        self.pagar(r, Decimal("700.00"), status="PAGO_POR_FORA", forma="Dinheiro")

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.cancelar(r)

        self.assertEqual(resposta.status_code, 200)
        enviados = self.emails_de_cancelamento()
        self.assertEqual(len(enviados), 1)
        corpo = enviados[0].body
        self.assertIn(r.codigo_reserva, corpo)
        self.assertIn(r.data_reserva.strftime("%d/%m/%Y"), corpo)
        self.assertIn("mais de 7 dias de antecedência", corpo)
        self.assertIn("Valor pago: R$ 700,00", corpo)
        self.assertIn("Devolução de R$ 700,00 feita diretamente", corpo)
        r.refresh_from_db()
        self.assertIsNotNone(r.email_cancelamento_enviado_em)

    def test_arrependimento_diz_o_motivo(self):
        r = self.reserva(dias=3)  # contratada agora: prazo de arrependimento

        with self.captureOnCommitCallbacks(execute=True):
            self.cancelar(r)

        self.assertIn("prazo de arrependimento", self.emails_de_cancelamento()[0].body)

    def test_pedido_com_taxa_nao_envia_antes_da_aprovacao(self):
        r = contratada_ha(self.reserva(dias=3))

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.cancelar(r)

        self.assertEqual(resposta.json()["status"], "CANCELAMENTO_SOLICITADO")
        self.assertEqual(self.emails_de_cancelamento(), [])
        r.refresh_from_db()
        self.assertIsNone(r.email_cancelamento_enviado_em)

    def test_aprovacao_do_pedido_envia_com_a_taxa_retida(self):
        r = self.reserva(
            dias=3, status=self.solicitado,
            taxa_cancelamento=Decimal("140.00"), valor_reembolso=Decimal("560.00"),
        )
        admin = get_user_model().objects.create_user(
            username="admin_teste", password="senha-de-teste-123", is_staff=True,
        )
        token = Token.objects.create(user=admin)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(
                "/api/aprovar-cancelamento/",
                {"codigo_reserva": r.codigo_reserva},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Token {token.key}",
            )

        self.assertEqual(resposta.status_code, 200)
        enviados = self.emails_de_cancelamento()
        self.assertEqual(len(enviados), 1)
        self.assertIn("pedido de cancelamento foi aprovado", enviados[0].body)
        self.assertIn("Valor retido (taxa de serviço e multa): R$ 140,00", enviados[0].body)
        self.assertIn("R$ 560,00", enviados[0].body)

    def test_nao_envia_duas_vezes(self):
        r = self.reserva()
        devolucao = {"automatico": Decimal("700.00"), "manual": Decimal("0")}

        emails.enviar_reserva_cancelada_pelo_cliente(r, devolucao, "prazo")
        emails.enviar_reserva_cancelada_pelo_cliente(r, devolucao, "prazo")

        self.assertEqual(len(self.emails_de_cancelamento()), 1)

    def test_admin_e_cliente_nao_duplicam_o_aviso(self):
        r = self.reserva()

        emails.enviar_reserva_cancelada_pelo_admin(r, Decimal("700.00"), Decimal("0"))
        emails.enviar_reserva_cancelada_pelo_cliente(
            r, {"automatico": Decimal("700.00"), "manual": Decimal("0")}, "prazo")

        self.assertEqual(len(mail.outbox), 1)
