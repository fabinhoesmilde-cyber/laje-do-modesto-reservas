import re
from datetime import datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from reservas.emails import (
    agendar_aviso_admins_nova_reserva,
    enviar_aviso_admins_nova_reserva,
)
from reservas.models import Reserva, StatusReserva

from .envio import enviar_convites_pendentes, fim_da_festa, momento_do_envio
from .models import Avaliacao


def as_horas(dia, hora, minuto=0):
    return timezone.make_aware(
        datetime.combine(dia, time(hora, minuto)), timezone.get_current_timezone()
    )


class Base(TestCase):
    def setUp(self):
        cache.clear()
        for nome in ("CONFIRMADA", "CANCELADA"):
            StatusReserva.objects.get_or_create(nome=nome)
        self.cliente = Cliente.objects.create(
            nome="Maria Souza", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com",
        )
        self.dia = timezone.localdate() - timedelta(days=1)

    def reserva(self, dia=None, inicio=time(18, 0), fim=time(23, 0), status="CONFIRMADA"):
        return Reserva.objects.create(
            cliente=self.cliente,
            status=StatusReserva.objects.get(nome=status),
            data_reserva=dia or self.dia,
            hora_inicio=inicio,
            hora_fim=fim,
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
            quantidade_convidados=40,
        )


class TesteMomentoDoEnvio(Base):
    def test_festa_no_mesmo_dia_envia_no_dia_seguinte_as_10h(self):
        r = self.reserva(dia=self.dia, fim=time(23, 0))
        self.assertEqual(momento_do_envio(r), as_horas(self.dia + timedelta(days=1), 10))

    def test_festa_que_passa_da_meia_noite(self):
        r = self.reserva(dia=self.dia, inicio=time(20, 0), fim=time(2, 0))
        self.assertEqual(fim_da_festa(r), as_horas(self.dia + timedelta(days=1), 2))
        self.assertEqual(momento_do_envio(r), as_horas(self.dia + timedelta(days=2), 10))


class TesteEnvioDosConvites(Base):
    def test_envia_uma_vez_no_horario_certo(self):
        r = self.reserva()
        envio = momento_do_envio(r)

        self.assertEqual(enviar_convites_pendentes(envio - timedelta(minutes=1)), 0)
        self.assertEqual(len(mail.outbox), 0)

        self.assertEqual(enviar_convites_pendentes(envio), 1)
        self.assertEqual(enviar_convites_pendentes(envio + timedelta(hours=1)), 0)

        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["maria@teste.com"])
        self.assertIn("Obrigado por escolher a Laje do Modesto", email.body)
        self.assertIn("avaliar.html?token=", email.body)
        self.assertTrue(Avaliacao.objects.filter(reserva=r).exists())

    def test_reserva_cancelada_nao_recebe(self):
        r = self.reserva(status="CANCELADA")
        self.assertEqual(enviar_convites_pendentes(momento_do_envio(r)), 0)

    def test_festa_antiga_fora_da_janela_nao_recebe(self):
        # Ao publicar o sistema, festas antigas não disparam e-mails
        r = self.reserva(dia=self.dia - timedelta(days=10))
        agora = momento_do_envio(r) + timedelta(days=5)
        self.assertEqual(enviar_convites_pendentes(agora), 0)

    def test_falha_no_email_nao_grava_e_tenta_de_novo(self):
        r = self.reserva()
        envio = momento_do_envio(r)

        with mock.patch("avaliacoes.envio.send_mail", side_effect=OSError("smtp")), \
                self.assertLogs("avaliacoes.envio", level="ERROR"):
            self.assertEqual(enviar_convites_pendentes(envio), 0)
        self.assertFalse(Avaliacao.objects.exists())

        self.assertEqual(enviar_convites_pendentes(envio + timedelta(minutes=5)), 1)

    def test_tarefas_periodicas_envia_os_convites(self):
        self.reserva(dia=timezone.localdate() - timedelta(days=2))
        saida = StringIO()

        with mock.patch("reservas.management.commands.tarefas_periodicas.conferir_pendentes", return_value={}):
            call_command("tarefas_periodicas", stdout=saida)

        self.assertIn("Convites de avaliação enviados: 1", saida.getvalue())


