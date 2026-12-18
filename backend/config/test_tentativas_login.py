"""
Senhas erradas: quem erra bloqueia o próprio IP, não o dono da conta; e
trocar de IP não libera tentativas sem fim.
"""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from clientes.models import Cliente
from config import tentativas

SENHA = "Senha-De-Teste-2026!"


def ip(n):
    return f"203.0.113.{n}"


@override_settings(LOGIN_ADMIN_COM_CODIGO=False)
class TesteLoginDoPainel(TestCase):
    def setUp(self):
        cache.clear()
        get_user_model().objects.create_user(
            username="chefe", password=SENHA, is_staff=True,
            email="chefe@laje.com",
        )

    def entrar(self, senha, origem):
        return self.client.post(
            "/api/admin-login/", {"username": "chefe", "password": senha},
            content_type="application/json", REMOTE_ADDR=origem,
        )

    def test_quem_erra_nao_bloqueia_o_dono_em_outro_ip(self):
        for _ in range(tentativas.POR_IP):
            self.entrar("errada", ip(1))

        self.assertEqual(self.entrar(SENHA, ip(1)).status_code, 429)
        self.assertEqual(self.entrar(SENHA, ip(2)).status_code, 200)

    def test_muitos_ips_diferentes_bloqueiam_a_conta(self):
        for n in range(tentativas.POR_CONTA):
            self.assertEqual(self.entrar("errada", ip(n + 1)).status_code, 401)

        self.assertEqual(self.entrar(SENHA, ip(250)).status_code, 429)

    def test_aparelho_confiavel_entra_mesmo_com_a_conta_bloqueada(self):
        # Marca este navegador como confiável entrando com o código.
        with self.settings(LOGIN_ADMIN_COM_CODIGO=True):
            desafio = self.entrar(SENHA, ip(9)).json()["desafio"]
            codigo = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
            resposta = self.client.post(
                "/api/admin-login/codigo/",
                {"desafio": desafio, "codigo": codigo, "confiar": True},
                content_type="application/json", REMOTE_ADDR=ip(9),
            )
            self.assertEqual(resposta.status_code, 200, resposta.content)

        # Um atacante, usando outro navegador, trava a conta.
        atacante = self.client_class()
        for n in range(tentativas.POR_CONTA):
            atacante.post(
                "/api/admin-login/", {"username": "chefe", "password": "x"},
                content_type="application/json", REMOTE_ADDR=ip(n + 20),
            )
        self.assertEqual(
            atacante.post(
                "/api/admin-login/", {"username": "chefe", "password": SENHA},
                content_type="application/json", REMOTE_ADDR=ip(251),
            ).status_code,
            429,
        )

        # O dono, no aparelho confiável, continua entrando.
        self.assertEqual(self.entrar(SENHA, ip(9)).status_code, 200)


class TesteLoginDoCliente(TestCase):
    def setUp(self):
        cache.clear()
        usuario = get_user_model().objects.create_user(
            username="maria@teste.com", email="maria@teste.com",
            password=SENHA,
        )
        Cliente.objects.create(
            nome="Maria", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com", user=usuario,
        )

    def entrar(self, senha, origem):
        return self.client.post(
            "/api/cliente/login/",
            {"email": "maria@teste.com", "senha": senha},
            content_type="application/json", REMOTE_ADDR=origem,
        )

    def test_bloqueia_o_ip_depois_de_erros_seguidos(self):
        for _ in range(tentativas.POR_IP):
            self.assertEqual(self.entrar("errada", ip(1)).status_code, 401)

        self.assertEqual(self.entrar(SENHA, ip(1)).status_code, 429)
        self.assertEqual(self.entrar(SENHA, ip(2)).status_code, 200)

    def test_trocar_de_ip_nao_libera_tentativas_sem_fim(self):
        for n in range(tentativas.POR_CONTA):
            self.entrar("errada", ip(n + 1))

        resposta = self.entrar(SENHA, ip(250))

        self.assertEqual(resposta.status_code, 429)
        self.assertIn("Esqueci a senha", resposta.json()["erro"])

    def test_acerto_zera_a_contagem_do_ip(self):
        for _ in range(tentativas.POR_IP - 1):
            self.entrar("errada", ip(1))

        self.assertEqual(self.entrar(SENHA, ip(1)).status_code, 200)
        self.assertEqual(self.entrar("errada", ip(1)).status_code, 401)
