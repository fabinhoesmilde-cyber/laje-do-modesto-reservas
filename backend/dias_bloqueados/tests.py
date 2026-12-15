"""
Rota /api/dias-bloqueados/: é dela que a agenda do painel
(frontend/js/admin-agenda.js) tira as faixas vermelhas.
"""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token

from .models import DiaBloqueado

URL = "/api/dias-bloqueados/"


class TesteDiasBloqueadosDaAgenda(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_user(
            "chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        token = Token.objects.create(user=admin)
        self.admin = {"HTTP_AUTHORIZATION": f"Token {token.key}"}

    def test_lista_traz_data_e_motivo_em_ordem(self):
        DiaBloqueado.objects.create(data=date(2026, 12, 28))
        DiaBloqueado.objects.create(data=date(2026, 12, 22), motivo="Manutenção")

        resposta = self.client.get(URL, **self.admin)

        self.assertEqual(resposta.status_code, 200)
        # Lista direta, sem paginação: a agenda percorre a resposta inteira.
        self.assertEqual(
            [(d["data"], d["motivo"]) for d in resposta.json()],
            [("2026-12-22", "Manutenção"), ("2026-12-28", "")],
        )

    def test_data_bloqueada_pelo_painel_aparece_na_lista(self):
        criada = self.client.post(
            URL, {"data": "2026-12-24", "motivo": "Natal"},
            content_type="application/json", **self.admin,
        )
        self.assertEqual(criada.status_code, 201)

        lista = self.client.get(URL, **self.admin).json()
        self.assertEqual([d["motivo"] for d in lista], ["Natal"])

    def test_quem_nao_e_administrador_nao_bloqueia_data(self):
        resposta = self.client.post(
            URL, {"data": "2026-12-24"}, content_type="application/json"
        )
        self.assertIn(resposta.status_code, (401, 403))
        self.assertFalse(DiaBloqueado.objects.exists())
