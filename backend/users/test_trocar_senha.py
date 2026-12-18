from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from config.autenticacao import novo_token
from users.models import ReinicioSenha

SENHA = "Laje-Segura-2026!"
SENHA_NOVA = "Outra-Senha-Forte-2026!"
URL = "/api/cliente/trocar-senha/"


class TesteTrocarSenha(TestCase):
    def setUp(self):
        cache.clear()

        self.usuario = get_user_model().objects.create_user(
            username="maria@teste.com",
            email="maria@teste.com",
            password=SENHA,
            first_name="Maria Teste",
        )
        Cliente.objects.create(
            nome="Maria Teste",
            cpf="529.982.247-25",
            telefone="21999999999",
            email="maria@teste.com",
            user=self.usuario,
        )
        self.token = novo_token(self.usuario).key

    def trocar(self, atual=SENHA, nova=SENHA_NOVA, token=None):
        return self.client.post(
            URL,
            {"senha_atual": atual, "nova_senha": nova},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token or self.token}",
        )

    def senha_vale(self, senha):
        self.usuario.refresh_from_db()
        return self.usuario.check_password(senha)

    def test_troca_a_senha_e_devolve_token_novo(self):
        resposta = self.trocar()

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(self.senha_vale(SENHA_NOVA))
        self.assertFalse(self.senha_vale(SENHA))

        novo = resposta.cookies["laje_cliente"].value
        self.assertNotEqual(novo, self.token)
        self.assertEqual(Token.objects.get(user=self.usuario).key, novo)

    def test_este_aparelho_continua_e_os_outros_saem(self):
        resposta = self.trocar()
        novo = resposta.cookies["laje_cliente"].value

        # O token antigo (os outros aparelhos usavam o mesmo) não vale mais
        antigo = self.client.get(
            "/api/cliente/meus-dados/",
            HTTP_AUTHORIZATION=f"Token {self.token}",
        )
        self.assertEqual(antigo.status_code, 401)

        atual = self.client.get(
            "/api/cliente/meus-dados/",
            HTTP_AUTHORIZATION=f"Token {novo}",
        )
        self.assertEqual(atual.status_code, 200)

    def test_senha_atual_errada_nao_troca_e_nao_desloga(self):
        resposta = self.trocar(atual="Chute-Errado-123")

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("senha atual", resposta.json()["erro"])
        self.assertTrue(self.senha_vale(SENHA))
        self.assertTrue(Token.objects.filter(key=self.token).exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_senha_fraca_e_recusada(self):
        resposta = self.trocar(nova="123")

        self.assertEqual(resposta.status_code, 400)
        self.assertTrue(self.senha_vale(SENHA))

    def test_nova_igual_a_atual_e_recusada(self):
        resposta = self.trocar(nova=SENHA)

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("diferente", resposta.json()["erro"])

    def test_campos_obrigatorios(self):
        resposta = self.trocar(atual="", nova="")

        self.assertEqual(resposta.status_code, 400)

    def test_envia_aviso_por_email_sem_a_senha(self):
        self.trocar()

        self.assertEqual(len(mail.outbox), 1)
        aviso = mail.outbox[0]
        self.assertEqual(aviso.to, ["maria@teste.com"])
        self.assertIn("alterada", aviso.subject)
        self.assertIn("esqueci-senha.html", aviso.body)
        self.assertNotIn(SENHA_NOVA, aviso.body)

    def test_aviso_sai_enquanto_o_token_antigo_ainda_vale(self):
        def conferir(*args, **kwargs):
            self.assertTrue(Token.objects.filter(key=self.token).exists())

        with mock.patch("users.senha.send_mail", side_effect=conferir) as envio:
            self.assertEqual(self.trocar().status_code, 200)

        envio.assert_called_once()

    def test_falha_no_aviso_nao_desfaz_a_troca(self):
        with mock.patch(
            "users.senha.send_mail", side_effect=OSError("smtp fora")
        ), self.assertLogs("users.senha", level="ERROR"):
            resposta = self.trocar()

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(self.senha_vale(SENHA_NOVA))

    def test_anula_links_de_esqueci_a_senha_pendentes(self):
        ReinicioSenha.objects.create(
            user=self.usuario,
            token_hash="x" * 64,
            expira_em=timezone.now() + timedelta(hours=1),
        )

        self.trocar()

        self.assertFalse(
            ReinicioSenha.objects.filter(
                user=self.usuario, usado_em__isnull=True
            ).exists()
        )

    def test_sem_login_nao_entra(self):
        resposta = self.client.post(
            URL,
            {"senha_atual": SENHA, "nova_senha": SENHA_NOVA},
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 401)

    def test_administrador_nao_usa_esta_rota(self):
        admin = get_user_model().objects.create_user(
            username="chefe", password=SENHA, is_staff=True
        )
        token_admin = novo_token(admin).key

        resposta = self.trocar(token=token_admin)

        self.assertEqual(resposta.status_code, 403)
        admin.refresh_from_db()
        self.assertTrue(admin.check_password(SENHA))

    def test_limite_de_tentativas(self):
        for _ in range(10):
            self.trocar(atual="Chute-Errado-123")

        resposta = self.trocar(atual="Chute-Errado-123")

        self.assertEqual(resposta.status_code, 429)
