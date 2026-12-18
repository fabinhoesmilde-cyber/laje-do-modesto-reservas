"""
Apaga dados de contas que não servem mais (LGPD: guardar só o necessário).

Pedidos de cadastro guardam nome, CPF e telefone até o cliente confirmar o
e-mail. Depois de confirmado, os dados já estão no cadastro do cliente; se
nunca for confirmado, não há motivo para continuar com eles. Links de senha
e códigos do painel vencidos também saem.
"""
from datetime import timedelta

from django.utils import timezone

from .models import CadastroPendente, CodigoAcessoAdmin, ReinicioSenha

GUARDAR_DIAS = 7


def apagar_pedidos_vencidos(agora=None):
    """Apaga o que venceu há mais de GUARDAR_DIAS. Devolve quantos."""
    limite = (agora or timezone.now()) - timedelta(days=GUARDAR_DIAS)
    total = 0

    for modelo in (CadastroPendente, ReinicioSenha, CodigoAcessoAdmin):
        apagados, _ = modelo.objects.filter(expira_em__lt=limite).delete()
        total += apagados

    return total
