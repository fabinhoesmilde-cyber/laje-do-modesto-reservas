from django.core.checks import run_checks
from django.test import SimpleTestCase, override_settings


def erros():
    return [e.id for e in run_checks(include_deployment_checks=True)
            if e.id == "laje.E001"]


class TestePagamentoOnlineEmProducao(SimpleTestCase):
    @override_settings(USAR_HTTPS=True, PAGAMENTO_ONLINE_ATIVO=False)
    def test_producao_sem_pagamento_online_acusa_erro(self):
        self.assertEqual(erros(), ["laje.E001"])

    @override_settings(USAR_HTTPS=True, PAGAMENTO_ONLINE_ATIVO=True)
    def test_producao_com_pagamento_online_passa(self):
        self.assertEqual(erros(), [])

    @override_settings(
        USAR_HTTPS=True, PAGAMENTO_ONLINE_ATIVO=False,
        PERMITIR_SEM_PAGAMENTO_ONLINE=True,
    )
    def test_desligado_de_proposito_passa(self):
        self.assertEqual(erros(), [])

    @override_settings(USAR_HTTPS=False, PAGAMENTO_ONLINE_ATIVO=False)
    def test_computador_de_desenvolvimento_passa(self):
        self.assertEqual(erros(), [])
