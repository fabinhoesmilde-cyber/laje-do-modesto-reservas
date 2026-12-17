"""
Conferências do "python manage.py check --deploy" (o deploy/atualizar.sh
roda esse comando e para antes de reiniciar o site se houver erro).

Produção é reconhecida pelo USAR_HTTPS=True do .env.
"""
from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.security, deploy=True)
def pagamento_online_em_producao(app_configs, **kwargs):
    if not getattr(settings, "USAR_HTTPS", False):
        return []

    if getattr(settings, "PAGAMENTO_ONLINE_ATIVO", False):
        return []

    if getattr(settings, "PERMITIR_SEM_PAGAMENTO_ONLINE", False):
        return []

    return [
        Error(
            "PAGAMENTO_ONLINE_ATIVO está desligado (ou faltando) no .env de "
            "produção: as reservas seriam confirmadas sem pagamento.",
            hint=(
                "Coloque PAGAMENTO_ONLINE_ATIVO=True no .env. Se for de "
                "propósito, coloque também PERMITIR_SEM_PAGAMENTO_ONLINE=True."
            ),
            id="laje.E001",
        )
    ]
