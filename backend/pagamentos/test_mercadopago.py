"""
Testes do módulo do Mercado Pago. Nenhum deles fala com a internet: a
chamada de rede (urllib.request.urlopen) é trocada por uma resposta falsa.
"""
import io
import json
import urllib.error
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from pagamentos import mercadopago
from pagamentos.mercadopago import MercadoPagoErro, MercadoPagoNaoConfigurado

TOKEN_FALSO = "TOKEN-FALSO-SO-PARA-TESTE"


def configuracao(**alteracoes):
    dados = {
        "MERCADOPAGO_ACCESS_TOKEN": TOKEN_FALSO,
        "MERCADOPAGO_API_URL": "https://api.mercadopago.com",
        "MERCADOPAGO_TIMEOUT": 20,
        "FRONTEND_URL": "http://127.0.0.1:5500/pages",
    }
    dados.update(alteracoes)
    return SimpleNamespace(**dados)


def reserva_falsa(valor="700.00"):
    return SimpleNamespace(
        codigo_reserva="LDM-ABC12345",
        valor_total=Decimal(valor),
        data_reserva=date(2027, 1, 15),
        cliente=SimpleNamespace(email="maria@teste.com"),
    )


class RespostaFalsa:
    def __init__(self, dados):
        self.dados = dados

    def read(self):
        return json.dumps(self.dados).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class RedeFalsa:
    """Guarda o que foi enviado e devolve uma resposta pronta."""

    def __init__(self, resposta=None, erro=None):
        self.resposta = resposta if resposta is not None else {}
        self.erro = erro
        self.requisicao = None
        self.timeout = None

    def __call__(self, requisicao, timeout=None):
        self.requisicao = requisicao
        self.timeout = timeout

        if self.erro:
            raise self.erro

        return RespostaFalsa(self.resposta)

    @property
    def corpo(self):
        return json.loads(self.requisicao.data.decode("utf-8"))

    def cabecalho(self, nome):
        return self.requisicao.get_header(nome.capitalize())


def erro_http(codigo, dados):
    return urllib.error.HTTPError(
        "https://api.mercadopago.com/x",
        codigo,
        "erro",
        {},
        io.BytesIO(json.dumps(dados).encode("utf-8")),
    )


class BaseMercadoPago(TestCase):
    def setUp(self):
        patcher = patch.object(mercadopago, "settings", configuracao())
        patcher.start()
        self.addCleanup(patcher.stop)

    def com_rede(self, **argumentos):
        rede = RedeFalsa(**argumentos)
        patcher = patch("urllib.request.urlopen", rede)
        patcher.start()
        self.addCleanup(patcher.stop)
        return rede


RESPOSTA_CRIAR = {
    "id": "ORDTST01ABC",
    "status": "created",
    "checkout_url": "https://www.mercadopago.com.br/checkout/v1/redirect?order_id=ORDTST01ABC",
}


