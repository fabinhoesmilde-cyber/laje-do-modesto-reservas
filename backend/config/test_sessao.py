"""
Validade do login (token) do administrador e do cliente, saída no
servidor e limite de tentativas no cupom.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from users.models import SessaoAdmin

SENHA = "Senha-De-Teste-2026!"


@override_settings(TOKEN_VALIDADE_ADMIN_HORAS=12, TOKEN_VALIDADE_CLIENTE_DIAS=7)
class BaseSessao(TestCase):
    def setUp(self):
        cache.clear()
        Usuario = get_user_model()
        self.admin = Usuario.objects.create_user(
            username="chefe", password=SENHA, is_staff=True,
            email="chefe@laje.com",
        )
        self.usuario = Usuario.objects.create_user(
            username="maria@teste.com", email="maria@teste.com", password=SENHA
        )
        Cliente.objects.create(
            nome="Maria", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com", user=self.usuario,
        )

    def entrar_admin(self):
        """Entrada em duas etapas: senha e o código enviado por e-mail."""
        import re

        from django.core import mail

        resposta = self.client.post(
            "/api/admin-login/", {"username": "chefe", "password": SENHA},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        codigo = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        resposta = self.client.post(
            "/api/admin-login/codigo/",
            {"desafio": resposta.json()["desafio"], "codigo": codigo},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        # O painel entra com cookie HttpOnly; a resposta não traz o token.
        self.assertNotIn("token", resposta.json())
        return resposta.cookies["laje_painel"].value

    def entrar_cliente(self):
        resposta = self.client.post(
            "/api/cliente/login/", {"email": "maria@teste.com", "senha": SENHA},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        return resposta.cookies["laje_cliente"].value

    def envelhecer(self, chave, **tempo):
        Token.objects.filter(key=chave).update(
            created=timezone.now() - timedelta(**tempo)
        )

    def get(self, rota, chave):
        return self.client.get(rota, HTTP_AUTHORIZATION=f"Token {chave}")


class TesteValidadeDoAdmin(BaseSessao):
    """Sessão do painel em cookie (config/sessao_admin.py)."""

    def com_cookie(self, chave):
        self.client.cookies["laje_painel"] = chave
        return self.client.get("/api/reservas/")

    def test_sessao_nova_funciona(self):
        chave = self.entrar_admin()

        self.assertEqual(self.com_cookie(chave).status_code, 200)

    def test_sessao_vale_12_horas_sem_aparelho_confiavel(self):
        self.entrar_admin()
        sessao = SessaoAdmin.objects.get(user=self.admin)
        self.assertAlmostEqual(
            (sessao.expira_em - sessao.criada_em).total_seconds(), 12 * 3600, delta=5
        )

    def test_sessao_vencida_pede_login(self):
        chave = self.entrar_admin()
        SessaoAdmin.objects.update(expira_em=timezone.now() - timedelta(minutes=1))

        self.assertEqual(self.com_cookie(chave).status_code, 401)

    def test_cada_login_cria_uma_sessao_propria(self):
        primeiro = self.entrar_admin()
        segundo = self.entrar_admin()

        # Cada aparelho tem a sua sessão; as duas aparecem na lista.
        self.assertNotEqual(primeiro, segundo)
        self.assertEqual(self.com_cookie(primeiro).status_code, 200)
        self.assertEqual(self.com_cookie(segundo).status_code, 200)
        self.assertEqual(SessaoAdmin.objects.filter(user=self.admin).count(), 2)

    def test_sair_encerra_a_sessao_no_servidor(self):
        chave = self.entrar_admin()
        csrf = self.client.cookies["laje_painel_csrf"].value

        resposta = self.client.post("/api/admin-logout/", HTTP_X_CSRFTOKEN=csrf)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.com_cookie(chave).status_code, 401)

    def test_token_antigo_pelo_cabecalho_ainda_vence_em_12_horas(self):
        token = Token.objects.create(user=self.admin)
        self.envelhecer(token.key, hours=12, minutes=1)

        resposta = self.get("/api/reservas/", token.key)

        self.assertEqual(resposta.status_code, 401)
        self.assertIn("expirou", resposta.json()["detail"])
        self.assertFalse(Token.objects.filter(key=token.key).exists())


class TesteValidadeDoCliente(BaseSessao):
    def test_token_vale_por_7_dias(self):
        chave = self.entrar_cliente()
        self.envelhecer(chave, days=6, hours=23)

        self.assertEqual(
            self.get("/api/cliente/meus-dados/", chave).status_code, 200
        )

    def test_token_vence_depois_de_7_dias(self):
        chave = self.entrar_cliente()
        self.envelhecer(chave, days=7, minutes=1)

        resposta = self.get("/api/cliente/meus-dados/", chave)

        self.assertEqual(resposta.status_code, 401)

    def test_login_em_outro_aparelho_nao_derruba_o_primeiro(self):
        primeiro = self.entrar_cliente()
        segundo = self.entrar_cliente()

        self.assertEqual(primeiro, segundo)

    def test_login_depois_de_vencido_gera_token_novo(self):
        antigo = self.entrar_cliente()
        self.envelhecer(antigo, days=8)

        novo = self.entrar_cliente()

        self.assertNotEqual(antigo, novo)
        self.assertEqual(
            self.get("/api/cliente/meus-dados/", novo).status_code, 200
        )

    def test_criar_reserva_com_token_vencido_pede_login(self):
        chave = self.entrar_cliente()
        self.envelhecer(chave, days=8)

        resposta = self.client.post(
            "/api/criar-reserva/", {}, content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {chave}",
        )

        self.assertEqual(resposta.status_code, 401)


class TesteLimiteDoCupom(TestCase):
    def test_muitas_tentativas_sao_bloqueadas(self):
        cache.clear()
        respostas = [
            self.client.post(
                "/api/validar-cupom/",
                {"cupom_codigo": f"TESTE{n}", "subtotal": "700"},
                content_type="application/json",
            ).status_code
            for n in range(35)
        ]

        self.assertEqual(respostas[0], 400)
        self.assertIn(429, respostas)
