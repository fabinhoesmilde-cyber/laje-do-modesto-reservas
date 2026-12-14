"""
Central de notificações do painel e notificações no aparelho (Web Push).
"""
import json
import tempfile
from datetime import date, time, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from pywebpush import WebPushException
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from historico.models import Registro
from historico.registro import registrar
from reservas.apoio_testes import criar_login_do_cliente
from reservas.emails import agendar_aviso_admins_nova_reserva
from reservas.models import Reserva, StatusReserva

from .gerar import apagar_lidas_antigas
from .models import InscricaoPush, Notificacao
from .push import MAX_FALHAS

SENHA = "Senha-De-Teste-2026!"
CHAVES = dict(
    VAPID_PUBLIC_KEY="BPublicaDeTeste",
    VAPID_PRIVATE_KEY="privada-de-teste",
    VAPID_CONTATO="mailto:laje@example.com",
    PUSH_EM_SEGUNDO_PLANO=False,
)


class Base(TestCase):
    def setUp(self):
        Usuario = get_user_model()
        self.ana = Usuario.objects.create_user(username="ana", password=SENHA, is_staff=True)
        self.bia = Usuario.objects.create_user(username="bia", password=SENHA, is_staff=True)
        self.cliente_user = Usuario.objects.create_user(username="cliente", password=SENHA)
        self.inativo = Usuario.objects.create_user(
            username="velho", password=SENHA, is_staff=True, is_active=False
        )

        for nome in ("CONFIRMADA", "CANCELADA", "CANCELAMENTO_SOLICITADO", "AGUARDANDO_PAGAMENTO"):
            StatusReserva.objects.get_or_create(nome=nome)
        self.cliente = Cliente.objects.create(
            nome="Maria Sigilo", cpf="123.456.789-00", telefone="21999999999",
            email="maria@example.com",
        )
        self.reserva = Reserva.objects.create(
            cliente=self.cliente,
            status=StatusReserva.objects.get(nome="CONFIRMADA"),
            data_reserva=date.today() + timedelta(days=20),
            hora_inicio=time(18, 0),
            hora_fim=time(2, 0),
            valor_base=Decimal("700.00"),
            valor_total=Decimal("700.00"),
        )

    def token(self, usuario):
        return {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=usuario).key}"}

    def de(self, usuario):
        return Notificacao.objects.filter(usuario=usuario)


