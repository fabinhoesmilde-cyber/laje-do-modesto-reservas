"""
Login do cliente em cookie HttpOnly (config/sessao_cliente.py): o token não
aparece mais no corpo nem fica ao alcance do JavaScript.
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
from config.sessao_cliente import COOKIE_CSRF, COOKIE_SESSAO, csrf_do_token

SENHA = "Laje-Segura-2026!"
SENHA_NOVA = "Outra-Senha-Forte-2027!"
SENHA_ADMIN = "Senha-Do-Painel-2026!"
AREA = {"HTTP_X_LAJE_CLIENTE": "1"}


@override_settings(TOKEN_VALIDADE_CLIENTE_DIAS=7, LOGIN_ADMIN_COM_CODIGO=True)
class BaseSessaoCliente(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = get_user_model().objects.create_user(
            username="maria@teste.com", email="maria@teste.com", password=SENHA,
            first_name="Maria Teste",
        )
        Cliente.objects.create(
            nome="Maria Teste", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com", user=self.usuario,
        )

    def entrar(self):
        resposta = self.client.post(
            "/api/cliente/login/", {"email": "maria@teste.com", "senha": SENHA},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        return resposta

    def csrf(self):
        return self.client.cookies[COOKIE_CSRF].value

    def meus_dados(self, **extra):
        return self.client.get("/api/cliente/meus-dados/", **extra)

    def patch(self, dados, csrf=True):
        extra = dict(AREA)
        if csrf:
            extra["HTTP_X_CSRFTOKEN"] = self.csrf()
        return self.client.patch(
            "/api/cliente/meus-dados/", dados, content_type="application/json", **extra
        )


class TesteCookies(BaseSessaoCliente):
    def test_login_grava_cookie_httponly_e_nao_devolve_o_token(self):
        resposta = self.entrar()
        token = Token.objects.get(user=self.usuario)

        self.assertNotIn("token", resposta.json())
        self.assertNotIn(token.key, resposta.content.decode())

        sessao = resposta.cookies[COOKIE_SESSAO]
        self.assertEqual(sessao.value, token.key)
        self.assertTrue(sessao["httponly"])
        self.assertEqual(sessao["samesite"], "Strict")
        self.assertEqual(sessao["path"], "/api/")
        self.assertAlmostEqual(int(sessao["max-age"]), 7 * 24 * 3600, delta=5)

        csrf = resposta.cookies[COOKIE_CSRF]
        self.assertFalse(csrf["httponly"])
        self.assertEqual(csrf["path"], "/")
        # O CSRF (que o JavaScript lê) não revela o token.
        self.assertNotEqual(csrf.value, token.key)
        self.assertEqual(csrf.value, csrf_do_token(token.key))

    @override_settings(USAR_HTTPS=True)
    def test_cookies_seguros_com_https(self):
        resposta = self.entrar()
        self.assertTrue(resposta.cookies[COOKIE_SESSAO]["secure"])
        self.assertTrue(resposta.cookies[COOKIE_CSRF]["secure"])

    def test_prazo_do_cookie_acompanha_o_token(self):
        self.entrar()
        Token.objects.filter(user=self.usuario).update(created=timezone.now() - timedelta(days=5))
        resposta = self.entrar()  # reaproveita o mesmo token
        self.assertAlmostEqual(int(resposta.cookies[COOKIE_SESSAO]["max-age"]), 2 * 24 * 3600, delta=5)


class TesteUsoDoCookie(BaseSessaoCliente):
    def test_tela_do_cliente_entra_pelo_cookie(self):
        self.entrar()
        resposta = self.meus_dados(**AREA)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["email"], "maria@teste.com")

    def test_sem_o_cabecalho_da_area_o_cookie_e_ignorado(self):
        self.entrar()
        self.assertEqual(self.meus_dados().status_code, 401)

    def test_pedido_publico_com_o_cookie_nao_e_barrado_pelo_csrf(self):
        self.entrar()
        # O navegador manda o cookie sozinho; sem o cabeçalho, segue como
        # visitante (antes do ajuste viraria 403).
        resposta = self.client.post(
            "/api/validar-cupom/", {"cupom_codigo": "NAOEXISTE", "subtotal": "100"},
            content_type="application/json",
        )
        self.assertNotEqual(resposta.status_code, 403)
        self.assertEqual(self.entrar().status_code, 200)

    def test_alterar_dados_exige_o_csrf(self):
        self.entrar()
        self.assertEqual(self.patch({"nome": "Sem CSRF"}, csrf=False).status_code, 403)

        resposta = self.client.patch(
            "/api/cliente/meus-dados/", {"nome": "CSRF errado"},
            content_type="application/json", HTTP_X_CSRFTOKEN="chute", **AREA,
        )
        self.assertEqual(resposta.status_code, 403)

        resposta = self.patch({"nome": "Maria Nova"})
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()["nome"], "Maria Nova")

    def test_login_vencido_responde_401_e_apaga_o_token(self):
        self.entrar()
        Token.objects.filter(user=self.usuario).update(created=timezone.now() - timedelta(days=8))

        resposta = self.meus_dados(**AREA)
        self.assertEqual(resposta.status_code, 401)
        self.assertFalse(Token.objects.filter(user=self.usuario).exists())

    def test_cookie_que_nao_existe_responde_401(self):
        self.client.cookies[COOKIE_SESSAO] = "inventado"
        self.assertEqual(self.meus_dados(**AREA).status_code, 401)

    def test_token_de_administrador_no_cookie_do_cliente_nao_vale(self):
        admin = get_user_model().objects.create_user(
            username="chefe", password=SENHA_ADMIN, is_staff=True,
        )
        self.client.cookies[COOKIE_SESSAO] = Token.objects.create(user=admin).key
        self.assertEqual(self.meus_dados(**AREA).status_code, 401)

    def test_cabecalho_authorization_continua_aceito(self):
        self.entrar()
        token = Token.objects.get(user=self.usuario).key
        self.client.cookies.clear()
        resposta = self.meus_dados(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(resposta.status_code, 200)


class TesteSairETrocarSenha(BaseSessaoCliente):
    def test_sair_apaga_o_token_e_os_cookies(self):
        self.entrar()
        resposta = self.client.post(
            "/api/cliente/logout/", HTTP_X_CSRFTOKEN=self.csrf(), **AREA,
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(Token.objects.filter(user=self.usuario).exists())
        for nome in (COOKIE_SESSAO, COOKIE_CSRF):
            self.assertEqual(resposta.cookies[nome].value, "")
            self.assertEqual(int(resposta.cookies[nome]["max-age"]), 0)

    def test_sair_com_login_vencido_ainda_limpa_os_cookies(self):
        self.entrar()
        Token.objects.filter(user=self.usuario).update(created=timezone.now() - timedelta(days=8))
        resposta = self.client.post("/api/cliente/logout/", HTTP_X_CSRFTOKEN=self.csrf(), **AREA)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.cookies[COOKIE_SESSAO].value, "")

    def test_sair_sem_csrf_nao_apaga_o_token(self):
        self.entrar()
        self.client.post("/api/cliente/logout/", **AREA)
        self.assertTrue(Token.objects.filter(user=self.usuario).exists())

    def test_trocar_senha_grava_o_login_novo_no_cookie(self):
        self.entrar()
        antigo = Token.objects.get(user=self.usuario).key

        resposta = self.client.post(
            "/api/cliente/trocar-senha/", {"senha_atual": SENHA, "nova_senha": SENHA_NOVA},
            content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf(), **AREA,
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertNotIn("token", resposta.json())

        novo = resposta.cookies[COOKIE_SESSAO].value
        self.assertNotEqual(novo, antigo)
        self.assertEqual(Token.objects.get(user=self.usuario).key, novo)
        self.assertEqual(self.meus_dados(**AREA).status_code, 200)

        self.client.cookies[COOKIE_SESSAO] = antigo
        self.assertEqual(self.meus_dados(**AREA).status_code, 401)


class TestePainelENaoCliente(BaseSessaoCliente):
    def test_mesmo_navegador_com_painel_e_cliente(self):
        Usuario = get_user_model()
        Usuario.objects.create_user(
            username="chefe", password=SENHA_ADMIN, is_staff=True, email="chefe@example.com",
        )
        primeira = self.client.post(
            "/api/admin-login/", {"username": "chefe", "password": SENHA_ADMIN},
            content_type="application/json",
        )
        codigo = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        self.client.post(
            "/api/admin-login/codigo/", {"desafio": primeira.json()["desafio"], "codigo": codigo},
            content_type="application/json",
        )
        self.entrar()

        # O painel continua sendo o administrador...
        self.assertEqual(self.client.get("/api/admin-sessao/").json()["username"], "chefe")
        # ...e a área do cliente é a cliente.
        self.assertEqual(self.meus_dados(**AREA).json()["email"], "maria@teste.com")
