"""
Entradas fora do esperado recebem 400 com mensagem, nunca erro 500, e a
planilha exportada não executa fórmulas.
"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from dias_bloqueados.models import DiaBloqueado
from reservas.painel_consultas import _celula
from reservas.test_pagamento_criacao import BasePagamento


class TesteDataDaReserva(BasePagamento):
    def test_data_no_passado_e_recusada(self):
        self.data = date.today() - timedelta(days=1)

        resposta = self.reservar()

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("passado", resposta.json()["erro"])

    def test_data_longe_demais_e_recusada(self):
        self.data = date.today() + timedelta(days=800)

        self.assertEqual(self.reservar().status_code, 400)

    def test_ultimo_dia_do_calendario_nao_quebra(self):
        self.data = date(9999, 12, 31)

        self.assertEqual(self.reservar().status_code, 400)


class TesteCorposEstranhos(BasePagamento):
    def test_horas_extras_infinitas(self):
        resposta = self.reservar(horas_extras=float("inf"))
        self.assertEqual(resposta.status_code, 400)

    def test_lista_no_lugar_do_objeto(self):
        self.reservar()  # cria a conta e o login
        cliente = Cliente.objects.get()
        token = Token.objects.get(user=cliente.user)

        for url in ("/api/criar-reserva/", "/api/validar-cupom/"):
            resposta = self.client.post(
                url, "[1, 2]", content_type="application/json",
                HTTP_AUTHORIZATION=f"Token {token.key}",
            )
            self.assertEqual(resposta.status_code, 400, url)

    def test_convidados_com_digito_especial(self):
        self.assertEqual(self.reservar(convidados="²").status_code, 400)


class TesteTelefone(TestCase):
    def setUp(self):
        cache.clear()

    def test_cadastro_recusa_telefone_longo_ou_com_letras(self):
        for telefone in ("21 " + " " * 30 + "99999-9999", "21x999999999", "<b>2199999999</b>"):
            resposta = self.client.post(
                "/api/cliente/cadastro/",
                {
                    "nome": "Maria", "email": "maria@teste.com",
                    "cpf": "529.982.247-25", "telefone": telefone,
                    "senha": "Senha-De-Teste-2026!",
                },
                content_type="application/json",
            )
            self.assertEqual(resposta.status_code, 400, telefone)

    def test_meus_dados_recusa_telefone_longo(self):
        usuario = get_user_model().objects.create_user(
            username="maria@teste.com", password="Senha-De-Teste-2026!",
        )
        Cliente.objects.create(
            nome="Maria", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com", user=usuario,
        )
        token = Token.objects.create(user=usuario)

        resposta = self.client.patch(
            "/api/cliente/meus-dados/", {"telefone": "(21)" + " " * 20 + "99999-9999"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(resposta.status_code, 400)

        resposta = self.client.patch(
            "/api/cliente/meus-dados/", {"telefone": "(21) 98888-7777"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(resposta.status_code, 200)


class TestePlanilha(TestCase):
    def test_formula_vira_texto(self):
        self.assertEqual(_celula("=HYPERLINK(\"x\")"), "'=HYPERLINK(\"x\")")
        self.assertEqual(_celula("+5521999"), "'+5521999")
        self.assertEqual(_celula("@SOMA(A1)"), "'@SOMA(A1)")
        self.assertEqual(_celula("Maria"), "Maria")
        self.assertEqual(_celula(None), "")
        self.assertEqual(_celula(12), 12)


class TesteDiasBloqueadosPublicos(TestCase):
    def test_motivo_nao_aparece_para_quem_nao_e_admin(self):
        DiaBloqueado.objects.create(
            data=date.today() + timedelta(days=10), motivo="Reforma particular",
        )

        resposta = self.client.get("/api/dias-bloqueados/")

        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn("motivo", resposta.json()[0])
        self.assertNotIn("Reforma", resposta.content.decode())