class TesteGeracao(Base):
    def test_acao_do_cliente_avisa_todos_os_administradores_ativos(self):
        registrar(
            Registro.CANCELAMENTO_PEDIDO, "Cliente pediu o cancelamento.",
            reserva=self.reserva, usuario=self.cliente_user,
        )

        for admin in (self.ana, self.bia):
            notificacao = self.de(admin).get()
            self.assertEqual(notificacao.tipo, Notificacao.CANCELAMENTO)
            self.assertEqual(notificacao.titulo, "Pedido de cancelamento")
            self.assertEqual(notificacao.codigo_reserva, self.reserva.codigo_reserva)
            self.assertIsNone(notificacao.lida_em)
        self.assertFalse(self.de(self.inativo).exists())
        self.assertFalse(self.de(self.cliente_user).exists())

    def test_quem_fez_a_acao_nao_e_avisado(self):
        registrar(
            Registro.RESERVA_EDITADA, "Reserva editada.",
            reserva=self.reserva, usuario=self.ana,
        )

        self.assertFalse(self.de(self.ana).exists())
        self.assertEqual(self.de(self.bia).get().tipo, Notificacao.RESERVA_ALTERADA)

    def test_tipos_por_acao(self):
        casos = {
            Registro.RESERVA_CANCELADA: Notificacao.CANCELAMENTO,
            Registro.ALTERACAO_PEDIDA: Notificacao.ALTERACAO_PEDIDA,
            Registro.ALTERACAO_PAGA: Notificacao.ALTERACAO_PEDIDA,
            Registro.ALTERACAO_APROVADA: Notificacao.RESERVA_ALTERADA,
            Registro.PAGAMENTO_DEVOLVIDO: Notificacao.PAGAMENTO,
            Registro.ALTERACAO_DEVOLVIDA: Notificacao.PAGAMENTO,
            Registro.RESERVA_EXPIRADA: Notificacao.PAGAMENTO,
        }
        for acao, tipo in casos.items():
            Notificacao.objects.all().delete()
            registrar(acao, "texto", reserva=self.reserva, origem=Registro.SISTEMA)
            self.assertEqual(self.de(self.ana).get().tipo, tipo, acao)

    def test_acoes_sem_interesse_nao_geram_notificacao(self):
        registrar(Registro.LOGIN_ADMIN, "Entrou.", usuario=self.ana)
        registrar(Registro.RESERVA_CRIADA, "Aguardando pagamento.", reserva=self.reserva)
        registrar(Registro.CRIADO, "Cupom criado.", usuario=self.ana)

        self.assertFalse(Notificacao.objects.exists())

    def test_acao_desfeita_nao_deixa_notificacao(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                registrar(Registro.RESERVA_CANCELADA, "x", reserva=self.reserva,
                          origem=Registro.SISTEMA)
                raise RuntimeError("falhou")

        self.assertFalse(Notificacao.objects.exists())

    def test_nova_reserva_no_mesmo_momento_do_email_da_equipe(self):
        agendar_aviso_admins_nova_reserva(self.reserva)

        notificacao = self.de(self.ana).get()
        self.assertEqual(notificacao.tipo, Notificacao.NOVA_RESERVA)
        self.assertIn("Maria Sigilo", notificacao.texto)
        self.assertIn(self.reserva.data_reserva.strftime("%d/%m/%Y"), notificacao.texto)
        self.assertTrue(self.de(self.bia).exists())

    def test_nova_reserva_feita_no_painel_nao_avisa_quem_criou(self):
        agendar_aviso_admins_nova_reserva(self.reserva, exceto=self.ana)

        self.assertFalse(self.de(self.ana).exists())
        self.assertTrue(self.de(self.bia).exists())

    def test_cancelamento_pelo_cliente_no_site(self):
        login = criar_login_do_cliente(self.cliente)

        resposta = self.client.post(
            f"/api/cliente/minhas-reservas/{self.reserva.codigo_reserva}/cancelar/", **login
        )

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(self.de(self.ana).get().titulo, "Reserva cancelada")

    def test_apaga_so_as_lidas_ha_mais_de_12_meses(self):
        agora = timezone.now()
        velha_lida = Notificacao.objects.create(
            usuario=self.ana, tipo=Notificacao.PAGAMENTO, titulo="a",
            criada_em=agora - timedelta(days=400), lida_em=agora - timedelta(days=366),
        )
        velha_nao_lida = Notificacao.objects.create(
            usuario=self.ana, tipo=Notificacao.PAGAMENTO, titulo="b",
            criada_em=agora - timedelta(days=400),
        )
        recente_lida = Notificacao.objects.create(
            usuario=self.ana, tipo=Notificacao.PAGAMENTO, titulo="c",
            lida_em=agora - timedelta(days=10),
        )

        self.assertEqual(apagar_lidas_antigas(), 1)
        restantes = set(Notificacao.objects.values_list("pk", flat=True))
        self.assertEqual(restantes, {velha_nao_lida.pk, recente_lida.pk})
        self.assertNotIn(velha_lida.pk, restantes)


class TesteCentral(Base):
    def setUp(self):
        super().setUp()
        registrar(Registro.RESERVA_CANCELADA, "Cancelada.", reserva=self.reserva,
                  origem=Registro.SISTEMA)
        registrar(Registro.ALTERACAO_PEDIDA, "Pediu.", reserva=self.reserva,
                  origem=Registro.SISTEMA)
        self.h_ana = self.token(self.ana)

    def test_lista_so_as_minhas_e_conta_nao_lidas(self):
        resposta = self.client.get("/api/painel/notificacoes/", **self.h_ana)

        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertEqual(dados["nao_lidas"], 2)
        self.assertEqual(len(dados["itens"]), 2)
        self.assertFalse(dados["mais"])
        self.assertEqual(dados["itens"][0]["tipo"], Notificacao.ALTERACAO_PEDIDA)
        self.assertEqual(dados["itens"][0]["tipo_nome"], "Pedido de alteração")
        self.assertEqual(dados["itens"][0]["codigo_reserva"], self.reserva.codigo_reserva)
        ids_da_ana = set(self.de(self.ana).values_list("id", flat=True))
        self.assertEqual({i["id"] for i in dados["itens"]}, ids_da_ana)

    def test_paginas_de_20(self):
        for _ in range(25):
            registrar(Registro.RESERVA_EXPIRADA, "Venceu.", reserva=self.reserva,
                      origem=Registro.SISTEMA)

        primeira = self.client.get("/api/painel/notificacoes/", **self.h_ana).json()
        self.assertEqual(len(primeira["itens"]), 20)
        self.assertTrue(primeira["mais"])

        ultima = primeira["itens"][-1]["id"]
        segunda = self.client.get(f"/api/painel/notificacoes/?antes={ultima}", **self.h_ana).json()
        self.assertEqual(len(segunda["itens"]), 7)
        self.assertFalse(segunda["mais"])
        self.assertEqual(
            self.client.get("/api/painel/notificacoes/?antes=x", **self.h_ana).status_code, 400
        )

    def test_marcar_uma_e_todas_como_lidas(self):
        uma = self.de(self.ana).first()

        resposta = self.client.post(f"/api/painel/notificacoes/{uma.id}/lida/", **self.h_ana)
        self.assertEqual(resposta.json()["nao_lidas"], 1)
        uma.refresh_from_db()
        self.assertIsNotNone(uma.lida_em)

        resposta = self.client.post("/api/painel/notificacoes/todas-lidas/", **self.h_ana)
        self.assertEqual(resposta.json()["nao_lidas"], 0)
        self.assertFalse(self.de(self.ana).filter(lida_em__isnull=True).exists())
        # As da outra administradora continuam não lidas.
        self.assertEqual(self.de(self.bia).filter(lida_em__isnull=True).count(), 2)
        contagem = self.client.get("/api/painel/notificacoes/contagem/", **self.h_ana)
        self.assertEqual(contagem.json(), {"nao_lidas": 0})

    def test_nao_mexe_na_notificacao_de_outro_administrador(self):
        da_bia = self.de(self.bia).first()

        resposta = self.client.post(f"/api/painel/notificacoes/{da_bia.id}/lida/", **self.h_ana)

        self.assertEqual(resposta.status_code, 404)
        da_bia.refresh_from_db()
        self.assertIsNone(da_bia.lida_em)

    def test_somente_administrador(self):
        cliente = self.token(self.cliente_user)
        self.assertEqual(self.client.get("/api/painel/notificacoes/", **cliente).status_code, 403)
        self.assertEqual(self.client.get("/api/painel/notificacoes/").status_code, 401)
        self.assertEqual(self.client.get("/api/painel/push/", **cliente).status_code, 403)


ENDPOINT = "https://push.example.com/aparelho-1"
INSCRICAO = {"endpoint": ENDPOINT, "keys": {"p256dh": "chave-publica-do-aparelho", "auth": "segredo"}}


@override_settings(**CHAVES)
class TestePush(Base):
    def setUp(self):
        super().setUp()
        self.h_ana = self.token(self.ana)
        self.h_bia = self.token(self.bia)

    def inscrever(self, cabecalho, dados=None):
        return self.client.post(
            "/api/painel/push/inscrever/", dados or INSCRICAO,
            content_type="application/json", **cabecalho,
        )

    def test_chave_publica_e_meus_aparelhos(self):
        self.inscrever(self.h_ana, {**INSCRICAO, "endpoint": "https://push.example.com/ana"})
        self.inscrever(self.h_bia, {**INSCRICAO, "endpoint": "https://push.example.com/bia"})

        dados = self.client.get("/api/painel/push/", **self.h_ana).json()

        self.assertTrue(dados["ativo"])
        self.assertEqual(dados["chave_publica"], "BPublicaDeTeste")
        self.assertEqual(len(dados["aparelhos"]), 1)
        self.assertNotIn("p256dh", dados["aparelhos"][0])
        self.assertNotIn("endpoint", dados["aparelhos"][0])

    def test_inscricao_invalida(self):
        for ruim in (
            {**INSCRICAO, "endpoint": "http://push.example.com/x"},
            {**INSCRICAO, "endpoint": "nao-e-endereco"},
            {**INSCRICAO, "keys": {}},
            {"endpoint": ENDPOINT, "keys": "x"},
        ):
            self.assertEqual(self.inscrever(self.h_ana, ruim).status_code, 400, ruim)
        self.assertFalse(InscricaoPush.objects.exists())

    def test_mesmo_navegador_passa_para_quem_entrou(self):
        self.inscrever(self.h_ana)
        self.inscrever(self.h_bia)

        inscricao = InscricaoPush.objects.get()
        self.assertEqual(inscricao.usuario, self.bia)

    def test_cancelar_e_remover_so_os_meus(self):
        self.inscrever(self.h_ana)
        inscricao = InscricaoPush.objects.get()

        self.client.post("/api/painel/push/cancelar/", {"endpoint": ENDPOINT},
                         content_type="application/json", **self.h_bia)
        self.assertTrue(InscricaoPush.objects.exists())
        self.assertEqual(
            self.client.post(f"/api/painel/push/{inscricao.id}/remover/", **self.h_bia).status_code, 404
        )

        self.client.post("/api/painel/push/cancelar/", {"endpoint": ENDPOINT},
                         content_type="application/json", **self.h_ana)
        self.assertFalse(InscricaoPush.objects.exists())

    def test_remover_aparelho_da_lista(self):
        self.inscrever(self.h_ana)
        inscricao = InscricaoPush.objects.get()

        resposta = self.client.post(f"/api/painel/push/{inscricao.id}/remover/", **self.h_ana)

        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(InscricaoPush.objects.exists())

    @mock.patch("pywebpush.webpush")
    def test_evento_envia_texto_generico_depois_da_transacao(self, webpush):
        self.inscrever(self.h_ana)
        self.inscrever(self.h_bia, {**INSCRICAO, "endpoint": "https://push.example.com/bia"})

        with self.captureOnCommitCallbacks(execute=False) as depois:
            agendar_aviso_admins_nova_reserva(self.reserva, exceto=self.bia)
        webpush.assert_not_called()  # só depois da transação
        for funcao in depois:
            funcao()

        self.assertEqual(webpush.call_count, 1)
        argumentos = webpush.call_args.kwargs
        self.assertEqual(argumentos["subscription_info"]["endpoint"], ENDPOINT)
        self.assertEqual(argumentos["vapid_private_key"], "privada-de-teste")
        self.assertEqual(argumentos["vapid_claims"], {"sub": "mailto:laje@example.com"})
        dados = json.loads(argumentos["data"])
        self.assertEqual(dados["titulo"], "LAJE DO MODESTO")
        self.assertTrue(dados["texto"].startswith("Nova reserva recebida!"))
        self.assertEqual(dados["url"], f"admin.html?reserva={self.reserva.codigo_reserva}")
        # Nada pessoal na tela bloqueada.
        self.assertNotIn("Maria", argumentos["data"])
        self.assertNotIn("700", argumentos["data"])
        self.assertIsNotNone(InscricaoPush.objects.get(endpoint=ENDPOINT).ultimo_envio_em)

    @mock.patch("pywebpush.webpush")
    def test_aparelho_que_saiu_e_removido(self, webpush):
        self.inscrever(self.h_ana)
        webpush.side_effect = WebPushException("Gone", response=mock.Mock(status_code=410))

        with self.captureOnCommitCallbacks(execute=True):
            registrar(Registro.RESERVA_CANCELADA, "x", reserva=self.reserva,
                      origem=Registro.SISTEMA)

        self.assertFalse(InscricaoPush.objects.exists())
        # A central continua com a notificação.
        self.assertTrue(self.de(self.ana).exists())

    @mock.patch("pywebpush.webpush")
    def test_falhas_seguidas_removem_a_inscricao(self, webpush):
        self.inscrever(self.h_ana)
        webpush.side_effect = WebPushException("Erro", response=mock.Mock(status_code=500))

        with self.captureOnCommitCallbacks(execute=True):
            registrar(Registro.RESERVA_CANCELADA, "x", reserva=self.reserva,
                      origem=Registro.SISTEMA)
        self.assertEqual(InscricaoPush.objects.get().falhas_seguidas, 1)

        InscricaoPush.objects.update(falhas_seguidas=MAX_FALHAS - 1)
        with self.captureOnCommitCallbacks(execute=True):
            registrar(Registro.RESERVA_CANCELADA, "x", reserva=self.reserva,
                      origem=Registro.SISTEMA)
        self.assertFalse(InscricaoPush.objects.exists())

    @mock.patch("pywebpush.webpush")
    def test_erro_inesperado_nao_derruba_a_acao(self, webpush):
        self.inscrever(self.h_ana)
        webpush.side_effect = ConnectionError("sem rede")
        login = criar_login_do_cliente(self.cliente)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(
                f"/api/cliente/minhas-reservas/{self.reserva.codigo_reserva}/cancelar/", **login
            )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(InscricaoPush.objects.get().falhas_seguidas, 1)

    @mock.patch("pywebpush.webpush")
    def test_administrador_desativado_nao_recebe(self, webpush):
        self.inscrever(self.h_ana)
        get_user_model().objects.filter(pk=self.ana.pk).update(is_active=False)

        with self.captureOnCommitCallbacks(execute=True):
            registrar(Registro.RESERVA_CANCELADA, "x", reserva=self.reserva,
                      origem=Registro.SISTEMA)

        webpush.assert_not_called()

    @mock.patch("pywebpush.webpush")
    def test_notificacao_de_teste(self, webpush):
        sem = self.client.post("/api/painel/push/teste/", **self.h_ana)
        self.assertEqual(sem.status_code, 400)

        self.inscrever(self.h_ana)
        resposta = self.client.post("/api/painel/push/teste/", **self.h_ana)

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(webpush.call_count, 1)
        self.assertIn("ligadas neste aparelho", json.loads(webpush.call_args.kwargs["data"])["texto"])

    @mock.patch("pywebpush.webpush")
    def test_teste_que_falha_avisa(self, webpush):
        self.inscrever(self.h_ana)
        webpush.side_effect = WebPushException("Erro", response=mock.Mock(status_code=500))

        resposta = self.client.post("/api/painel/push/teste/", **self.h_ana)

        self.assertEqual(resposta.status_code, 502)


@override_settings(VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="", PUSH_EM_SEGUNDO_PLANO=False)
class TesteSemChaves(Base):
    @mock.patch("pywebpush.webpush")
    def test_sem_chaves_a_central_funciona_e_nada_vai_para_aparelhos(self, webpush):
        InscricaoPush.objects.create(usuario=self.ana, endpoint=ENDPOINT, p256dh="a", auth="b")

        with self.captureOnCommitCallbacks(execute=True):
            registrar(Registro.RESERVA_CANCELADA, "x", reserva=self.reserva,
                      origem=Registro.SISTEMA)

        webpush.assert_not_called()
        self.assertTrue(self.de(self.ana).exists())
        h = self.token(self.ana)
        self.assertEqual(self.client.get("/api/painel/push/", **h).json()["ativo"], False)
        resposta = self.client.post(
            "/api/painel/push/inscrever/", INSCRICAO, content_type="application/json", **h
        )
        self.assertEqual(resposta.status_code, 400)


class TesteDesativarAdministrador(Base):
    def test_desativar_remove_os_aparelhos_dele(self):
        dono = get_user_model().objects.create_user(
            username="dono", password=SENHA, is_staff=True, is_superuser=True
        )
        InscricaoPush.objects.create(usuario=self.ana, endpoint=ENDPOINT, p256dh="a", auth="b")

        resposta = self.client.post(
            f"/api/painel/administradores/{self.ana.id}/desativar/", **self.token(dono)
        )

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertFalse(InscricaoPush.objects.exists())


class TesteComandoDeChaves(TestCase):
    def test_grava_no_env_sem_mostrar_a_privada_e_nao_troca_depois(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / ".env"
            arquivo.write_text("DEBUG=False", encoding="utf-8")
            saida = StringIO()

            call_command("gerar_chaves_push", arquivo=str(arquivo), stdout=saida)

            texto = arquivo.read_text(encoding="utf-8")
            self.assertTrue(texto.startswith("DEBUG=False\n"))
            linhas = dict(
                l.split("=", 1) for l in texto.splitlines() if l.startswith("VAPID_")
            )
            self.assertEqual(len(linhas["VAPID_PUBLIC_KEY"]), 87)   # 65 bytes
            self.assertEqual(len(linhas["VAPID_PRIVATE_KEY"]), 43)  # 32 bytes
            self.assertNotIn(linhas["VAPID_PRIVATE_KEY"], saida.getvalue())

            segunda = StringIO()
            call_command("gerar_chaves_push", arquivo=str(arquivo), stdout=segunda)
            self.assertEqual(arquivo.read_text(encoding="utf-8"), texto)
            self.assertIn("já existem", segunda.getvalue())
