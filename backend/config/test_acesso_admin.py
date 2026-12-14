import re
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token

from historico.models import Registro
from users.models import ReinicioSenha

from .autenticacao import novo_token

SENHA = "Painel-Seguro-2026!"
SENHA_NOVA = "Outra-Senha-Painel-2026!"


@override_settings(LOGIN_ADMIN_COM_CODIGO=False)
class BaseAcesso(TestCase):
    def setUp(self):
        cache.clear()
        Usuario = get_user_model()
        self.dono = Usuario.objects.create_user(
            username="fabio", email="fabio@laje.com", password=SENHA,
            first_name="Fabio", is_staff=True, is_superuser=True,
        )
        self.comum = Usuario.objects.create_user(
            username="gerente", email="gerente@laje.com", password=SENHA,
            first_name="Gerente", is_staff=True,
        )
        self.token_dono = novo_token(self.dono).key
        self.token_comum = novo_token(self.comum).key

    def post(self, url, dados=None, token=None):
        return self.client.post(
            url, dados or {}, content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token or self.token_dono}",
        )

    def get(self, url, token=None):
        return self.client.get(url, HTTP_AUTHORIZATION=f"Token {token or self.token_dono}")


class TesteMinhaSenha(BaseAcesso):
    URL = "/api/painel/minha-senha/"

    def trocar(self, atual=SENHA, nova=SENHA_NOVA, token=None):
        return self.post(self.URL, {"senha_atual": atual, "nova_senha": nova}, token)

    def test_admin_comum_troca_a_propria_senha(self):
        resposta = self.trocar(token=self.token_comum)

        self.assertEqual(resposta.status_code, 200)
        self.comum.refresh_from_db()
        self.assertTrue(self.comum.check_password(SENHA_NOVA))

        novo = resposta.json()["token"]
        self.assertEqual(self.get("/api/painel/acesso/", novo).status_code, 200)
        self.assertEqual(self.get("/api/painel/acesso/", self.token_comum).status_code, 401)

    def test_registra_no_historico_e_avisa_por_email(self):
        self.trocar()

        registro = Registro.objects.get(acao=Registro.SENHA_ADMIN_TROCADA)
        self.assertEqual(registro.usuario, self.dono)
        self.assertNotIn(SENHA_NOVA, registro.descricao + str(registro.dados))

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["fabio@laje.com"])
        self.assertNotIn(SENHA_NOVA, mail.outbox[0].body)

    def test_senha_atual_errada_responde_400_e_nao_desloga(self):
        resposta = self.trocar(atual="Chute-Errado-123")

        self.assertEqual(resposta.status_code, 400)
        self.assertTrue(Token.objects.filter(key=self.token_dono).exists())
        self.assertFalse(Registro.objects.filter(acao=Registro.SENHA_ADMIN_TROCADA).exists())

    def test_senha_fraca_e_igual_a_atual_sao_recusadas(self):
        self.assertEqual(self.trocar(nova="123").status_code, 400)
        self.assertEqual(self.trocar(nova=SENHA).status_code, 400)
        self.dono.refresh_from_db()
        self.assertTrue(self.dono.check_password(SENHA))

    def test_aviso_sai_enquanto_o_token_antigo_ainda_vale(self):
        # O e-mail pode demorar: até o fim do envio este aparelho não cai
        def conferir(*args, **kwargs):
            self.assertTrue(Token.objects.filter(key=self.token_dono).exists())

        with mock.patch("config.acesso_admin.send_mail", side_effect=conferir) as envio:
            self.assertEqual(self.trocar().status_code, 200)

        envio.assert_called_once()

    def test_falha_no_aviso_nao_desfaz_a_troca(self):
        with mock.patch("config.acesso_admin.send_mail", side_effect=OSError("smtp")), \
                self.assertLogs("config.acesso_admin", level="ERROR"):
            resposta = self.trocar()

        self.assertEqual(resposta.status_code, 200)

    def test_limite_de_tentativas(self):
        for _ in range(10):
            self.trocar(atual="Chute-Errado-123")

        self.assertEqual(self.trocar(atual="Chute-Errado-123").status_code, 429)


class TesteListaDeAcesso(BaseAcesso):
    def test_dono_ve_a_lista(self):
        dados = self.get("/api/painel/acesso/").json()

        self.assertTrue(dados["eu"]["dono_tecnico"])
        nomes = [a["username"] for a in dados["administradores"]]
        self.assertEqual(set(nomes), {"fabio", "gerente"})
        self.assertNotIn("password", str(dados))

    def test_admin_comum_nao_ve_a_lista(self):
        dados = self.get("/api/painel/acesso/", self.token_comum).json()

        self.assertFalse(dados["eu"]["dono_tecnico"])
        self.assertIsNone(dados["administradores"])