class TesteResponder(Base):
    def setUp(self):
        super().setUp()
        r = self.reserva()
        enviar_convites_pendentes(momento_do_envio(r))
        self.token = re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)

    def consultar(self, token=None):
        return self.client.post(
            "/api/avaliacao/consultar/", {"token": token or self.token},
            content_type="application/json",
        )

    def responder(self, **dados):
        corpo = {"token": self.token, **dados}
        return self.client.post(
            "/api/avaliacao/responder/", corpo, content_type="application/json",
        )

    def test_consulta_mostra_so_o_primeiro_nome(self):
        dados = self.consultar().json()
        self.assertEqual(dados["nome"], "Maria")
        self.assertFalse(dados["respondida"])
        self.assertNotIn("cpf", dados)
        self.assertNotIn("email", dados)

    def test_link_invalido(self):
        self.assertEqual(self.consultar("token-que-nao-existe").status_code, 404)

    def test_resposta_boa_sem_comentario(self):
        resposta = self.responder(nota=5, sugestao="Mais tomadas perto da churrasqueira")

        self.assertEqual(resposta.status_code, 200)
        a = Avaliacao.objects.get()
        self.assertEqual(a.nota, 5)
        self.assertEqual(a.sugestao, "Mais tomadas perto da churrasqueira")
        self.assertIsNotNone(a.respondida_em)

    def test_nota_baixa_exige_o_motivo(self):
        resposta = self.responder(nota=2)
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("não foi bom", resposta.json()["erro"])

        resposta = self.responder(nota=2, o_que_nao_foi_bom="Banheiro sem papel")
        self.assertEqual(resposta.status_code, 200)

    def test_nota_invalida(self):
        for nota in (0, 6, "x", None):
            with self.subTest(nota=nota):
                self.assertEqual(self.responder(nota=nota).status_code, 400)

    def test_so_responde_uma_vez(self):
        self.responder(nota=5)
        resposta = self.responder(nota=1, o_que_nao_foi_bom="mudei de ideia")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Avaliacao.objects.get().nota, 5)
        self.assertTrue(self.consultar().json()["respondida"])

    def test_link_vencido(self):
        Avaliacao.objects.update(expira_em=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.responder(nota=5).status_code, 404)

    def test_texto_muito_longo(self):
        self.assertEqual(self.responder(nota=4, sugestao="x" * 2001).status_code, 400)


class TestePainelAvaliacoes(Base):
    def setUp(self):
        super().setUp()
        admin = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.cabecalho = {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=admin).key}"}

        agora = timezone.now()
        for nota, dias in ((5, 1), (2, 2), (4, 3)):
            r = self.reserva(dia=self.dia - timedelta(days=dias))
            Avaliacao.objects.create(
                reserva=r, token_hash=f"{nota}" * 64, expira_em=agora + timedelta(days=30),
                nota=nota, respondida_em=agora,
                o_que_nao_foi_bom="Som baixo" if nota == 2 else "",
            )
        Avaliacao.objects.create(
            reserva=self.reserva(), token_hash="0" * 64, expira_em=agora + timedelta(days=30)
        )

    def test_resumo_e_lista(self):
        dados = self.client.get("/api/painel/avaliacoes/", **self.cabecalho).json()

        self.assertEqual(dados["resumo"]["enviadas"], 4)
        self.assertEqual(dados["resumo"]["respondidas"], 3)
        self.assertEqual(dados["resumo"]["media"], 3.7)
        self.assertEqual(dados["resumo"]["distribuicao"]["2"], 1)
        self.assertEqual(len(dados["itens"]), 3)

    def test_filtro_notas_baixas(self):
        dados = self.client.get("/api/painel/avaliacoes/?nota_max=3", **self.cabecalho).json()

        self.assertEqual([i["nota"] for i in dados["itens"]], [2])
        self.assertEqual(dados["itens"][0]["o_que_nao_foi_bom"], "Som baixo")

    def test_so_administrador(self):
        self.assertIn(self.client.get("/api/painel/avaliacoes/").status_code, (401, 403))


class TesteAvisoDaEquipe(Base):
    def setUp(self):
        super().setUp()
        Usuario = get_user_model()
        self.pai = Usuario.objects.create_user(
            username="modesto", email="modesto@laje.com", password="Senha-De-Teste-2026!",
            is_staff=True,
        )
        self.dev = Usuario.objects.create_user(
            username="fabio", email="fabio@laje.com", password="Senha-De-Teste-2026!",
            is_staff=True, is_superuser=True,
        )
        convidado = Usuario(username="novo", email="novo@laje.com", is_staff=True)
        convidado.set_unusable_password()
        convidado.save()
        Usuario.objects.create_user(
            username="saiu", email="saiu@laje.com", password="x", is_staff=True, is_active=False,
        )
        self.r = self.reserva(dia=timezone.localdate() + timedelta(days=10))

    def test_avisa_admins_ativos_com_senha(self):
        enviar_aviso_admins_nova_reserva(self.r)

        destinos = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(destinos, ["fabio@laje.com", "modesto@laje.com"])
        corpo = mail.outbox[0].body
        self.assertIn(self.r.codigo_reserva, corpo)
        self.assertIn("Maria Souza", corpo)
        self.assertIn("Convidados: 40", corpo)
        self.assertIn("admin.html", corpo)

    def test_quem_criou_pelo_painel_nao_recebe(self):
        with self.captureOnCommitCallbacks(execute=True):
            agendar_aviso_admins_nova_reserva(self.r, exceto=self.dev)

        self.assertEqual([m.to[0] for m in mail.outbox], ["modesto@laje.com"])

    def test_falha_de_um_nao_impede_o_outro(self):
        enviados = []

        def enviar(*args, recipient_list, **kwargs):
            if recipient_list == ["fabio@laje.com"]:
                raise OSError("smtp")
            enviados.append(recipient_list[0])

        with mock.patch("reservas.emails.send_mail", side_effect=enviar), \
                self.assertLogs("reservas.emails", level="ERROR"):
            enviar_aviso_admins_nova_reserva(self.r)

        self.assertEqual(enviados, ["modesto@laje.com"])
