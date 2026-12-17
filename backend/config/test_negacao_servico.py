"""Pedidos pequenos, sem login, que derrubavam o site (DRF antes da 3.18.2)."""
import bz2
import time
import tracemalloc

from django.core.cache import cache
from django.test import TestCase, override_settings

URL = "/api/pagamentos/webhook/"


@override_settings(MERCADOPAGO_WEBHOOK_SECRET="segredo-de-teste")
class NegacaoDeServicoTests(TestCase):

    def setUp(self):
        cache.clear()

    def test_corpo_compactado_pelo_charset_nao_e_expandido(self):
        tamanho = 20_000_000
        corpo = bz2.compress(b'{"a":"' + b"A" * tamanho + b'"}')
        self.assertLess(len(corpo), 1000)

        tracemalloc.start()
        try:
            resposta = self.client.generic(
                "POST", URL, corpo,
                content_type="application/json; charset=bz2_codec",
            )
            pico = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

        self.assertLess(pico, tamanho // 2)
        self.assertGreaterEqual(resposta.status_code, 400)
        self.assertLess(resposta.status_code, 500)

    def test_accept_malicioso_nao_consome_o_processador(self):
        accept = ",".join(
            f'a/b{i};q="' + ";" * 7900 + '"' for i in range(3)
        )
        inicio = time.process_time()
        resposta = self.client.post(
            URL, b"{}", content_type="application/json", HTTP_ACCEPT=accept
        )
        gasto = time.process_time() - inicio

        self.assertLess(gasto, 0.2)
        self.assertLess(resposta.status_code, 500)

    def test_json_normal_com_charset_utf8_continua_aceito(self):
        resposta = self.client.generic(
            "POST", "/api/cliente/login/",
            '{"email": "joão@exemplo.com", "senha": "errada"}'.encode(),
            content_type="application/json; charset=utf-8",
        )
        self.assertEqual(resposta.status_code, 401)
