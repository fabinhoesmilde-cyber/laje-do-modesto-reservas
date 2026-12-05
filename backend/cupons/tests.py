"""
Regras do cupom: quando pode ser usado, quanto desconta e o que o painel
aceita no cadastro.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from .models import Cupom


class BaseCupom(TestCase):
    def setUp(self):
        cache.clear()  # limite de tentativas do validar-cupom
        self.hoje = timezone.localdate()

    def cupom(self, **mudancas):
        dados = dict(
            codigo="PROMO",
            tipo_desconto="percentual",
            valor=Decimal("10.00"),
            uso_maximo=5,
            data_inicio=self.hoje - timedelta(days=10),
            data_fim=self.hoje + timedelta(days=10),
            validade=self.hoje + timedelta(days=30),
        )
        dados.update(mudancas)
        return Cupom.objects.create(**dados)


class TesteQuandoPodeSerUsado(BaseCupom):
    def test_ativo_e_dentro_do_periodo(self):
        self.assertTrue(self.cupom().pode_ser_utilizado())

    def test_desativado(self):
        self.assertFalse(self.cupom(ativo=False).pode_ser_utilizado())

    def test_sem_periodo_definido(self):
        self.assertFalse(
            self.cupom(data_inicio=None, data_fim=None).pode_ser_utilizado()
        )

    def test_antes_do_inicio(self):
        cupom = self.cupom(
            data_inicio=self.hoje + timedelta(days=1),
            data_fim=self.hoje + timedelta(days=5),
        )
        self.assertFalse(cupom.pode_ser_utilizado())

    def test_depois_do_fim(self):
        cupom = self.cupom(
            data_inicio=self.hoje - timedelta(days=10),
            data_fim=self.hoje - timedelta(days=1),
        )
        self.assertFalse(cupom.pode_ser_utilizado())

    def test_vencido(self):
        cupom = self.cupom(
            data_inicio=self.hoje - timedelta(days=10),
            data_fim=self.hoje - timedelta(days=2),
            validade=self.hoje - timedelta(days=1),
        )
        self.assertFalse(cupom.pode_ser_utilizado())

    def test_esgotado(self):
        self.assertFalse(
            self.cupom(uso_maximo=2, uso_atual=2).pode_ser_utilizado()
        )

    def test_site_recusa_cupom_que_nao_pode_ser_usado(self):
        self.cupom(ativo=False)

        resposta = self.client.post(
            "/api/validar-cupom/", {"cupom_codigo": "promo", "subtotal": "700"},
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("inativo", resposta.json()["erro"])

    def test_site_recusa_subtotal_invalido(self):
        self.cupom()

        for subtotal in ("abc", "-1", "NaN", None):
            with self.subTest(subtotal=subtotal):
                resposta = self.client.post(
                    "/api/validar-cupom/",
                    {"cupom_codigo": "PROMO", "subtotal": subtotal},
                    content_type="application/json",
                )
                self.assertEqual(resposta.status_code, 400)


class TesteQuantoDesconta(BaseCupom):
    def test_percentual(self):
        self.assertEqual(
            self.cupom().calcular_desconto("700"), Decimal("70.00")
        )

    def test_percentual_com_teto(self):
        cupom = self.cupom(valor=Decimal("50"), desconto_maximo=Decimal("100"))
        self.assertEqual(cupom.calcular_desconto("700"), Decimal("100.00"))

    def test_fixo_nunca_passa_do_subtotal(self):
        cupom = self.cupom(tipo_desconto="fixo", valor=Decimal("900"))
        self.assertEqual(cupom.calcular_desconto("700"), Decimal("700.00"))

    def test_subtotal_zero_nao_tem_desconto(self):
        self.assertEqual(self.cupom().calcular_desconto("0"), Decimal("0.00"))

    def test_tipo_desconhecido_nao_desconta(self):
        cupom = self.cupom()
        cupom.tipo_desconto = "brinde"  # sem salvar: o cadastro recusaria
        self.assertEqual(cupom.calcular_desconto("700"), Decimal("0.00"))


class TesteRegrasDoModelo(BaseCupom):
    def test_valores_invalidos_nao_sao_gravados(self):
        casos = {
            "tipo_desconto": dict(tipo_desconto="brinde"),
            "valor": dict(valor=Decimal("0")),
            "desconto_maximo": dict(desconto_maximo=Decimal("0")),
            "uso_maximo": dict(uso_maximo=0),
        }
        for campo, mudanca in casos.items():
            with self.subTest(campo=campo):
                with self.assertRaises(ValidationError) as erro:
                    self.cupom(codigo=f"X{campo}", **mudanca)
                self.assertIn(campo, erro.exception.message_dict)

    def test_percentual_acima_de_100(self):
        with self.assertRaises(ValidationError):
            self.cupom(valor=Decimal("101"))


class TesteCadastroPeloPainel(BaseCupom):
    def setUp(self):
        super().setUp()
        admin = get_user_model().objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.admin = {
            "HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=admin).key}"
        }

    def enviar(self, **mudancas):
        dados = {
            "codigo": " natal ",
            "tipo_desconto": "Percentual",
            "valor": "10.00",
            "uso_maximo": 5,
            "data_inicio": self.hoje.isoformat(),
            "data_fim": (self.hoje + timedelta(days=10)).isoformat(),
            "validade": (self.hoje + timedelta(days=30)).isoformat(),
        }
        dados.update(mudancas)
        dados = {k: v for k, v in dados.items() if v is not None}
        return self.client.post(
            "/api/cupons/", dados, content_type="application/json", **self.admin
        )

    def test_codigo_e_tipo_sao_padronizados(self):
        resposta = self.enviar()

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(resposta.json()["codigo"], "NATAL")
        self.assertEqual(resposta.json()["tipo_desconto"], "percentual")

    def test_cadastro_recusado(self):
        amanha = (self.hoje + timedelta(days=1)).isoformat()
        ontem = (self.hoje - timedelta(days=1)).isoformat()
        casos = {
            "codigo vazio": (dict(codigo="   "), "codigo"),
            "tipo inválido": (dict(tipo_desconto="brinde"), "tipo_desconto"),
            "valor zero": (dict(valor="0"), "valor"),
            "percentual acima de 100": (dict(valor="150"), "valor"),
            "sem início": (dict(data_inicio=None), "data_inicio"),
            "sem fim": (dict(data_fim=None), "data_fim"),
            "fim antes do início": (dict(data_fim=ontem), "data_fim"),
            "sem validade": (dict(validade=None), "validade"),
            "validade antes do início": (
                dict(data_inicio=amanha, data_fim=amanha, validade=self.hoje.isoformat()),
                "validade",
            ),
            "fim depois da validade": (
                dict(data_fim=(self.hoje + timedelta(days=40)).isoformat()),
                "data_fim",
            ),
        }
        for nome, (mudanca, campo) in casos.items():
            with self.subTest(caso=nome):
                resposta = self.enviar(**mudanca)
                self.assertEqual(resposta.status_code, 400, resposta.content)
                self.assertIn(campo, resposta.json())

        self.assertFalse(Cupom.objects.exists())
