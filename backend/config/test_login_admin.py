"""
Entrada no painel: resposta única, bloqueio por usuário, código por
e-mail, histórico e "esqueci a senha" do administrador.
"""
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from historico.models import Registro
from users.models import CodigoAcessoAdmin, ReinicioSenha, SessaoAdmin

from .auth_views import CODIGO_TENTATIVAS, FALHAS_MAXIMAS, email_mascarado

SENHA = "Senha-De-Teste-2026!"
NOVA_SENHA = "Outra-Senha-Forte-2027!"


def codigo_do_email():
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)


def token_do_link():
    return re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)


class BaseLogin(TestCase):
    def setUp(self):
        cache.clear()
        Usuario = get_user_model()
        self.admin = Usuario.objects.create_user(
            username="chefe", password=SENHA, is_staff=True, email="chefe@laje.com",
        )
        self.cliente_user = Usuario.objects.create_user(
            username="maria@teste.com", email="maria@teste.com", password=SENHA,
        )
        Cliente.objects.create(
            nome="Maria", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com", user=self.cliente_user,
        )

    def senha(self, username="chefe", password=SENHA):
        return self.client.post(
            "/api/admin-login/", {"username": username, "password": password},
            content_type="application/json",
        )

    def codigo(self, desafio, codigo):
        return self.client.post(
            "/api/admin-login/codigo/", {"desafio": desafio, "codigo": codigo},
            content_type="application/json",
        )


class TesteRespostaUnica(BaseLogin):
    def test_senha_de_cliente_tem_a_mesma_resposta_que_senha_errada(self):
        errada = self.senha(password="errada")
        cliente = self.senha(username="maria@teste.com", password=SENHA)
        inexistente = self.senha(username="ninguem", password=SENHA)

        for resposta in (errada, cliente, inexistente):
            self.assertEqual(resposta.status_code, 401)
            self.assertEqual(resposta.json(), {"erro": "Usuário ou senha inválidos."})
        self.assertEqual(len(mail.outbox), 0)

    def test_admin_desativado_nao_entra(self):
        self.admin.is_active = False
        self.admin.save()
        self.assertEqual(self.senha().status_code, 401)


class TesteBloqueioPorUsuario(BaseLogin):
    def test_bloqueia_depois_de_muitos_erros_mesmo_com_a_senha_certa(self):
        for _ in range(FALHAS_MAXIMAS - 1):
            self.assertEqual(self.senha(password="errada").status_code, 401)
        self.assertEqual(self.senha(password="errada").status_code, 429)

        # Bloqueado: nem a senha certa entra até passar o prazo.
        self.assertEqual(self.senha().status_code, 429)
        self.assertEqual(len(mail.outbox), 0)

    def test_acerto_zera_a_contagem(self):
        for _ in range(FALHAS_MAXIMAS - 1):
            self.senha(password="errada")
        self.assertEqual(self.senha().status_code, 200)
        self.assertEqual(self.senha(password="errada").status_code, 401)

    def test_erros_ficam_no_historico_da_conta_de_admin(self):
        self.senha(password="ChuteSecreto987")
        registro = Registro.objects.get(acao=Registro.LOGIN_ADMIN_FALHOU)
        self.assertEqual(registro.objeto, "chefe")
        self.assertIn("ip", registro.dados)
        # A senha digitada nunca vai para o histórico.
        self.assertNotIn("ChuteSecreto987", registro.descricao)
        self.assertNotIn("ChuteSecreto987", str(registro.dados))

        # Usuário que não existe não enche o histórico.
        self.senha(username="ninguem", password="x")
        self.assertEqual(Registro.objects.filter(acao=Registro.LOGIN_ADMIN_FALHOU).count(), 1)