class TesteCriarOrder(BaseMercadoPago):
    def test_envia_valor_do_banco_referencia_e_prazo(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        resultado = mercadopago.criar_order(reserva_falsa("640.00"))

        self.assertEqual(
            rede.requisicao.full_url, "https://api.mercadopago.com/v1/orders"
        )
        self.assertEqual(rede.requisicao.get_method(), "POST")

        corpo = rede.corpo
        self.assertEqual(corpo["type"], "online")
        self.assertEqual(corpo["processing_mode"], "manual")
        self.assertEqual(corpo["total_amount"], "640.00")
        self.assertEqual(corpo["external_reference"], "LDM-ABC12345")
        self.assertEqual(corpo["expiration_time"], "PT30M")
        self.assertEqual(corpo["payer"]["email"], "maria@teste.com")

        item = corpo["items"][0]
        self.assertEqual(item["unit_price"], "640.00")
        self.assertEqual(item["quantity"], 1)
        self.assertIn("15/01/2027", item["title"])

        self.assertEqual(resultado["order_id"], "ORDTST01ABC")
        self.assertIn("checkout", resultado["checkout_url"])

    def test_total_e_soma_dos_itens(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        mercadopago.criar_order(reserva_falsa("1234.5"))

        corpo = rede.corpo
        soma = sum(
            Decimal(i["unit_price"]) * i["quantity"] for i in corpo["items"]
        )

        self.assertEqual(corpo["total_amount"], "1234.50")
        self.assertEqual(soma, Decimal(corpo["total_amount"]))

    def test_envia_token_e_chave_de_idempotencia(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        mercadopago.criar_order(reserva_falsa())

        self.assertEqual(
            rede.requisicao.get_header("Authorization"),
            f"Bearer {TOKEN_FALSO}",
        )
        self.assertTrue(rede.requisicao.get_header("X-idempotency-key"))
        self.assertEqual(rede.timeout, 20)

    def test_mesma_reserva_gera_a_mesma_chave(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        mercadopago.criar_order(reserva_falsa())
        primeira = rede.requisicao.get_header("X-idempotency-key")

        mercadopago.criar_order(reserva_falsa())
        segunda = rede.requisicao.get_header("X-idempotency-key")

        mercadopago.criar_order(reserva_falsa("500.00"))
        outra = rede.requisicao.get_header("X-idempotency-key")

        self.assertEqual(primeira, segunda)
        self.assertNotEqual(primeira, outra)

    def test_urls_de_retorno_em_desenvolvimento_sem_retorno_automatico(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        mercadopago.criar_order(reserva_falsa())

        online = rede.corpo["config"]["online"]

        self.assertTrue(
            online["success_url"].startswith(
                "http://127.0.0.1:5500/pages/pagamento-retorno.html"
            )
        )
        self.assertNotIn("auto_return", online)

    def test_retorno_automatico_so_com_https(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        with patch.object(
            mercadopago,
            "settings",
            configuracao(FRONTEND_URL="https://lajedomodesto.com.br/pages"),
        ):
            mercadopago.criar_order(reserva_falsa())

        online = rede.corpo["config"]["online"]

        self.assertEqual(online["auto_return"], "approved")

    def test_reserva_sem_valor_nao_vai_ao_mercado_pago(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        with self.assertRaises(MercadoPagoErro):
            mercadopago.criar_order(reserva_falsa("0.00"))

        self.assertIsNone(rede.requisicao)

    def test_resposta_sem_link_vira_erro(self):
        self.com_rede(resposta={"id": "ORD1"})

        with self.assertRaises(MercadoPagoErro):
            mercadopago.criar_order(reserva_falsa())


class TesteErros(BaseMercadoPago):
    def test_sem_token_nao_chama_a_rede(self):
        rede = self.com_rede(resposta=RESPOSTA_CRIAR)

        with patch.object(
            mercadopago, "settings", configuracao(MERCADOPAGO_ACCESS_TOKEN="")
        ):
            with self.assertRaises(MercadoPagoNaoConfigurado):
                mercadopago.criar_order(reserva_falsa())

        self.assertIsNone(rede.requisicao)

    def test_erro_http_vira_erro_sem_vazar_o_token(self):
        self.com_rede(
            erro=erro_http(
                401, {"errors": [{"code": "invalid_credentials"}]}
            )
        )

        with self.assertRaises(MercadoPagoErro) as contexto:
            mercadopago.criar_order(reserva_falsa())

        erro = contexto.exception

        self.assertEqual(erro.status_http, 401)
        self.assertEqual(erro.codigo, "invalid_credentials")
        self.assertNotIn(TOKEN_FALSO, str(erro))

    def test_falha_de_rede_vira_erro_amigavel(self):
        self.com_rede(erro=urllib.error.URLError("sem internet"))

        with self.assertRaises(MercadoPagoErro) as contexto:
            mercadopago.criar_order(reserva_falsa())

        self.assertNotIn(TOKEN_FALSO, str(contexto.exception))

    def test_tempo_esgotado_vira_erro(self):
        self.com_rede(erro=TimeoutError())

        with self.assertRaises(MercadoPagoErro):
            mercadopago.criar_order(reserva_falsa())


def order_paga(**alteracoes):
    dados = {
        "id": "ORD1",
        "external_reference": "LDM-ABC12345",
        "status": "processed",
        "status_detail": "accredited",
        "total_amount": "700.00",
        "total_paid_amount": "700.00",
        "transactions": {
            "payments": [
                {
                    "id": "PAY1",
                    "status": "processed",
                    "payment_method": {"id": "pix", "type": "bank_transfer"},
                }
            ]
        },
    }
    dados.update(alteracoes)
    return dados


class TesteInterpretarOrder(BaseMercadoPago):
    def test_processed_accredited_e_pago(self):
        resumo = mercadopago.interpretar_order(order_paga())

        self.assertTrue(resumo["pago"])
        self.assertEqual(resumo["valor_total"], Decimal("700.00"))
        self.assertEqual(resumo["valor_pago"], Decimal("700.00"))
        self.assertEqual(resumo["payment_id"], "PAY1")
        self.assertEqual(resumo["forma_pagamento"], "bank_transfer")
        self.assertEqual(resumo["external_reference"], "LDM-ABC12345")

    def test_parcialmente_reembolsada_continua_paga(self):
        resumo = mercadopago.interpretar_order(
            order_paga(status_detail="partially_refunded")
        )

        self.assertTrue(resumo["pago"])

    def test_estados_que_nao_sao_pagamento(self):
        casos = [
            ("created", "created"),
            ("processing", "in_process"),
            ("processing", "pending_review_manual"),
            ("action_required", "waiting_capture"),
            ("failed", "rejected_by_issuer"),
            ("canceled", "canceled"),
            ("refunded", "refunded"),
            (None, None),
        ]

        for status, detalhe in casos:
            with self.subTest(status=status, detalhe=detalhe):
                resumo = mercadopago.interpretar_order(
                    order_paga(status=status, status_detail=detalhe)
                )

                self.assertFalse(resumo["pago"])

    def test_marcadores_de_recusa_cancelamento_e_reembolso(self):
        self.assertTrue(
            mercadopago.interpretar_order(order_paga(status="failed"))["recusado"]
        )
        self.assertTrue(
            mercadopago.interpretar_order(order_paga(status="canceled"))["cancelado"]
        )
        self.assertTrue(
            mercadopago.interpretar_order(order_paga(status="refunded"))["reembolsado"]
        )

    def test_resposta_incompleta_nao_quebra(self):
        resumo = mercadopago.interpretar_order({})

        self.assertFalse(resumo["pago"])
        self.assertEqual(resumo["valor_pago"], Decimal("0.00"))
        self.assertIsNone(resumo["payment_id"])


class TesteConsultarOrder(BaseMercadoPago):
    def test_consulta_pela_rota_certa(self):
        rede = self.com_rede(resposta=order_paga())

        resumo = mercadopago.consultar_order("ORD1")

        self.assertEqual(rede.requisicao.get_method(), "GET")
        self.assertEqual(
            rede.requisicao.full_url, "https://api.mercadopago.com/v1/orders/ORD1"
        )
        self.assertIsNone(rede.requisicao.data)
        self.assertTrue(resumo["pago"])

    def test_identificador_estranho_e_recusado(self):
        rede = self.com_rede(resposta=order_paga())

        for ruim in ["", None, "ORD1/refund", "ORD1?x=1"]:
            with self.subTest(order=ruim):
                with self.assertRaises(MercadoPagoErro):
                    mercadopago.consultar_order(ruim)

        self.assertIsNone(rede.requisicao)


class TesteReembolso(BaseMercadoPago):
    def test_reembolso_total_nao_envia_corpo(self):
        rede = self.com_rede(
            resposta={"id": "ORD1", "status": "refunded", "status_detail": "refunded"}
        )

        resultado = mercadopago.reembolsar_order("ORD1")

        self.assertEqual(rede.requisicao.get_method(), "POST")
        self.assertEqual(
            rede.requisicao.full_url,
            "https://api.mercadopago.com/v1/orders/ORD1/refund",
        )
        self.assertIsNone(rede.requisicao.data)
        self.assertTrue(rede.requisicao.get_header("X-idempotency-key"))
        self.assertEqual(resultado["status"], "refunded")

    def test_reembolso_parcial_envia_pagamento_e_valor(self):
        rede = self.com_rede(
            resposta={
                "id": "ORD1",
                "status": "processed",
                "status_detail": "partially_refunded",
            }
        )

        resultado = mercadopago.reembolsar_order(
            "ORD1", payment_id="PAY1", valor=Decimal("560")
        )

        self.assertEqual(
            rede.corpo, {"transactions": [{"id": "PAY1", "amount": "560.00"}]}
        )
        self.assertEqual(resultado["status_detail"], "partially_refunded")

    def test_reembolso_parcial_exige_o_pagamento(self):
        rede = self.com_rede(resposta={})

        with self.assertRaises(MercadoPagoErro):
            mercadopago.reembolsar_order("ORD1", valor=Decimal("560"))

        self.assertIsNone(rede.requisicao)

    def test_valor_de_reembolso_invalido(self):
        rede = self.com_rede(resposta={})

        with self.assertRaises(MercadoPagoErro):
            mercadopago.reembolsar_order(
                "ORD1", payment_id="PAY1", valor=Decimal("0")
            )

        self.assertIsNone(rede.requisicao)

    def test_reembolso_repetido_usa_a_mesma_chave(self):
        rede = self.com_rede(resposta={"id": "ORD1", "status": "refunded"})

        mercadopago.reembolsar_order("ORD1")
        primeira = rede.requisicao.get_header("X-idempotency-key")

        mercadopago.reembolsar_order("ORD1")
        segunda = rede.requisicao.get_header("X-idempotency-key")

        self.assertEqual(primeira, segunda)

    def test_erro_de_conflito_vem_com_o_codigo(self):
        self.com_rede(
            erro=erro_http(409, {"errors": [{"code": "order_already_refunded"}]})
        )

        with self.assertRaises(MercadoPagoErro) as contexto:
            mercadopago.reembolsar_order("ORD1")

        self.assertEqual(contexto.exception.codigo, "order_already_refunded")
        self.assertEqual(contexto.exception.status_http, 409)
