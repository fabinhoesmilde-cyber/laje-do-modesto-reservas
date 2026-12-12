from django.db import migrations


# Todas as situações que o sistema usa. Antes só AGUARDANDO_PAGAMENTO e
# EXPIRADA eram criadas por migration; as outras existiam apenas nos bancos
# antigos (criadas à mão). Num banco novo (servidor de produção) faltava
# CONFIRMADA e o pagamento aprovado não conseguia confirmar a reserva.
TODOS_OS_STATUS = [
    "PENDENTE",
    "CONFIRMADA",
    "CANCELADA",
    "FINALIZADA",
    "CANCELAMENTO_SOLICITADO",
    "ALTERACAO_SOLICITADA",
    "AGUARDANDO_PAGAMENTO",
    "EXPIRADA",
]


def criar_status(apps, schema_editor):
    # get_or_create: nos bancos que já têm os status, nada muda.
    StatusReserva = apps.get_model("reservas", "StatusReserva")
    for nome in TODOS_OS_STATUS:
        StatusReserva.objects.get_or_create(nome=nome)


class Migration(migrations.Migration):

    dependencies = [
        ("reservas", "0015_taxa_servico"),
    ]

    operations = [
        # Não apaga ao desfazer: reservas podem usar os status.
        migrations.RunPython(criar_status, migrations.RunPython.noop),
    ]