class TesteAdicionarAdministrador(BaseAcesso):
    URL = "/api/painel/administradores/"
    PAI = {"nome": "Seu Modesto", "username": "modesto", "email": "Modesto@Laje.com"}

    def adicionar(self, dados=None, token=None):
        return self.post(self.URL, dados or self.PAI, token)

    def link_do_convite(self):
        return re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)

    def test_cria_admin_sem_senha_e_envia_convite(self):
        resposta = self.adicionar()

        self.assertEqual(resposta.status_code, 201)
        pai = get_user_model().objects.get(username="modesto")
        self.assertTrue(pai.is_staff)
        self.assertFalse(pai.is_superuser)
        self.assertEqual(pai.email, "modesto@laje.com")
        self.assertFalse(pai.has_usable_password())
        self.assertEqual(resposta.json()["administrador"]["situacao"], "convite_pendente")

        convite = mail.outbox[-1]
        self.assertEqual(convite.to, ["modesto@laje.com"])
        self.assertIn("admin-redefinir-senha.html?token=", convite.body)
        self.assertIn('"modesto"', convite.body)

        self.assertTrue(Registro.objects.filter(
            acao=Registro.ADMIN_CRIADO, usuario=self.dono, objeto="modesto"
        ).exists())

    def test_convite_vale_48_horas(self):
        self.adicionar()
        pedido = ReinicioSenha.objects.get(user__username="modesto")

        restante = pedido.expira_em - timezone.now()
        self.assertGreater(restante, timedelta(hours=47))
        self.assertLessEqual(restante, timedelta(hours=48))

    def test_convidado_cria_a_senha_e_entra(self):
        self.adicionar()
        token = self.link_do_convite()

        resposta = self.client.post(
            "/api/admin-redefinir-senha/",
            {"token": token, "senha": "Senha-Do-Pai-2026!"},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200)

        login = self.client.post(
            "/api/admin-login/",
            {"username": "modesto", "password": "Senha-Do-Pai-2026!"},
            content_type="application/json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn("laje_painel", login.cookies)

        dados = self.get("/api/painel/acesso/").json()
        pai = next(a for a in dados["administradores"] if a["username"] == "modesto")
        self.assertEqual(pai["situacao"], "ativo")

    def test_admin_comum_nao_adiciona(self):
        resposta = self.adicionar(token=self.token_comum)

        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(get_user_model().objects.filter(username="modesto").exists())

    def test_usuario_repetido_ignora_maiusculas(self):
        resposta = self.adicionar({**self.PAI, "username": "FABIO"})

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("usuário", resposta.json()["erro"])

    def test_email_de_outro_admin_e_recusado(self):
        resposta = self.adicionar({**self.PAI, "email": "GERENTE@laje.com"})

        self.assertEqual(resposta.status_code, 400)

    def test_dados_invalidos(self):
        for dados in (
            {**self.PAI, "nome": ""},
            {**self.PAI, "username": "com espaco"},
            {**self.PAI, "email": "nao-e-email"},
        ):
            with self.subTest(dados=dados):
                self.assertEqual(self.adicionar(dados).status_code, 400)

        self.assertFalse(get_user_model().objects.filter(username="modesto").exists())

    def test_falha_no_email_nao_cria_nada(self):
        with mock.patch("config.acesso_admin.send_mail", side_effect=OSError("smtp")), \
                self.assertLogs("config.acesso_admin", level="ERROR"):
            resposta = self.adicionar()

        self.assertEqual(resposta.status_code, 503)
        self.assertFalse(get_user_model().objects.filter(username="modesto").exists())
        self.assertFalse(Registro.objects.filter(acao=Registro.ADMIN_CRIADO).exists())

    def test_reenviar_convite_anula_o_anterior(self):
        self.adicionar()
        primeiro = self.link_do_convite()
        pai = get_user_model().objects.get(username="modesto")

        resposta = self.post(f"{self.URL}{pai.id}/convite/")
        self.assertEqual(resposta.status_code, 200)
        segundo = self.link_do_convite()
        self.assertNotEqual(primeiro, segundo)

        antigo = self.client.post(
            "/api/admin-redefinir-senha/",
            {"token": primeiro, "senha": "Senha-Do-Pai-2026!"},
            content_type="application/json",
        )
        self.assertEqual(antigo.status_code, 400)

    def test_nao_reenvia_convite_para_quem_ja_tem_senha(self):
        resposta = self.post(f"{self.URL}{self.comum.id}/convite/")

        self.assertEqual(resposta.status_code, 400)


class TesteDesativarAdministrador(BaseAcesso):
    def url(self, usuario, acao):
        return f"/api/painel/administradores/{usuario.id}/{acao}/"

    def test_desativar_tira_do_painel_na_hora_e_bloqueia_login(self):
        resposta = self.post(self.url(self.comum, "desativar"))

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["administrador"]["situacao"], "desativado")
        self.assertEqual(self.get("/api/painel/acesso/", self.token_comum).status_code, 401)

        login = self.client.post(
            "/api/admin-login/",
            {"username": "gerente", "password": SENHA},
            content_type="application/json",
        )
        self.assertEqual(login.status_code, 401)
        self.assertTrue(Registro.objects.filter(acao=Registro.ADMIN_DESATIVADO).exists())

    def test_reativar_devolve_o_acesso(self):
        self.post(self.url(self.comum, "desativar"))
        resposta = self.post(self.url(self.comum, "reativar"))

        self.assertEqual(resposta.json()["administrador"]["situacao"], "ativo")
        login = self.client.post(
            "/api/admin-login/",
            {"username": "gerente", "password": SENHA},
            content_type="application/json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertTrue(Registro.objects.filter(acao=Registro.ADMIN_REATIVADO).exists())

    def test_dono_nao_desativa_a_si_mesmo(self):
        resposta = self.post(self.url(self.dono, "desativar"))

        self.assertEqual(resposta.status_code, 400)
        self.dono.refresh_from_db()
        self.assertTrue(self.dono.is_active)

    def test_admin_comum_nao_desativa_o_dono(self):
        resposta = self.post(self.url(self.dono, "desativar"), token=self.token_comum)

        self.assertEqual(resposta.status_code, 403)
        self.dono.refresh_from_db()
        self.assertTrue(self.dono.is_active)

    def test_nao_mexe_em_conta_de_cliente(self):
        cliente = get_user_model().objects.create_user(
            username="maria@teste.com", password=SENHA
        )
        resposta = self.post(self.url(cliente, "desativar"))

        self.assertEqual(resposta.status_code, 404)
        cliente.refresh_from_db()
        self.assertTrue(cliente.is_active)