class TesteCodigoPorEmail(BaseLogin):
    def test_entrada_completa(self):
        primeira = self.senha()
        self.assertEqual(primeira.status_code, 200)
        dados = primeira.json()
        self.assertEqual(dados["etapa"], "codigo")
        self.assertNotIn("token", dados)
        self.assertEqual(dados["email"], "c****@laje.com")
        self.assertEqual(mail.outbox[-1].to, ["chefe@laje.com"])

        # O código não fica no banco em texto puro.
        codigo = codigo_do_email()
        pedido = CodigoAcessoAdmin.objects.get()
        self.assertNotIn(codigo, pedido.codigo_hash)

        resposta = self.codigo(dados["desafio"], codigo)
        self.assertEqual(resposta.status_code, 200, resposta.content)
        # Entrou: sessão em cookie HttpOnly, sem token na resposta.
        self.assertNotIn("token", resposta.json())
        self.assertTrue(resposta.cookies["laje_painel"]["httponly"])
        self.assertTrue(SessaoAdmin.objects.filter(user=self.admin).exists())
        self.assertTrue(Registro.objects.filter(acao=Registro.LOGIN_ADMIN, usuario=self.admin).exists())

        # Código usado não serve de novo.
        self.assertEqual(self.codigo(dados["desafio"], codigo).status_code, 400)

    def test_codigo_errado_conta_tentativas_e_depois_invalida(self):
        desafio = self.senha().json()["desafio"]
        certo = codigo_do_email()
        errado = "000000" if certo != "000000" else "111111"

        for _ in range(CODIGO_TENTATIVAS - 1):
            self.assertIn("Restam", self.codigo(desafio, errado).json()["erro"])
        self.codigo(desafio, errado)

        # Esgotou: nem o código certo vale mais.
        self.assertEqual(self.codigo(desafio, certo).status_code, 400)
        self.assertFalse(Token.objects.filter(user=self.admin).exists())

    def test_codigo_vencido_nao_entra(self):
        desafio = self.senha().json()["desafio"]
        codigo = codigo_do_email()
        CodigoAcessoAdmin.objects.update(expira_em=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.codigo(desafio, codigo).status_code, 400)

    def test_novo_login_anula_o_codigo_anterior(self):
        desafio1 = self.senha().json()["desafio"]
        codigo1 = codigo_do_email()
        self.senha()
        self.assertEqual(self.codigo(desafio1, codigo1).status_code, 400)

    def test_codigo_de_outro_desafio_nao_serve(self):
        self.senha().json()
        codigo = codigo_do_email()
        self.assertEqual(self.codigo("desafio-inventado", codigo).status_code, 400)

    def test_admin_sem_email_recebe_aviso(self):
        self.admin.email = ""
        self.admin.save()
        resposta = self.senha()
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("e-mail", resposta.json()["erro"])

    @override_settings(LOGIN_ADMIN_COM_CODIGO=False)
    def test_sem_codigo_quando_desligado(self):
        resposta = self.senha()
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("laje_painel", resposta.cookies)

    def test_email_mascarado(self):
        self.assertEqual(email_mascarado("fabio@gmail.com"), "f****@gmail.com")
        self.assertEqual(email_mascarado("a@b.com"), "a****@b.com")


class TesteEsqueciSenhaDoAdmin(BaseLogin):
    def pedir(self, email):
        return self.client.post(
            "/api/admin-esqueci-senha/", {"email": email}, content_type="application/json",
        )

    def redefinir(self, token, senha=NOVA_SENHA):
        return self.client.post(
            "/api/admin-redefinir-senha/", {"token": token, "senha": senha},
            content_type="application/json",
        )

    def test_mesma_resposta_para_qualquer_email(self):
        admin = self.pedir("chefe@laje.com")
        cliente = self.pedir("maria@teste.com")
        nada = self.pedir("ninguem@x.com")
        self.assertEqual(admin.json(), cliente.json())
        self.assertEqual(admin.json(), nada.json())
        # Só o administrador recebe o link.
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("admin-redefinir-senha.html?token=", mail.outbox[0].body)

    def test_redefinir_troca_a_senha_e_derruba_o_login(self):
        Token.objects.create(user=self.admin)
        self.pedir("chefe@laje.com")
        resposta = self.redefinir(token_do_link())
        self.assertEqual(resposta.status_code, 200, resposta.content)

        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(NOVA_SENHA))
        self.assertFalse(Token.objects.filter(user=self.admin).exists())
        self.assertTrue(Registro.objects.filter(acao=Registro.SENHA_ADMIN_REDEFINIDA).exists())

        # Link é de uso único.
        self.assertEqual(self.redefinir(token_do_link()).status_code, 400)

    def test_link_de_cliente_nao_serve_para_o_admin_e_vice_versa(self):
        self.client.post(
            "/api/cliente/esqueci-senha/", {"email": "maria@teste.com"},
            content_type="application/json",
        )
        token_cliente = token_do_link()
        self.assertEqual(self.redefinir(token_cliente).status_code, 400)

        self.pedir("chefe@laje.com")
        token_admin = token_do_link()
        resposta = self.client.post(
            "/api/cliente/redefinir-senha/", {"token": token_admin, "senha": NOVA_SENHA},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(SENHA))

    def test_senha_fraca_e_recusada_e_o_link_continua(self):
        self.pedir("chefe@laje.com")
        token = token_do_link()
        self.assertEqual(self.redefinir(token, "123").status_code, 400)
        self.assertEqual(self.redefinir(token).status_code, 200)

    def test_link_vencido(self):
        self.pedir("chefe@laje.com")
        token = token_do_link()
        ReinicioSenha.objects.update(expira_em=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.redefinir(token).status_code, 400)
